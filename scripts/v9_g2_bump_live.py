#!/usr/bin/env python3
"""One explicitly requested BUMP attempt, with separate checkpoint and candidate evidence."""
import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from v9_rebuild.orchestrator import ROOT, read_sources, run_batch, run_isolated_process, artifact_digest, sha256
from v9_rebuild.bump_tariffs import FILES, validate_output
from v9_rebuild.failure_diagnostics import safe_contract_row
from v9_g2_bump_checkpoint_transport import export_bundle, scan

SOURCE="FR:bump_tariffs"

def execute(root,run_id,attempt,head):
    request=json.loads((ROOT/"migration/v9/g2-bump-live-request.json").read_text())
    if request!={"schemaVersion":1,"source":SOURCE,"mode":"live_initial","attempts":1,
                 "workers":1,"previousQualificationRun":46256252549,"technicalVerified":122}:
        raise ValueError("Unexpected BUMP live request")
    sources=read_sources()
    assert len(sources)==135 and sum(s["github_handoff"]!="unverified" for s in sources)==122
    spec=next(s for s in sources if s["id"]==SOURCE)
    assert spec["module"]=="bump_tariffs" and not spec["secret_names"] and not spec.get("renewal_block")
    assert attempt==1 and not root.exists() and root!=ROOT and ROOT not in root.parents
    root.mkdir(parents=True)
    checkpoint=root/"state"/"checkpoint.json"
    collection=root/"collection"
    result_dir=root/"result"
    result_dir.mkdir()
    calls=0
    def runner(command,**kwargs):
        nonlocal calls
        assert calls==0 and Path(command[1]).resolve()==ROOT/"v9_rebuild/bump_tariffs.py"
        calls+=1
        # The checkpoint is outside orchestrator staged outputs; timeout kills
        # the whole subprocess group before any checkpoint is examined.
        return run_isolated_process(command+["--checkpoint",str(checkpoint)],**kwargs)
    result={"schemaVersion":1,"source":SOURCE,"runId":run_id,"attempt":attempt,"headSha":head,
            "mode":"live_initial","status":"not_completed","promotionAllowed":False,
            "lastGoodPreserved":True,"checkpointStatus":"absent","candidateStatus":"absent"}
    try:
        manifest=run_batch([spec],collection,workers=1,attempts=1,runner=runner)
        row=manifest["sources"][0]
        result["collectionStatus"]=manifest["status"]
        result["attemptedCollectors"]=calls
        result["reason"]=row.get("reason")
        diagnostic=collection/"failures/FR_bump_tariffs/attempt-1/process.json"
        if diagnostic.is_file():
            d=json.loads(diagnostic.read_text())
            result["diagnostic"]={"processExitCode":d.get("processExitCode"),"timeoutSeconds":d.get("timeoutSeconds"),
                "httpStatuses":[s for s in d.get("httpStatuses",[]) if type(s) is int and 100<=s<=599],
                "contractDiagnostics":[s for x in d.get("contractDiagnostics",[]) if (s:=safe_contract_row(x)) is not None]}
        if checkpoint.is_file():
            try:
                digest=export_bundle(checkpoint,root/"checkpoint-bundle",run_id,attempt,head,"live")
                result["checkpointStatus"]="validated_checkpoint_only"
                result["checkpointManifestSha256"]=digest
                m=json.loads((root/"checkpoint-bundle/manifest.json").read_text())
                result["successfulUnits"]=m["successfulUnits"]
                result["notBefore"]=m["notBefore"]
            except Exception:
                result["checkpointStatus"]="rejected_transport_contract"
        if row.get("status")=="ok":
            try:
                assert calls==1 and manifest["status"]=="complete"
                assert result["checkpointStatus"]=="validated_checkpoint_only"
                obj=(collection/row["artifact"]).parent
                # The output path is data/national/..., so use the exact immutable object directory.
                obj=collection/"objects/FR_bump_tariffs"/row["artifact_set_sha256"]
                digest,files=artifact_digest(obj)
                assert digest==row["artifact_set_sha256"] and files==row["files"]
                assert {str(p.relative_to(obj)) for p in obj.rglob("*") if p.is_file()}=={str(p) for p in FILES}
                validate_output(obj)
                # Also inspect decompressed public datasets before artifact upload.
                with tempfile.TemporaryDirectory(dir=root) as tmp:
                    for idx,path in enumerate(FILES):
                        if path.suffix==".gz":
                            with gzip.open(obj/path,"rb") as f:
                                data=f.read(200_000_001)
                            if len(data)>200_000_000: raise ValueError("oversized public dataset")
                            (Path(tmp)/f"dataset-{idx}.json").write_bytes(data)
                    scan(Path(tmp))
                scan(obj)
                candidate=root/"candidate"
                candidate.mkdir()
                shutil.copyfile(collection/"manifest.json",candidate/"manifest.json")
                shutil.copytree(collection/"objects",candidate/"objects")
                scan(candidate)
                result["candidateStatus"]="validated_candidate_pending_independent_review"
                result["status"]="candidate"
                result["artifactSetSha256"]=digest
            except Exception:
                shutil.rmtree(root/"candidate",ignore_errors=True)
                result["candidateStatus"]="rejected_safety_or_integrity"
                result["status"]="not_completed"
        elif result["checkpointStatus"]=="validated_checkpoint_only":
            result["status"]="checkpointed"
    except Exception:
        result["status"]="not_completed"
        result["reason"]="bounded_attempt_exception"
        result["attemptedCollectors"]=calls
    finally:
        (result_dir/"result.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
        scan(result_dir)
        print(json.dumps(result))
    return 0 if result["status"] in {"candidate","checkpointed"} else 1

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    raise SystemExit(execute(args.out.resolve(),int(os.environ["GITHUB_RUN_ID"]),int(os.environ["GITHUB_RUN_ATTEMPT"]),os.environ["GITHUB_SHA"]))

if __name__=="__main__":
    main()

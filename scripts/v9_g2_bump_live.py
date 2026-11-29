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
from v9_g2_bump_checkpoint_transport import export_bundle, scan, TransportRejected, require

SOURCE="FR:bump_tariffs"

def export_candidate(collection,root,manifest,row,calls):
    # A complete immutable candidate does not require a resumable partial state.
    # This gate still verifies all original integrity, contract and safety checks.
    require(calls==1 and manifest["status"]=="complete" and row.get("status")=="ok","candidate_complete")
    require(manifest.get("sources")==[row] and row.get("source")==SOURCE and row.get("module")=="bump_tariffs","candidate_source")
    obj=collection/"objects/FR_bump_tariffs"/row["artifact_set_sha256"]
    require(obj.is_dir() and not obj.is_symlink() and obj.resolve().is_relative_to(collection.resolve()),"candidate_path")
    require(not any(p.is_symlink() for p in obj.rglob("*")),"candidate_symlink")
    digest,files=artifact_digest(obj)
    require(digest==row["artifact_set_sha256"] and files==row["files"],"candidate_digest")
    require({str(p.relative_to(obj)) for p in obj.rglob("*") if p.is_file()}=={str(p) for p in FILES},"candidate_files")
    require(row["artifact"]==str((obj/FILES[1]).relative_to(collection)) and sha256(obj/FILES[1])==row["sha256"],"candidate_primary")
    try:
        validate_output(obj)
    except (ValueError,TypeError,KeyError,OSError):
        raise TransportRejected("candidate_output_contract") from None
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        for idx,path in enumerate(FILES):
            if path.suffix==".gz":
                with gzip.open(obj/path,"rb") as f:
                    data=f.read(200_000_001)
                require(len(data)<=200_000_000,"candidate_decompressed_size")
                (Path(tmp)/f"dataset-{idx}.json").write_bytes(data)
        scan(Path(tmp))
    scan(obj)
    candidate=root/"candidate"
    try:
        candidate.mkdir()
        shutil.copyfile(collection/"manifest.json",candidate/"manifest.json")
        # Only the verified immutable object, not unrelated staging or failures.
        shutil.copytree(obj,candidate/"objects/FR_bump_tariffs"/digest)
        scan(candidate)
    except Exception:
        shutil.rmtree(candidate,ignore_errors=True)
        raise
    return digest


def execute(root,run_id,attempt,head):
    request=json.loads((ROOT/"migration/v9/g2-bump-live-request.json").read_text())
    if request!={"schemaVersion":1,"source":SOURCE,"mode":"live_after_export_fix","attempts":1,
                 "workers":1,"previousQualificationRun":46257978019,"priorLiveRun":46257207900,
                 "technicalVerified":122}:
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
            "mode":"live_after_export_fix","priorLiveRun":46257207900,"status":"not_completed","promotionAllowed":False,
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
            except TransportRejected as exc:
                result["checkpointStatus"]="rejected_transport_contract"
                result["checkpointRejectedRule"]=exc.rule
            except Exception:
                result["checkpointStatus"]="rejected_transport_contract"
                result["checkpointRejectedRule"]="unexpected_transport_exception"
        if row.get("status")=="ok":
            try:
                digest=export_candidate(collection,root,manifest,row,calls)
                result["candidateStatus"]="validated_candidate_pending_independent_review"
                result["status"]="candidate"
                result["artifactSetSha256"]=digest
            except TransportRejected as exc:
                shutil.rmtree(root/"candidate",ignore_errors=True)
                result["candidateStatus"]="rejected_safety_or_integrity"
                result["candidateRejectedRule"]=exc.rule
                result["status"]="not_completed"
            except Exception:
                shutil.rmtree(root/"candidate",ignore_errors=True)
                result["candidateStatus"]="rejected_safety_or_integrity"
                result["candidateRejectedRule"]="unexpected_candidate_exception"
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

#!/usr/bin/env python3
"""Resume only the missing SOC tariff units, using the exact reviewed checkpoint."""
import argparse, hashlib, json, os, shutil, sys, tempfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_g2_final_nine_followup import (verify_archive, export_checkpoint, scan_candidate, insist, write, sha_file, soc_digest)
from scripts.v9_global_closure import gh, check_zip, active_overlap, safe_process
from v9_rebuild.orchestrator import read_sources, run_source, run_isolated_process
from v9_rebuild.swiss_easy_closeouts import SOC, validate_output
from v9_g2_bump_checkpoint_transport import scan

SOURCE="CH:easy_closeouts"
REQUEST=ROOT/"migration/v9/g2-soc-exact-resume-request.json"

def restore_checkpoint(p,cp,shape,temp):
    meta=gh(f"actions/artifacts/{p['artifactId']}")
    insist(not meta.get("expired") and meta["digest"]=="sha256:"+p["zipSha256"] and meta["workflow_run"]["id"]==p["priorRun"] and meta["workflow_run"]["head_sha"]==p["priorHead"],"checkpoint_origin")
    raw=gh(f"actions/artifacts/{p['artifactId']}/zip",binary=True)
    insist(len(raw)==meta["size_in_bytes"],"checkpoint_zip_size")
    with check_zip(raw,p["zipSha256"]) as z:
        insist(set(z.namelist())=={"checkpoint.json","manifest.json"},"checkpoint_entries")
        manifest=json.loads(z.read("manifest.json"))
        insist(hashlib.sha256(z.read("manifest.json")).hexdigest()==p["manifestSha256"],"checkpoint_manifest_sha")
        data=z.read("checkpoint.json")
        insist(hashlib.sha256(data).hexdigest()==p["checkpointSha256"]==manifest["file"]["sha256"] and len(data)==manifest["file"]["bytes"],"checkpoint_bytes")
        insist(manifest["source"]==SOURCE and manifest["producer"]=={"runId":p["priorRun"],"attempt":1,"headSha":p["priorHead"]} and manifest["promotionAllowed"] is False and manifest["mode"]=="live","checkpoint_manifest_contract")
        insist(manifest["binding"]==p["binding"] and manifest["notBefore"]==p["notBefore"] and manifest["successfulUnits"]=={"point":p["successfulUnits"]},"checkpoint_manifest_identity")
        insist(not cp.exists(),"checkpoint_overwrite")
        cp.write_bytes(data)
    state=json.loads(cp.read_bytes())
    insist(state["binding"]==p["binding"] and state["notBefore"]==p["notBefore"] and len(state["successes"])==p["successfulUnits"],"checkpoint_state")
    # Independent strict revalidation; generated verification copy stays temporary.
    export_checkpoint(SOURCE,cp,temp/"verified",shape)
    shutil.rmtree(temp/"verified")
    return state

def collect(root):
    root.mkdir(parents=True,exist_ok=True)
    p=json.loads(REQUEST.read_text())
    record={"sourceId":SOURCE,"runId":int(os.environ["GITHUB_RUN_ID"]),"headSha":os.environ["GITHUB_SHA"],"priorRunId":p["priorRun"],"priorArtifactId":p["artifactId"],"attempts":0,"publication":False,"lastGoodPreserved":True,"status":"blocked"}
    try:
        registry={s["id"]:s for s in read_sources()}
        insist(len(registry)==135 and sum(s["github_handoff"]!="unverified" for s in registry.values())==125 and registry[SOURCE]["github_handoff"]=="unverified","registry")
        shape=verify_archive(SOURCE,root)
        with tempfile.TemporaryDirectory(prefix="tcc-soc-resume-") as tmp:
            temp=Path(tmp);cp=temp/"checkpoint.json";candidate=temp/"collection"
            original=restore_checkpoint(p,cp,shape,temp)
            record["restored"]={"units":len(original["successes"]),"sha256":p["checkpointSha256"],"notBefore":p["notBefore"]}
            remaining=p["notBefore"]-time.time()
            if remaining>600:
                record["status"]="cooldown_pending";return
            if remaining>0:time.sleep(remaining+1)
            insist(time.time()>=p["notBefore"],"cooldown")
            if active_overlap(SOURCE):
                record["status"]="concurrent_provider_scope_unconfirmed";return
            for key in ("GH_TOKEN","GITHUB_TOKEN"):os.environ.pop(key,None)
            os.environ["TCC_G2_DIAGNOSTIC_PATH"]=str(temp/"typed-events.jsonl")
            record["attempts"]=1
            def adapter(command,**kw):
                return run_isolated_process(list(command)+["--checkpoint",str(cp),"--checkpoint-sha256",p["checkpointSha256"]],**kw)
            item=run_source(registry[SOURCE],candidate,attempts=1,timeout_s=3600,runner=adapter)
            record["collectorStatus"]=item["status"];record["collectorReason"]=item.get("reason")
            current=json.loads(cp.read_bytes())
            insist(current["binding"]==original["binding"] and current["plan"]==original["plan"] and all(current["successes"].get(k)==v for k,v in original["successes"].items()),"previous_success_changed")
            record["successfulUnitsBefore"]=len(original["successes"])
            record["successfulUnitsAfter"]=len(current["successes"])
            record["newSuccessfulUnits"]=len(current["successes"])-len(original["successes"])
            if item["status"]=="ok":
                state=candidate/"objects"/"CH_easy_closeouts"/item["artifact_set_sha256"]
                validate_output(state)
                data=json.loads((state/SOC).read_text())
                for key,unit in original["successes"].items():
                    i,j=map(int,key.split(":"))
                    insist(data["stations"][i]["chargePoints"][j]==unit["value"],"candidate_restored_unit_mismatch")
                stage=root/"candidate";stage.mkdir()
                shutil.copytree(candidate/"objects",stage/"objects")
                write(stage/"manifest.json",{"schema_version":1,"status":"complete","sources":[item]})
                scan_candidate(stage)
                record.update(status="candidate_pending_independent_review",artifactSetSha256=item["artifact_set_sha256"],fileCount=len(item["files"]),restoredUnitsVerifiedInCandidate=len(original["successes"]))
            else:
                record["status"]="collection_incomplete"
                for f in (candidate/"failures").rglob("process.json"):
                    record["processDiagnostic"]=safe_process(json.loads(f.read_text()))
                if sha_file(cp)==p["checkpointSha256"]:
                    record["status"]="no_progress_prior_checkpoint_preserved"
                    record["checkpoint"]={"status":"original_unchanged","artifactId":p["artifactId"]}
                else:
                    record["checkpoint"]=export_checkpoint(SOURCE,cp,root/"checkpoint",shape)
    except Exception as exc:
        record["status"]="qualification_or_collection_blocked"
        record["exceptionType"]=type(exc).__name__
        if str(exc) in {"checkpoint_origin","checkpoint_zip_size","checkpoint_entries","checkpoint_manifest_sha","checkpoint_bytes","checkpoint_manifest_contract","checkpoint_manifest_identity","checkpoint_state","checkpoint_overwrite","previous_success_changed","candidate_restored_unit_mismatch","cooldown","registry"}:record["rule"]=str(exc)
        shutil.rmtree(root/"candidate",ignore_errors=True)
        shutil.rmtree(root/"checkpoint",ignore_errors=True)
    finally:
        write(root/"result.json",record)
        scan(root)
        print(json.dumps(record))

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True)
    collect(ap.parse_args().out)

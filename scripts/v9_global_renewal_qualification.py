#!/usr/bin/env python3
"""One all-source renewal preflight. Existing artifacts only; no supplier calls."""
from __future__ import annotations
import base64,collections,concurrent.futures,functools,json,re,subprocess,sys,tempfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,check_zip,safe_path,sha,write,REPO_ID
from scripts.v9_g2_final_six_batch import archive,need
from v9_rebuild.orchestrator import artifact_digest
from scripts.verify_v9_source_handoff import VALIDATORS
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
p=json.loads((D/"global-renewal-qualification.json").read_bytes())
reg=json.loads((ROOT/"v9_rebuild/sources.json").read_bytes())["sources"]
registry={s["id"]:s for s in reg}
ARCHIVE="migration/v9/main-workflow-backup-20261026/"
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def load(t):return yaml.load(t,Loader=yaml.BaseLoader)
def pinned_json(path,head):
    data=gh("contents/"+path+"?ref="+head)
    need(data["encoding"]=="base64","pin_encoding")
    return json.loads(base64.b64decode(data["content"]))
@functools.lru_cache(maxsize=128)
def pin_registry(head):
    return {s["id"]:s for s in pinned_json("v9_rebuild/sources.json",head)["sources"]}
@functools.lru_cache(maxsize=128)
def run_metadata(rid):
    return gh("actions/runs/"+str(rid))
def historical(s):
    out=[]
    for w in s.get("legacy_workflows",[]):
        rel=ARCHIVE+Path(w).name
        try:
            d=load(git("show",p["base"]+":"+rel));on=d.get("on",{})
            if not isinstance(on,dict):on={}
            out.append({"path":rel,"crons":[v["cron"] for v in on.get("schedule",[])],"dispatch": "workflow_dispatch" in on,"available":True})
        except Exception as e:
            out.append({"path":rel,"available":False,"exceptionType":type(e).__name__})
    return out
def runtime_evidence(jobid):
    # Only emit fixed allowlisted dependency labels, never logs or env values.
    raw=gh("actions/jobs/"+str(jobid)+"/logs",binary=True)
    if len(raw)>20_000_000:return {"status":"log_size_review"}
    t=raw.decode("utf-8","replace")
    patterns={"python311":r"python-version:\s*3\.11","node22":r"node-version:\s*22","selenium":r"pip install[^\n]*selenium","selenium436":r"pip install[^\n]*selenium==4\.36\.0","playwright":r"pip install[^\n]*playwright","playwright155":r"pip install[^\n]*playwright==1\.55\.0","chromium":r"playwright install[^\n]*chromium","tesseract":r"apt-get install[^\n]*tesseract","poppler":r"apt-get install[^\n]*poppler","pythonpath":r"PYTHONPATH:","orchestrator":r"v9_rebuild\.orchestrator","isolated_script":r"v9_global_closure\.py|v9_global_closure.py|v9_g2_"}
    found=[k for k,v in patterns.items() if re.search(v,t,re.I)]
    # Unknown installation steps are a review item, not an instruction to run arbitrary commands.
    install_lines=[line for line in t.splitlines() if "##[group]Run " in line and re.search(r"pip install|apt-get install|npm (?:ci|install)|playwright install|curl .*install",line,re.I)]
    unknown=sum(not any(re.search(pattern,line,re.I) for pattern in patterns.values()) for line in install_lines)
    return {"status":"reviewed_log_markers","labels":found,"unclassifiedInstallSteps":unknown}
def inspect_receipt(s,result):
    path=s.get("evidence")
    if not path or not (ROOT/safe_path(path)).is_file():return {"status":"no_standard_receipt"}
    r=json.loads((ROOT/safe_path(path)).read_bytes())
    proof={"path":path,"acquisitionKind":r.get("acquisitionKind"),"runId":r.get("runId"),"jobId":r.get("jobId"),"artifactId":r.get("artifactId"),"head":r.get("runHeadSha")}
    if r.get("sourceId")!=s["id"] or r.get("technicalValidation")!="PASS":
        return dict(proof,status="nonstandard_or_unqualified_receipt")
    try:
        need(all(r.get(k) for k in ("runId","jobId","artifactId","runHeadSha","artifactZipSha256","artifactSetSha256")),"receipt_fields")
        run=run_metadata(r["runId"]);job=gh("actions/jobs/"+str(r["jobId"]))
        need(run["repository"]["id"]==REPO_ID and run["head_sha"]==r["runHeadSha"] and run["status"]=="completed" and job["run_id"]==r["runId"] and job["conclusion"]=="success","run_job_origin")
        proof["jobOrigin"]="verified"
        pin=pin_registry(r["runHeadSha"]).get(s["id"])
        need(pin is not None and pin["module"]==s["module"],"pinned_registry")
        proof["pinnedRegistry"]="verified"
        proof["pinnedSecretNames"]=pin.get("secret_names",[])
        proof["declaredSecretMatch"]=sorted(pin.get("secret_names",[]))==sorted(s.get("secret_names",[]))
        try:proof["runtime"]=runtime_evidence(r["jobId"])
        except Exception as e:proof["runtime"]={"status":"logs_unavailable","exceptionType":type(e).__name__}
        a=gh("actions/artifacts/"+str(r["artifactId"]));origin=a["workflow_run"]
        need(origin["id"]==r["runId"] and origin["head_sha"]==r["runHeadSha"] and origin["repository_id"]==REPO_ID and a.get("digest")=="sha256:"+r["artifactZipSha256"],"artifact_origin")
        proof.update(archiveBytes=a["size_in_bytes"],archiveExpiresAt=a.get("expires_at"))
        if a["expired"]:return dict(proof,status="artifact_expired")
        if a["size_in_bytes"]>p["maxArchiveBytes"]:return dict(proof,status="large_artifact_requires_streaming_review")
        fs=r.get("files",r.get("sourceFiles"));need(isinstance(fs,list) and fs,"receipt_files")
        with archive(r["runId"],r["runHeadSha"],r["artifactId"],r["artifactZipSha256"],a["size_in_bytes"]) as z,tempfile.TemporaryDirectory() as t:
            stage=Path(t)
            for f in fs:
                rel=safe_path(f["path"]);matches=[n for n in z.namelist() if n==f["path"] or n.endswith("/"+f["path"])]
                need(len(matches)==1,"receipt_path")
                b=z.read(matches[0]);need(sha(b)==f["sha256"] and len(b)==f["bytes"],"receipt_file_hash")
                dest=stage/rel;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
            digest,files=artifact_digest(stage)
            need(digest==r["artifactSetSha256"] and files==sorted(fs,key=lambda x:x["path"]),"receipt_set_hash")
            proof["archiveIntegrity"]="PASS";proof["fileCount"]=len(files)
            if s["id"] in VALIDATORS:
                try:VALIDATORS[s["id"]](stage);proof["currentValidator"]="PASS"
                except Exception as e:proof["currentValidator"]="requires_contract_review";proof["validatorExceptionType"]=type(e).__name__
            else:proof["currentValidator"]="not_registered"
        return dict(proof,status="receipt_bytes_verified")
    except Exception as e:
        allowed={"receipt_fields","run_job_origin","pinned_registry","pin_encoding","artifact_origin","receipt_files","receipt_path","receipt_file_hash","receipt_set_hash","origin","size","artifact_zip_sha_mismatch","artifact_zip_integrity","artifact_zip_symlink","unsafe_artifact_path"}
        return dict(proof,status="receipt_review_blocked",exceptionType=type(e).__name__,rule=str(e) if str(e) in allowed else "metadata_or_archive_access")
def examine(row,prior):
    sid=row["source"];s=registry[sid];result={"source":sid,"module":s["module"],"transfer":s.get("github_handoff"),"acquisitionScope":s.get("acquisition_scope"),"declaredSecretNames":s.get("secret_names",[]),"historicalCronUtc":row["historicalCronUtc"],"previousAuditState":row["state"],"installed":False,"supplierCalls":0,"blockers":[]}
    if sid in prior:
        return dict(result,status="already_qualified_pending_installation",proof=prior[sid],reusePrior=True,nextAction="Include in one common installation after global review.")
    hist=historical(s);result["archivedWorkflows"]=hist
    crons=list(dict.fromkeys(c for h in hist for c in h.get("crons",[])))
    if crons!=row["historicalCronUtc"]:result["blockers"].append("historical_cron_inventory_drift")
    special=p["special"].get(sid)
    if special:
        result["policyDisposition"]=special[0];result["nextAction"]=special[1]
        if special[0] in ("external_unchanged","accepted_nonblocking","accepted_scoped","superseded_pending_cli"):
            return dict(result,status=special[0],proofReference=s.get("scoped_acceptance") or s.get("renewal_block") or s.get("dependency_projection") or s.get("evidence"))
    proof=inspect_receipt(s,result);result["proof"]=proof
    kind=proof.get("acquisitionKind") or ""
    if special:result["blockers"].append(special[0])
    derived=kind in {"archived_replay","pinned_national_replay","verified_dependency_offline_build","verified_multi_run_composite"} or "pinned_national_replay" in str(s.get("acquisition_scope")) or "reconstructed_from_signed" in str(s.get("acquisition_scope"))
    if derived:result["blockers"].append("derive_from_verified_parent_not_independent_provider_schedule")
    if not crons and not derived:result["blockers"].append("no_historical_cron_defined")
    if len(crons)>1:result["blockers"].append("multiple_historical_routes_deduplicate")
    if s.get("secret_names") and sid!="FR:atlante_fr_it":result["blockers"].append("credential_routing_review_not_missing_secret_claim")
    if proof["status"]!="receipt_bytes_verified":result["blockers"].append(proof["status"])
    if proof.get("declaredSecretMatch") is False:result["blockers"].append("pinned_secret_contract_changed")
    if proof.get("currentValidator") not in (None,"PASS"):result["blockers"].append("current_validator_review")
    runtime=proof.get("runtime",{})
    if kind=="source_execution" and (runtime.get("status")!="reviewed_log_markers" or runtime.get("unclassifiedInstallSteps",0) or not any(x in runtime.get("labels",[]) for x in ("orchestrator","isolated_script"))):
        result["blockers"].append("exact_runtime_setup_review")
    if kind!="source_execution" and not derived:result["blockers"].append("fresh_acquisition_contract_not_proven")
    result["blockers"]=list(dict.fromkeys(result["blockers"]))
    if special:status="dependency_or_policy_review"
    elif derived:status="derived_not_standalone"
    elif "no_historical_cron_defined" in result["blockers"]:status="cadence_definition_required"
    elif result["blockers"]:status="technical_review_required"
    else:status="eligible_for_common_workflow_review"
    result["status"]=status
    result.setdefault("nextAction",{
      "derived_not_standalone":"Wire verified parent generation; no redundant supplier request.",
      "cadence_definition_required":"Determine cadence or attach to a proven parent without guessing historical frequency.",
      "technical_review_required":"Resolve listed technical evidence gaps before installation.",
      "eligible_for_common_workflow_review":"Prepare exact source pin, existing cron and observed runtime in the common workflow; verify no overlap."
    }.get(status,"Resolve explicit dependency contract."))
    return result
def main(out):
    out.mkdir(parents=True,exist_ok=True);(out/"individual").mkdir(exist_ok=True)
    need(len(reg)==len(registry)==p["registered"],"registry_count")
    need(git("show",p["base"]+":.github/workflows/v9-scheduled.yml")== (D/"v9-scheduled-wave-4-dependencies.yml.reviewed").read_text(),"main_workflow")
    baseline=p["baseline"]
    with archive(baseline["runId"],baseline["headSha"],baseline["artifactId"],baseline["artifactZipSha256"],baseline["artifactZipBytes"]) as z:
        need(set(z.namelist())=={"registry-renewal-audit.json","summary.json"},"baseline_entries")
        allrows=json.loads(z.read("registry-renewal-audit.json"))["rows"]
    need(len(allrows)==len({r["source"] for r in allrows})==135 and set(r["source"] for r in allrows)==set(registry),"baseline_scope")
    pending=[r for r in allrows if not r["installedCronUtc"]]
    need(len(pending)==p["pending"]==88,"pending_scope")
    priorproof=p["priorQualification"]
    with archive(priorproof["runId"],priorproof["headSha"],priorproof["artifactId"],priorproof["artifactZipSha256"],priorproof["artifactZipBytes"]) as z:
        need(set(z.namelist())=={"result.json"},"prior_entries");doc=json.loads(z.read("result.json"))
    need(doc["status"]=="PASS" and doc["base"]==p["base"] and doc["mainChanged"] is False,"prior_result")
    prior={r["source"]:r for r in doc["newSources"]}
    need(set(prior)==set(priorproof["validatedSources"]) and len(prior)==8 and all(r["status"]=="PASS" for r in prior.values()),"prior_sources")
    results={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=p["maxWorkers"]) as pool:
        futures={pool.submit(examine,row,prior):row["source"] for row in pending}
        for future in concurrent.futures.as_completed(futures):
            sid=futures[future]
            try:r=future.result()
            except Exception as e:r={"source":sid,"status":"diagnostic_execution_failed","exceptionType":type(e).__name__,"blockers":["individual_diagnostic_failed"],"nextAction":"Inspect this source's diagnostic only.","supplierCalls":0}
            results[sid]=r;write(out/"individual"/(sid.replace(":","_")+".json"),r)
            print(json.dumps({"source":sid,"status":r["status"],"blockers":r.get("blockers",[])},ensure_ascii=False),flush=True)
    need(set(results)=={r["source"] for r in pending},"complete_coverage")
    ordered=[results[s] for s in sorted(results)]
    write(out/"global-results.json",{"main":p["base"],"rows":ordered,"installedBaseline":[r for r in allrows if r["installedCronUtc"]]})
    summary={"status":"COMPLETE_DIAGNOSTIC","registry":135,"installedBaseline":47,"pending":88,"accounted":len(ordered),"reusedQualified":len(prior),"outcomes":dict(collections.Counter(r["status"] for r in ordered)),"blockers":dict(collections.Counter(b for r in ordered for b in r.get("blockers",[]))),"supplierCalls":0,"mainChanged":False,"publication":False}
    write(out/"summary.json",summary);print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main(Path(sys.argv[1]))

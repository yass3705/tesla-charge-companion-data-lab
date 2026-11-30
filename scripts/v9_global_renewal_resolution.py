#!/usr/bin/env python3
"""Resolve global renewal findings using immutable workflow definitions, no supplier I/O."""
from __future__ import annotations
import base64,collections,concurrent.futures,functools,json,re,subprocess,sys
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,write,REPO_ID
from scripts.v9_g2_final_six_batch import archive,need
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
p=json.loads((D/"global-renewal-resolution.json").read_bytes())
registry={s["id"]:s for s in json.loads((ROOT/"v9_rebuild/sources.json").read_bytes())["sources"]}
def git(*a):
    return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def parse_yaml(t):
    return yaml.load(t,Loader=yaml.BaseLoader)
@functools.lru_cache(maxsize=128)
def workflow(rid,head):
    run=gh("actions/runs/"+str(rid))
    need(run["repository"]["id"]==REPO_ID and run["head_sha"]==head and run["status"]=="completed","run_origin")
    path=run["path"].split("@")[0]
    need(re.fullmatch(r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml",path) is not None,"workflow_path")
    file=gh("contents/"+path+"?ref="+head)
    need(file["encoding"]=="base64","workflow_encoding")
    return path,file["sha"],parse_yaml(base64.b64decode(file["content"]))
def selected_job(jobs,actual,sid):
    name=actual["name"]
    candidates=[(key,j) for key,j in jobs.items() if name==key or name.startswith(key+" (") or name.startswith(key+" /")]
    need(len(candidates)==1,"job_selection")
    key,j=candidates[0]
    need(sid in name or name==key,"job_source")
    return key,j
def runtime(row):
    proof=row.get("proof",{})
    if not all(proof.get(x) for x in ("runId","jobId","head")):
        return {"status":"no_exact_historical_job"}
    sid=row["source"]
    path,blob,w=workflow(proof["runId"],proof["head"])
    job=gh("actions/jobs/"+str(proof["jobId"]))
    need(job["run_id"]==proof["runId"] and job["conclusion"]=="success","job_origin")
    key,j=selected_job(w["jobs"],job,sid)
    steps=j.get("steps",[])
    info={"status":"pinned_workflow_reviewed","workflow":path,"workflowBlob":blob,"head":proof["head"],"runId":proof["runId"],"jobId":proof["jobId"],"jobKey":key,"runner":j.get("runs-on"),"timeoutMinutes":j.get("timeout-minutes"),"stepCount":len(steps),"jobStepConclusionCounts":dict(collections.Counter(s.get("conclusion") for s in job.get("steps",[]))),"toolchain":{}}
    other=[];direct=[];wrapper=[];dependencies=[];checkout=False
    for step in steps:
        uses=step.get("uses","");opts=step.get("with",{});cmd=step.get("run","")
        if uses.startswith("actions/checkout@"):
            checkout=not opts.get("ref") or opts["ref"]==proof["head"]
        elif uses.startswith("actions/setup-python@"):
            info["toolchain"]["python"]=opts.get("python-version")
        elif uses.startswith("actions/setup-node@"):
            info["toolchain"]["node"]=opts.get("node-version")
        elif uses.startswith("actions/upload-artifact@") or uses.startswith("actions/download-artifact@"):
            if uses.startswith("actions/download-artifact@"):other.append("download_artifact")
        elif uses:other.append("other_action")
        elif cmd:
            if re.fullmatch(r'python -m v9_rebuild\.orchestrator --source "\$SOURCE_ID" --out "\$RUNNER_TEMP/[a-zA-Z0-9_/-]+" --workers 1 --attempts 1',cmd.strip()):
                direct.append(step)
            elif re.search(r"python (?:-m )?scripts[/\.]v9_[a-zA-Z0-9_]+\.?py?",cmd):
                wrapper.extend(re.findall(r"scripts/(v9_[a-zA-Z0-9_]+\.py)",cmd))
            elif all(re.fullmatch(r"python -m unittest discover -s tests -p test_v9_[a-zA-Z0-9_]+\.py",l.strip()) for l in cmd.strip().splitlines()):
                pass
            elif re.search(r"pip install|apt-get.*install|playwright install|npm (?:ci|install)",cmd):
                dependencies.extend(x for x in ("selenium","playwright","chromium","poppler","tesseract","requests","npm") if x in cmd.lower());other.append("dependency_install_review")
            else:other.append("other_run_step")
    info.update({"wrapperScripts":sorted(set(wrapper)),"dependencyLabels":sorted(set(dependencies)),"unclassifiedStepKinds":sorted(set(other)),"directOrchestratorSteps":len(direct),"checkoutAtRunHead":checkout})
    if len(direct)!=1:return info
    step=direct[0];env=step.get("env",{});matrix=j.get("strategy",{}).get("matrix",{})
    matrix_sources=matrix.get("source",[]) if isinstance(matrix,dict) else []
    # Only the exact historical simple direct route is eligible; wrapper and aliases are not guessed.
    expected=set(row.get("declaredSecretNames",[]));routing={}
    for name,value in env.items():
        if name=="SOURCE_ID":continue
        matched=re.fullmatch(r"\$\{\{\s*matrix\.source\s*==\s*'([^']+)'\s*&&\s*secrets\.([A-Z][A-Z0-9_]*)\s*\|\|\s*''\s*\}\}",value)
        if not matched:
            other.append("unrecognized_environment_expression");continue
        if matched[1]==sid:routing[name]=matched[2]
    info["credentialRoutingNames"]=routing
    if not (checkout and not wrapper and not other and sid in matrix_sources and env.get("SOURCE_ID")=="${{ matrix.source }}" and expected.issubset(routing) and all(v in expected for v in routing.values()) and info["toolchain"].get("python")=="3.11" and info["toolchain"].get("node") in (None,"22") and not step.get("if") and not j.get("env") and not w.get("env")):
        return info
    if proof.get("archiveIntegrity")!="PASS" or proof.get("currentValidator")!="PASS" or proof.get("pinnedRegistry")!="verified" or proof.get("declaredSecretMatch") is not True:
        return info
    if proof.get("acquisitionKind")!="source_execution":return info
    info["status"]="exact_direct_runtime_recipe"
    info["recipe"]={"source":sid,"ref":proof["head"],"cronUtc":row["historicalCronUtc"],"runner":j.get("runs-on"),"timeoutMinutes":j.get("timeout-minutes"),"python":"3.11","node":info["toolchain"].get("node"),"credentialRoutingNames":routing,"attempts":1,"artifactId":proof["artifactId"]}
    return info
def parent_candidates(row):
    sid=row["source"];s=registry[sid];found=set()
    # Read only tracked modules/receipts. Literal references are candidates, not proven dependencies.
    paths=[ROOT/"v9_rebuild"/(s["module"]+".py")]
    if s.get("evidence"):paths.append(ROOT/s["evidence"])
    for f in paths:
        if f.is_file() and f.stat().st_size<5_000_000:
            text=f.read_text(errors="replace")
            found.update(x for x in re.findall(r"\b[A-Z]{2}:[a-z0-9_]+\b",text) if x in registry and x!=sid)
    return [{"source":x,"module":registry[x]["module"],"hasReceipt":bool(registry[x].get("evidence"))} for x in sorted(found)]
def resolve(row):
    sid=row["source"];status=row["status"]
    out={"source":sid,"priorStatus":status,"priorBlockers":row.get("blockers",[]),"supplierCalls":0,"status":"contract_review_required","nextAction":row.get("nextAction")}
    if status in {"accepted_nonblocking","accepted_scoped","external_unchanged","superseded_pending_cli"}:
        out["status"]="preserve_"+status;return out
    try:out["runtime"]=runtime(row)
    except Exception as e:out["runtime"]={"status":"pinned_runtime_review_blocked","exceptionType":type(e).__name__}
    if "derive_from_verified_parent_not_independent_provider_schedule" in row.get("blockers",[]) or status=="derived_not_standalone":
        out["parentReferenceCandidates"]=parent_candidates(row)
        out["status"]="parent_contract_required"
        return out
    if status=="cadence_definition_required":
        out["status"]="cadence_policy_required"
        out["proposedInterval"]="daily_review" if "inventory" in sid or sid in ("CH:swisscharge_full","GB:connected_kerb_operator") else "weekly_review"
        out["proposalOnly"]=True
        return out
    if status=="technical_review_required" and out["runtime"].get("status")=="exact_direct_runtime_recipe" and len(row["historicalCronUtc"])==1:
        out["status"]="eligible_exact_recipe_pending_common_install_review"
        return out
    if row.get("policyDisposition"):out["policyDisposition"]=row["policyDisposition"]
    if status=="dependency_or_policy_review":out["parentReferenceCandidates"]=parent_candidates(row)
    return out
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    (out/"individual").mkdir(exist_ok=True)
    need(len(registry)==135,"registry")
    need(git("show",p["base"]+":.github/workflows/v9-scheduled.yml")== (D/"v9-scheduled-wave-5.yml.reviewed").read_text(),"main_workflow")
    a=p["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        doc=json.loads(z.read("global-results.json"));rows=doc["rows"];summary=json.loads(z.read("summary.json"))
        need(len(rows)==len({r["source"] for r in rows})==88 and summary["accounted"]==88 and summary["supplierCalls"]==0,"prior_scope")
        need(set(z.namelist())=={"global-results.json","summary.json"}|{"individual/"+r["source"].replace(":","_")+".json" for r in rows},"prior_entries")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_individual_equality")
    installed=set(p["installedSources"])
    need(installed=={r["source"] for r in rows if r["status"]=="already_qualified_pending_installation"},"installed_delta")
    pending=[r for r in rows if r["source"] not in installed]
    need(len(pending)==80 and len(doc["installedBaseline"])+len(installed)==55,"remaining_scope")
    results={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures={pool.submit(resolve,r):r["source"] for r in pending}
        for fut in concurrent.futures.as_completed(futures):
            sid=futures[fut]
            try:r=fut.result()
            except Exception as e:r={"source":sid,"status":"individual_resolution_failed","exceptionType":type(e).__name__,"supplierCalls":0}
            results[sid]=r;write(out/"individual"/(sid.replace(":","_")+".json"),r)
    need(set(results)=={r["source"] for r in pending},"complete_coverage")
    ordered=[results[s] for s in sorted(results)]
    candidates=[r["runtime"]["recipe"] for r in ordered if r["status"]=="eligible_exact_recipe_pending_common_install_review"]
    write(out/"common-direct-candidates.json",{"base":p["base"],"candidates":candidates,"installed":False,"supplierCalls":0,"notes":"Exact immutable workflow recipe only; common YAML and cron/overlap/credential mapping review required before installation."})
    write(out/"resolution.json",{"base":p["base"],"installed":55,"remaining":80,"rows":ordered})
    summary={"status":"COMPLETE_RESOLUTION_REVIEW","accounted":80,"installed":55,"outcomes":dict(collections.Counter(r["status"] for r in ordered)),"supplierCalls":0,"mainChanged":False,"publication":False}
    write(out/"summary.json",summary);print(json.dumps(summary))
if __name__=="__main__":main(Path(sys.argv[1]))

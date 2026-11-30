#!/usr/bin/env python3
"""Global renewal proof: isolated offline validation for every unresolved route."""
import collections, concurrent.futures, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh, write, sha, REPO_ID
from scripts.v9_g2_final_six_batch import archive, need
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_global_parent_chains import err, restore_parent
from scripts.v9_global_national_direct import candidate, p as direct_plan
from scripts.v9_global_renewal_resolution import workflow, selected_job
from v9_rebuild.orchestrator import read_sources, run_source, artifact_digest
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
P=json.loads((D/"global-all-residual-20261130.json").read_bytes())
S={s["id"]:s for s in read_sources()}
RECIPES={r["source"]:r for r in direct_plan["recipes"]}
# Only dependencies explicitly required by the current orchestrator; never infer a tariff match.
DEPS={
 "FR:electroverse_daily": [("FR:electroverse_full","input_state")],
 "FR:electroverse_status": [("FR:electroverse_full","input_dependencies/FR_electroverse_full")],
 "FR:electroverse_overlay": [("FR:electroverse_full","input_dependencies/FR_electroverse_full")],
 "CH:ecarup_coordinate":[("CH:ecarup_owner","input_dependencies/CH_ecarup_owner")],
 "FR:waat_monta_public":[("FR:waat_inventory","input_dependencies/FR_waat_inventory")],
 "FR:waat_monta_sharded":[("FR:waat_inventory","input_dependencies/FR_waat_inventory")],
}
def runtime(spec,r):
    j=gh("actions/jobs/"+str(r["jobId"]))
    need(int(j["run_id"])==int(r["runId"]) and j["head_sha"]==r["runHeadSha"] and j["conclusion"]=="success","receipt_job_origin")
    path,blob,w=workflow(int(r["runId"]),r["runHeadSha"])
    # The exact job metadata is independently checked even if the historical YAML is unusual.
    result={"path":path,"blob":blob,"runId":r["runId"],"jobId":r["jobId"],"head":r["runHeadSha"],"jobVerified":True}
    try:
        key,job=selected_job(w["jobs"],j,spec["id"])
        steps=job.get("steps",[])
        result.update(jobKey=key, runner=job.get("runs-on"), timeoutMinutes=job.get("timeout-minutes"),
            toolchain={name:step.get("with",{}).get(version) for step in steps for name,version in
                [("python","python-version"),("node","node-version")] if step.get("uses","").startswith("actions/setup-"+name+"@")},
            dependencyLabels=sorted({label for step in steps for label in ("defusedxml","selenium","playwright","chromium","requests","npm") if label in step.get("run","").lower()}),
            credentialNamesInWorkflow=sorted({x for step in steps for v in step.get("env",{}).values() if isinstance(v,str) for x in re.findall(r"secrets\.([A-Z][A-Z0-9_]*)",v)}))
    except Exception as e:result["jobDefinitionError"]=err(e)
    return result
def inspect(row):
    sid=row["source"]; spec=S[sid]
    result={"source":sid,"priorStatus":row["status"],"freshAcquisition":False,"supplierCalls":0,
            "module":spec["module"],"declaredCredentialNames":spec["secret_names"],"priorBlockers":row.get("blockers",[]),
            "priorEvidence":row,"newTestAttempted":True,"stage":"receipt","status":"offline_review_blocked"}
    with tempfile.TemporaryDirectory(prefix="v9-global-") as tmp:
        root=Path(tmp);stage=root/"signed";stage.mkdir()
        try:
            need(bool(spec.get("evidence")),"missing_source_receipt")
            r=restore_receipt(spec["evidence"],stage)
            need(r.get("sourceId")==sid and r.get("technicalValidation")=="PASS","source_receipt_validation")
            result["receipt"]={k:r.get(k) for k in ("runId","jobId","runHeadSha","artifactId","artifactZipSha256","artifactSetSha256","acquisitionKind")}
            result["stage"]="historical_job"
            result["runtime"]=runtime(spec,r)
            result["stage"]="dependency_restore"
            out=root/"out";out.mkdir()
            result["verifiedParents"]=[]
            for parent,rel in DEPS.get(sid,[]):
                proof,_=restore_parent(parent,out/rel)
                result["verifiedParents"].append(proof)
            result["stage"]="current_orchestrator"
            calls=[]
            def replay(command,**kwargs):
                # No child process is executed. Placeholder credential values are
                # local to the isolated worker and never forwarded to a real collector.
                target=Path(command[command.index("--out")+1]) if "--out" in command else Path(kwargs["cwd"])
                need(target.is_dir() and target.resolve().is_relative_to(out.resolve()),"isolated_replay")
                calls.append(Path(command[1]).name)
                shutil.copytree(stage,target,dirs_exist_ok=True)
                return subprocess.CompletedProcess(command,0,stdout="",stderr="")
            names=spec["secret_names"]
            with patch.dict(os.environ,{n:"offline-fixture-only" for n in names}):
                rr=run_source(spec,out,attempts=1,timeout_s=RECIPES.get(sid,{}).get("timeout",2400),runner=replay)
            result["replayCalls"]=calls
            if rr["status"]!="ok":
                result.update(status="current_orchestrator_blocked",collectorReason=rr.get("reason"),
                    attempts=rr.get("attempts"),missingCredentialNames=rr.get("missing_secret_names",[]))
                return result
            need(len(calls)==1 and rr["artifact_set_sha256"]==r["artifactSetSha256"],"artifact_reproduction")
            result.update(status="historical_output_revalidated",stage="cadence_and_dependency_review",
                          validatedSetSha256=rr["artifact_set_sha256"],archiveAndValidatorPass=True)
            # Archive replay is not evidence of fresh provider acquisition or recurring parent availability.
            if sid in RECIPES:
                recipe=dict(RECIPES[sid])
                need(r.get("acquisitionKind")=="source_execution","source_execution")
                need(set(recipe["secretNames"])==set(names),"credential_routing")
                recipe.update(run=int(r["runId"]),job=int(r["jobId"]),head=r["runHeadSha"])
                result.update(status="direct_contract_candidate_pass",recipe=recipe,stage="candidate")
            else:
                result["remainingQualification"]=row.get("blockers",[])
                result["nextAction"]=row.get("previousAction","review_recurring_contract")
            return result
        except Exception as e:
            result.update(**err(e))
            return result
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    a=P["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("national-direct-results.json"))["rows"]
        need(len(old)==len({r["source"] for r in old})==P["remaining"],"scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in old),"individual_equality")
        prev=json.loads(z.read("national-direct-candidate.json"))
        need(prev["status"]=="PASS" and sha(z.read("v9-scheduled-national-direct.yml.reviewed"))==prev["candidateSha256"],"previous_candidate")
    pending=[r for r in old if r["status"] in ("still_open","direct_contract_failed","direct_contract_blocked")]
    need(len(pending)==P["expectedNewTests"],"new_test_scope")
    rows={r["source"]:dict(r,newTestAttempted=False,preservedPriorProof=True) for r in old if r not in pending}
    with concurrent.futures.ProcessPoolExecutor(max_workers=P["workers"]) as pool:
        futures={pool.submit(inspect,r):r for r in pending}
        for f in concurrent.futures.as_completed(futures):
            r=futures[f]
            try:result=f.result()
            except Exception as e:result={"source":r["source"],"status":"worker_failed","newTestAttempted":True,"priorEvidence":r,**err(e)}
            rows[r["source"]]=result
            write(out/"individual"/(r["source"].replace(":","_")+".json"),result)
    selected=list(prev["sources"])+[r["recipe"] for r in rows.values() if r.get("recipe") and r["status"]=="direct_contract_candidate_pass"]
    need(len({r["source"] for r in selected})==len(selected),"duplicate_candidate")
    try:
        write(out/"national-direct-candidate.json",candidate(out,selected))
    except Exception as e:write(out/"candidate-error.json",err(e))
    for sid,row in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),row)
    need(len(rows)==69 and sum(r["newTestAttempted"] for r in rows.values())==48,"global_accounting")
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":66,"supplierCalls":0,"publication":False})
    write(out/"summary.json",{"accounted":69,"newTests":48,"preserved":21,"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"candidateSources":[r["source"] for r in selected],"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))

#!/usr/bin/env python3
"""All residual renewals: exact Swiss fixes and recurring contract review."""
import collections, concurrent.futures, json, os, re, subprocess, sys, tempfile
from pathlib import Path
from unittest.mock import patch
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,gh,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err,restore_parent
from scripts.v9_global_recurring_chains import national
from scripts.v9_global_all_residual import inspect, S
from v9_rebuild.orchestrator import validated_dependency,artifact_digest
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
P=json.loads((D/"global-recurring-contracts-20261130.json").read_bytes())
PIN="8aa2d9e61412c8d034307617f34dd47119e24ae51eeffc128ea75dbc5635334c"
SWISS_REPAIR={"CH:autosense_amag","CH:ecarup_owner","CH:ecarup_coordinate","CH:fastned_official","CH:partino_restricted","CH:tae_matterhorn"}
# Explicit dependencies enforced in the current orchestrator. Optional continuation is separate.
PARENTS={
"CH:ecarup_coordinate":["CH:ecarup_owner"],"CH:ecarup_finalization":["CH:ecarup_coordinate"],
"CH:swiss_integration":["CH:swiss_bundle"],"CH:plenitude_closeout":["CH:plenitude_official"],
"CH:ebs_closeout":["CH:ebs_ecarup"],"CH:powerup_closeout":["CH:powerup_monta"],
"FR:waat_monta_public":["FR:waat_inventory"],"FR:waat_monta_sharded":["FR:waat_inventory"],
"FR:electroverse_overlay":["FR:electroverse_full"],"FR:electroverse_status":["FR:electroverse_full"],
"FR:electroverse_daily":["FR:electroverse_full"]}
def git(*a):
    return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def receipt(sid):
    return json.loads((ROOT/S[sid]["evidence"]).read_bytes())
def pinned_receipt(sid):
    r=receipt(sid);p=r.get("nationalParent",{})
    need((r.get("parentAcquisitionRun",p.get("runId")),r.get("parentArtifact",p.get("artifactId")),r.get("parentInputSha256",p.get("responseSha256")))==(44909322062,14709390954,PIN),"national_receipt_binding")
    return r
def legacy(spec):
    rows=[]
    for path in spec.get("legacy_workflows",[]):
        try:
            # Historical definitions remain evidence only; never reactivate these files.
            raw=git("show",P["base"]+":"+path)
        except subprocess.CalledProcessError:
            try:raw=git("show","HEAD:"+path)
            except subprocess.CalledProcessError:
                rows.append({"path":path,"status":"definition_unavailable"});continue
        w=yaml.load(raw,Loader=yaml.BaseLoader) or {}
        on=w.get("on") or {};on=on if isinstance(on,dict) else {}
        jobs=w.get("jobs") or {}
        rows.append({"path":path,"status":"definition_reviewed","sha256":sha(raw.encode()),
            "cronUtc":[x["cron"] for x in on.get("schedule",[]) if isinstance(x,dict) and "cron" in x],
            "jobs":sorted(jobs),"usesArtifactDownload":any("actions/download-artifact@" in str(s.get("uses","")) for j in jobs.values() for s in j.get("steps",[])),
            "credentialNames":sorted(set(re.findall(r"secrets\.([A-Z][A-Z0-9_]*)",raw)))})
    return rows
def review(row,pinpath):
    sid=row["source"];spec=S[sid]
    prior=row.get("priorEvidence",row)
    result={"source":sid,"priorStatus":row["status"],"priorEvidence":row,"newReview":True,"freshAcquisition":False,"supplierCalls":0,
            "status":"recurring_contract_reviewed_not_installed","stage":"legacy_cadence",
            "legacyDefinitions":[],"parentProofs":[]}
    with tempfile.TemporaryDirectory(prefix="v9-recurring-") as t:
        root=Path(t)
        with patch.dict(os.environ,TCC_CH_OICP_FILE=str(pinpath),TCC_CH_OICP_SHA256=PIN):
            if sid in SWISS_REPAIR:
                result["stage"]="swiss_exact_pin_replay"
                try:
                    pinned_receipt(sid)
                    replay=inspect(prior)
                    result["pinReplay"]=replay
                    result["nationalPin"]=PIN
                    result["historicalOutputRevalidated"]=replay["status"]=="historical_output_revalidated"
                    if not result["historicalOutputRevalidated"]:result["status"]="swiss_pin_replay_blocked"
                except Exception as e:result.update(status="swiss_pin_replay_blocked",pinError=err(e))
            elif sid=="CH:swiss_bundle":
                result["stage"]="swiss_bundle_manifest"
                try:
                    # Restore by exact manifest object prefix, not suffix matching:
                    # national input and input_snapshot national file are distinct.
                    proof,state=restore_parent(sid,root/"bundle")
                    need(proof["artifactSetSha256"]==receipt(sid)["artifactSetSha256"],"bundle_exact_set")
                    result["bundleProof"]=proof;result["historicalOutputRevalidated"]=True
                except Exception as e:result.update(status="swiss_bundle_restore_blocked",bundleError=err(e))
            result["stage"]="legacy_cadence"
            try:result["legacyDefinitions"]=legacy(spec)
            except Exception as e:result["legacyError"]=err(e)
            result["stage"]="parent_review"
            candidates=prior.get("parentCandidates",[])
            result["unprovenParentCandidates"]=candidates
            for parent in PARENTS.get(sid,[]):
                try:
                    proof,state=restore_parent(parent,root/("parent-"+parent.replace(":","_")))
                    # Verify identical manifest/digest on repeated validation, and ensure
                    # that a tampered object is rejected before use in a child.
                    folder=root/("parent-"+parent.replace(":","_"))
                    st=validated_dependency(folder,parent,S[parent]["module"])
                    need(artifact_digest(st)==artifact_digest(state),"recurring_parent_digest")
                    file=next(f for f in st.rglob("*") if f.is_file())
                    old=file.read_bytes()
                    try:
                        file.write_bytes(old+b"tamper")
                        try:validated_dependency(folder,parent,S[parent]["module"])
                        except (ValueError,OSError,KeyError,TypeError,RuntimeError):rejected=True
                        else:rejected=False
                        need(rejected,"recurring_parent_tamper_gate")
                    finally:file.write_bytes(old)
                    result["parentProofs"].append({**proof,"tamperRejected":True,"recurringSelectionStillRequired":True})
                except Exception as e:result["parentProofs"].append({"source":parent,"status":"parent_proof_blocked",**err(e)})
            result["overlapCandidates"]=prior.get("overlapCandidates",[])
            result["legacyCronUtc"]=sorted({c for w in result["legacyDefinitions"] for c in w.get("cronUtc",[])})
            result["remainingBlockers"]=prior.get("blockers",[])
            result["stage"]="recurring_policy"
            if result["status"].endswith("blocked"):return result
            if any(x.get("status")=="parent_proof_blocked" for x in result["parentProofs"]):
                result["status"]="recurring_parent_proof_blocked"
            elif result["parentProofs"]:
                result["status"]="parent_validation_and_tamper_gate_pass"
            elif result.get("historicalOutputRevalidated"):
                result["status"]="swiss_historical_repair_pass"
            elif result["overlapCandidates"]:
                result["status"]="overlap_requires_single_route"
            elif result["legacyCronUtc"]:
                result["status"]="legacy_cadence_recovered_not_installed"
            else:
                result["status"]="no_verified_legacy_cadence_or_parent"
            return result
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
    a=P["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"))["rows"]
        need(len(old)==len({r["source"] for r in old})==69,"scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in old),"individual_equality")
        candidate=json.loads(z.read("national-direct-candidate.json"))
        need(candidate["status"]=="PASS" and {r["source"] for r in candidate["sources"]}==set(P["installedNow"]),"installed_delta")
    old=[r for r in old if r["source"] not in P["installedNow"]]
    need(len(old)==62,"residual_scope")
    active=[r for r in old if r["status"]!="preserved_disposition"]
    need(len(active)==54,"review_scope")
    rows={r["source"]:dict(r,newReview=False,preservedPriorProof=True) for r in old if r not in active}
    with tempfile.TemporaryDirectory(prefix="v9-national-") as t:
        pin,m=national(Path(t));need(m["sha256"]==PIN,"national_pin")
        with concurrent.futures.ProcessPoolExecutor(max_workers=P["workers"]) as pool:
            futures={pool.submit(review,r,pin):r for r in active}
            for f in concurrent.futures.as_completed(futures):
                r=futures[f]
                try:x=f.result()
                except Exception as e:x={"source":r["source"],"status":"worker_failed","newReview":True,"priorEvidence":r,**err(e)}
                rows[r["source"]]=x
                write(out/"individual"/(r["source"].replace(":","_")+".json"),x)
    need(len(rows)==62 and sum(x["newReview"] for x in rows.values())==54,"global_accounting")
    for sid,row in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),row)
    result=list(rows.values())
    write(out/"global-results.json",{"rows":result,"installed":73,"supplierCalls":0,"publication":False})
    write(out/"summary.json",{"accounted":62,"newReviews":54,"preserved":8,"outcomes":dict(collections.Counter(r["status"] for r in result)),
        "swissRepairsPass":sum(r.get("historicalOutputRevalidated",False) for r in result),"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))

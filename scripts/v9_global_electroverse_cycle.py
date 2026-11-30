#!/usr/bin/env python3
"""Qualify shared Electroverse generation contracts with signed receipts and fixtures."""
import collections,json,os,subprocess,sys,tempfile,shutil
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts"),str(ROOT/"tests")]
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_verified_renewal_inputs import seal,verified_state
from scripts.v9_electroverse_cycle import S,FULL,DAILY,STATUS,OVERLAY,choose_phase,validate_baseline,checkpoint_proof,tariff_step,status_step,overlay_step,mapped,checked,ensure_no_rewind
from v9_rebuild import electroverse as ev,electroverse_status as status
from v9_rebuild.orchestrator import artifact_digest,run_isolated_process
from tests.test_v9_electroverse import fixture,save,SimulatedCollector
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
P=json.loads((D/"global-electroverse-cycle-20261130.json").read_bytes())
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def reject(fn,code):
    try:fn()
    except (ValueError,OSError,KeyError,TypeError,RuntimeError) as e:need(str(e)==code,"wrong_rejection")
    else:raise ValueError("invalid_state_accepted")
def bootstrap(root,sid):
    root.mkdir();stage=root/"staged";stage.mkdir()
    r=restore_receipt(S[sid]["evidence"],stage)
    need(r["sourceId"]==sid and r["technicalValidation"]=="PASS","source_receipt")
    if sid==STATUS:status.validate_complete(stage,require_fresh_parts=False)
    else:ev.validate_state(stage)
    need(artifact_digest(stage)[0]==r["artifactSetSha256"],"signed_set")
    seal(root,S[sid],stage,parent_sha=None)
    return {"artifactId":r["artifactId"],"artifactSetSha256":r["artifactSetSha256"],"jobCompletedAt":r["jobCompletedAt"]}
def fixture_baseline(root):
    root.mkdir();stage=root/"staged";fixture(stage,["a","b","c"])
    seal(root,S[DAILY],stage,parent_sha=None)
    return root
class Collector(SimulatedCollector):
    def __call__(self,command,**kwargs):
        r=super().__call__(command,**kwargs)
        if Path(command[-1]).name=="electroverse_hybrid_refresh.mjs":
            cwd=Path(kwargs["cwd"]);p=cwd/ev.CACHE/"checked-at.json"
            values=ev.read_json(p)["checkedAt"] if p.exists() else {}
            failed={x["pk"] for x in ev.read_json(cwd/ev.FAILURES)["failures"]}
            for pk in self.selections[-1]:
                if pk not in failed:values[pk]="2026-11-30T09:00:00Z"
            ev.write_json(p,{"checkedAt":values})
        return r
def tariff_tests(root):
    root.mkdir();baseline=fixture_baseline(root/"baseline")
    a=Collector(fail_once="b")
    first=tariff_step(root/"first",baseline,"full",runner=a,chunk_size=2)
    need(first["status"]=="checkpoint","full_checkpoint")
    pending=root/"first/retained"
    # A requested daily or status phase cannot overtake the in-flight full generation.
    need(choose_phase("daily","full")==choose_phase("status","full")=="full","pending_priority")
    second=tariff_step(root/"second",baseline,"daily",pending=pending,runner=a,chunk_size=2)
    need(second["status"]=="checkpoint" and second["mode"]=="full","resume_bounded")
    third=tariff_step(root/"third",baseline,"status",pending=root/"second/retained",runner=a,chunk_size=2)
    need(third["status"]=="complete" and third["mode"]=="full" and a.selections==[["a","b"],["b"],["c"]],"full_exact_retries")
    p=pending/"state"/ev.MAPPING;raw=p.read_bytes()
    try:
        p.write_bytes(raw+b" ")
        reject(lambda:tariff_step(root/"tampered",baseline,"full",pending=pending,runner=a,chunk_size=2),"checkpoint_integrity")
    finally:p.write_bytes(raw)
    d=Collector(fail_once="c")
    q=tariff_step(root/"daily-first",baseline,"daily",runner=d,chunk_size=2)
    need(q["status"]=="checkpoint","daily_checkpoint")
    v=tariff_step(root/"daily-second",baseline,"full",pending=root/"daily-first/retained",runner=d,chunk_size=2)
    need(v["status"]=="complete" and v["mode"]=="daily" and d.selections==[["a","b","c"],["c"]],"daily_exact_retry")
    need(validate_baseline(baseline)[2]==first["parentSetSha256"],"baseline_modified")
    return {FULL:{"status":"cycle_fixture_pass","selections":a.selections,"completed":third,"tamperRejected":True,"pendingPriority":True},
            DAILY:{"status":"cycle_fixture_pass","selections":d.selections,"completed":v,"pendingPriority":True}}
def status_tests(root,baseline):
    # Status adapter exercises actual historical finalizer and partial checkpoint, without a network request.
    from tests.test_v9_electroverse_status import part
    root.mkdir();_,source,digest=validate_baseline(baseline)
    fp=status.cache_fingerprint(source);calls=[]
    def runner(command,**kwargs):
        args=command[2:];cwd=Path(kwargs["cwd"])
        if args and args[0]=="collect":
            i=int(args[1]);calls.append(i)
            # Empty-cache fixture: each exact partition has zero expected locations.
            save(status.part_path(cwd,i),part(i,fp,{}))
            save(cwd/status.STATUS_REPORT,{"partition":i,"sourceFingerprint":fp,"complete":True})
            return subprocess.CompletedProcess(command,0,stdout="",stderr="")
        if args and args[0] in ("finalize","validate"):return run_isolated_process(command,**kwargs)
        raise AssertionError("unexpected_status_command")
    prior=None
    for i in range(16):
        out=root/("step-"+str(i));r=status_step(out,baseline,pending=prior,runner=runner)
        if i<15:
            need(r["status"]=="checkpoint","status_premature_completion");prior=out/"retained"
        else:need(r["status"]=="complete","status_completion_"+r.get("reason","unknown"))
    need(calls==list(range(16)),"status_partition_replay")
    return {"status":"cycle_fixture_pass","partitionCalls":calls,"completed":r,"statusNonblocking":True}
def retry_status(out):
    a=P["statusRetry"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"))
        rows=old["rows"]
        need(old["installed"]==91 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==44,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    need(rows[STATUS]["status"]=="cycle_fixture_blocked" and rows[STATUS]["reasonCode"]=="status_completion","prior_status")
    need(rows[FULL]["status"]==rows[DAILY]["status"]=="cycle_fixture_pass" and rows[OVERLAY]["status"]=="signed_daily_overlay_pass","prior_tariff_proof")
    with tempfile.TemporaryDirectory() as t, patch.dict(os.environ,ELECTROVERSE_API_KEY="placeholder"):
        from tests.test_v9_electroverse_status import fixture as status_fixture
        root=Path(t);baseline=root/"status-base";baseline.mkdir();stage=baseline/"staged"
        status_fixture(stage,[])
        need(bool(ev.read_json(stage/ev.CACHE/"manifest.json").get("generatedAt")),"status_fixture_date")
        seal(baseline,S[DAILY],stage,parent_sha=None)
        r=rows[STATUS]
        for key in ("exceptionType","reasonCode","trace"):r.pop(key,None)
        try:r.update(status_tests(root/"status-fixture",baseline),newExecution=True)
        except Exception as e:r.update(status="cycle_fixture_blocked",newExecution=True,**err(e))
        r["priorStatusAudit"]={"runId":a["runId"],"artifactId":a["artifactId"],"reasonCode":"status_completion"}
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":91,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":44,"newExecutions":1,"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    if "statusRetry" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        retry_status(out)
        return
    need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
    a=P["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"))["rows"]
        need(len(old)==len({r["source"] for r in old})==47,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in old),"prior_rows")
        prev=json.loads(z.read("same-run-candidate.json"));need(set(prev["sources"])==set(P["installedNow"]) and prev["status"]=="PASS","installed_delta")
    rows={r["source"]:dict(r,newExecution=False) for r in old if r["source"] not in P["installedNow"]}
    need(len(rows)==44,"remaining_scope")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        with patch.dict(os.environ,ELECTROVERSE_API_KEY="placeholder"):
            try:
                for sid,result in tariff_tests(root/"tariff-fixture").items():rows[sid].update(result,newExecution=True)
            except Exception as e:
                for sid in (FULL,DAILY):rows[sid].update(status="cycle_fixture_blocked",newExecution=True,**err(e))
            try:rows[STATUS].update(status_tests(root/"status-fixture",fixture_baseline(root/"status-base")),newExecution=True)
            except Exception as e:rows[STATUS].update(status="cycle_fixture_blocked",newExecution=True,**err(e))
        # Actual signed daily/full/status state is restored separately, not simulated as new acquisition.
        proof={}
        for sid in (FULL,DAILY,STATUS):
            try:proof[sid]=bootstrap(root/sid.replace(":","_"),sid);rows[sid]["signedBootstrap"]=proof[sid]
            except Exception as e:rows[sid]["signedBootstrapError"]=err(e)
        if FULL in proof and DAILY in proof:
            try:
                _,full,_=validate_baseline(root/FULL.replace(":","_"));_,daily,_=validate_baseline(root/DAILY.replace(":","_"))
                ensure_no_rewind(full,daily);need(proof[DAILY]["jobCompletedAt"]>proof[FULL]["jobCompletedAt"],"baseline_order")
                rows[DAILY]["latestSignedBaseline"]={"source":DAILY,"artifactId":proof[DAILY]["artifactId"],"mappedLocations":len(mapped(daily)),"noRewind":True}
            except Exception as e:rows[DAILY]["signedBaselineError"]=err(e)
        try:
            need(DAILY in proof,"signed_daily_required")
            sb=root/STATUS.replace(":","_") if STATUS in proof else None
            # Explicit network guard for actual offline Node overlay scripts.
            guard=root/"deny.cjs";guard.write_text("const net=require('node:net'); const dns=require('node:dns');const deny=()=>{throw new Error('offline_network_forbidden')};net.Socket.prototype.connect=deny;net.connect=deny;net.createConnection=deny;dns.lookup=deny;dns.resolve=deny;")
            def runner(command,**kwargs):
                env=dict(kwargs.pop("env",os.environ));env["NODE_OPTIONS"]="--require="+str(guard)
                return run_isolated_process(command,env=env,**kwargs)
            r=overlay_step(root/"actual-overlay",root/DAILY.replace(":","_"),status_bundle=sb,runner=runner)
            need(r["status"]=="complete" and r["offers"]>0,"overlay_result")
            rows[OVERLAY].update(status="signed_daily_overlay_pass",newExecution=True,execution=r)
        except Exception as e:rows[OVERLAY].update(status="signed_daily_overlay_blocked",newExecution=True,**err(e))
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":91,"supplierCalls":0,"publication":False})
    write(out/"summary.json",{"accounted":44,"newExecutions":4,"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))

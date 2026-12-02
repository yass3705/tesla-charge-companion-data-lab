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
def history_tests(root):
    import copy,io,zipfile,hashlib
    from scripts.v9_electroverse_cycle_history import latest,retain,restore,requested_phase,TITLE,JOB,ARTIFACT
    from scripts.v9_global_closure import REPO_ID
    root.mkdir();baseline=fixture_baseline(root/"initial")
    a=Collector(fail_once="b")
    first=tariff_step(root/"first",baseline,"full",runner=a,chunk_size=2)
    s=retain(root/"state-one",baseline,root/"first",first,chunk_size=2)
    need(s["pending"]["mode"]=="full","retained_full")
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted((root/"state-one").rglob("*")):
            if p.is_file():z.write(p,p.relative_to(root/"state-one").as_posix())
    raw=buf.getvalue();wf=425938005
    def run(i,n):
        return {"id":i,"run_number":n,"workflow_id":wf,"head_branch":"main","event":"schedule","display_title":TITLE,"repository":{"id":REPO_ID},"run_attempt":1,"head_sha":str(i%10)*40,"status":"completed","created_at":"2026-12-01T04:00:00Z"}
    cur,failed,old=run(105,5),run(104,4),run(103,3)
    job={"id":200,"name":JOB,"run_id":103,"head_sha":old["head_sha"],"status":"completed","conclusion":"success"}
    badjob={**job,"run_id":104,"head_sha":failed["head_sha"],"conclusion":"failure"}
    art={"id":300,"name":ARTIFACT,"expired":False,"digest":"sha256:"+hashlib.sha256(raw).hexdigest(),"size_in_bytes":len(raw),"workflow_run":{"id":103,"head_sha":old["head_sha"],"head_branch":"main","repository_id":REPO_ID}}
    key=f"actions/workflows/{wf}/runs?branch=main&event=schedule&per_page=100&page=1"
    records={key:{"workflow_runs":[cur,failed,old]},"actions/runs/104/jobs?per_page=100":{"jobs":[badjob],"total_count":1},"actions/runs/103/jobs?per_page=100":{"jobs":[job],"total_count":1},"actions/runs/103/artifacts?per_page=100":{"artifacts":[art],"total_count":1},"actions/artifacts/300/zip":raw}
    def get(path,**kw):return copy.deepcopy(records[path])
    def select():return latest(cur,wf,REPO_ID,"2026-11-30T00:00:00Z",get)
    selected=select();need(selected[0]["id"]==103,"cycle_failed_job_skip")
    need(restore(selected,root/"restored",get,chunk_size=2)==s,"cycle_restore_exact")
    need(requested_phase(root/"restored","daily",chunk_size=2)=="full","cycle_priority_daily")
    need(requested_phase(root/"restored","status",chunk_size=2)=="full","cycle_priority_status")
    b=root/"restored/baseline";p=root/"restored/pending"
    second=tariff_step(root/"second",b,"daily",pending=p,runner=a,chunk_size=2)
    q=retain(root/"state-two",b,root/"second",second,chunk_size=2)
    need(q["baselineSetSha256"]==s["baselineSetSha256"] and q["pending"] is not None,"cycle_last_good")
    b=root/"state-two/baseline";p=root/"state-two/pending"
    third=tariff_step(root/"third",b,"status",pending=p,runner=a,chunk_size=2)
    final=retain(root/"state-three",b,root/"third",third,chunk_size=2)
    need(final["pending"] is None and final["baselineSetSha256"]!=s["baselineSetSha256"] and a.selections==[["a","b"],["b"],["c"]],"cycle_complete_no_replay")
    need(requested_phase(root/"state-three","daily",chunk_size=2)=="daily","cycle_daily_after_full")
    art["expired"]=True;reject(select,"cycle_state_unavailable");art["expired"]=False
    records["actions/runs/103/artifacts?per_page=100"]={"artifacts":[],"total_count":0}
    reject(select,"cycle_state_unavailable")
    records["actions/runs/103/artifacts?per_page=100"]={"artifacts":[art],"total_count":1}
    art["workflow_run"]["head_sha"]="a"*40;reject(select,"cycle_artifact_origin");art["workflow_run"]["head_sha"]=old["head_sha"]
    records["actions/artifacts/300/zip"]=raw+b"tamper"
    reject(lambda:restore(selected,root/"corrupt",get,chunk_size=2),"cycle_zip_integrity")
    records["actions/artifacts/300/zip"]=raw
    records[key]={"workflow_runs":[cur]}
    need(select() is None,"cycle_bootstrap_only_first")
    return {"status":"tariff_history_fixture_pass","failedJobSkipped":True,"missingExpiredWrongOriginCorruptRejected":True,"pendingPriority":True,"selections":a.selections,"completed":final,"supplierCalls":0,"publication":False}
def recurring_review(out):
    a=P["historyAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"))
        rows=old["rows"]
        need(old["installed"]==91 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==44,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    need(all(rows[s]["status"]=="cycle_fixture_pass" for s in (FULL,DAILY,STATUS)) and rows[OVERLAY]["status"]=="signed_daily_overlay_pass","cycle_prior_proof")
    with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,ELECTROVERSE_API_KEY="placeholder"):
        try:
            proof=history_tests(Path(t)/"history")
            for sid in (FULL,DAILY):rows[sid].update(historyQualification=proof,newExecution=True)
        except Exception as e:
            for sid in (FULL,DAILY):rows[sid].update(historyQualification={"status":"tariff_history_fixture_blocked",**err(e)},newExecution=True)
    # Keep every prior disposition and review exact parents against the current
    # workflow. A source mentioned in a workflow is not proof of a recurring job.
    import yaml
    workflow=git("show",P["base"]+":.github/workflows/v9-scheduled.yml")
    w=yaml.load(workflow,Loader=yaml.BaseLoader)
    jobs=w["jobs"];crons=[x["cron"] for x in w["on"]["schedule"]]
    need(len(crons)==37,"prior_cron_scope")
    for sid,r in rows.items():
        parents=[]
        for p in r.get("parentContracts",[]):
            source=p["source"]
            matches=[name for name,j in jobs.items() if source in json.dumps(j)]
            parents.append({"source":source,"workflowMentions":matches,"previouslyScheduled":p.get("parentScheduled"),"currentGenerationVerified":False})
        r["recurringReview"]={"group":r.get("implementationGroup"),"parents":parents,"sourceWorkflowMentions":[name for name,j in jobs.items() if sid in json.dumps(j)],"cadenceInstalledByAudit":False}
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":91,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":44,"newExecutions":2,"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"historyQualification":rows[FULL]["historyQualification"]["status"],"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
def status_history_tests(root):
    import io,zipfile,hashlib
    from scripts.v9_electroverse_status_history import advance,validate,optional_status
    from scripts.v9_electroverse_cycle_history import restore
    from tests.test_v9_electroverse_status import fixture as status_fixture,part
    root.mkdir()
    def baseline(name,date):
        b=root/name;b.mkdir();stage=b/"staged"
        status_fixture(stage,[])
        m=ev.read_json(stage/ev.CACHE/"manifest.json");m["generatedAt"]=date
        ev.write_json(stage/ev.CACHE/"manifest.json",m)
        seal(b,S[DAILY],stage,parent_sha=None)
        return b
    a=baseline("tariff-a","2026-11-28T00:00:00Z")
    b=baseline("tariff-b","2026-11-29T00:00:00Z")
    da=validate_baseline(a)[2];db=validate_baseline(b)[2]
    need(da!=db,"status_history_distinct_parents")
    calls=[]
    def runner(command,**kwargs):
        args=command[2:];cwd=Path(kwargs["cwd"])
        if args and args[0]=="collect":
            i=int(args[1]);fp=status.cache_fingerprint(cwd);calls.append((i,fp))
            save(status.part_path(cwd,i),part(i,fp,{}))
            save(cwd/status.STATUS_REPORT,{"partition":i,"sourceFingerprint":fp,"complete":True})
            return subprocess.CompletedProcess(command,0,stdout="",stderr="")
        if args and args[0] in ("finalize","validate"):return run_isolated_process(command,**kwargs)
        raise AssertionError("unexpected_status_command")
    q=advance(root/"one",a,runner=runner)
    need(q["pending"]["parentSetSha256"]==da and q["pending"]["partitions"]==1,"status_history_initial")
    prior=root/"one/history";buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(prior.rglob("*")):
            if f.is_file():z.write(f,f.relative_to(prior).as_posix())
    raw=buf.getvalue();art={"id":123,"digest":"sha256:"+hashlib.sha256(raw).hexdigest(),"size_in_bytes":len(raw)}
    def get(path,**kw):return raw
    restored=root/"restored"
    need(restore(({}, {}, art),restored,get,validator=validate)==q,"status_history_restore")
    prior=restored
    for i in range(1,16):
        out=root/("resume-"+str(i));q=advance(out,b,previous=prior,runner=runner);prior=out/"history"
        if i<15:need(q["pending"]["parentSetSha256"]==da and q["pending"]["partitions"]==i+1,"status_history_pinned")
    need(q["pending"] is None and q["lastGood"]["parentSetSha256"]==da and [i for i,fp in calls]==list(range(16)) and len({fp for i,fp in calls})==1,"status_history_exact_completion")
    need(optional_status(a,prior)[1]["selected"] is True,"status_history_compatible")
    need(optional_status(b,prior)[1]["reason"]=="optional_status_provenance_mismatch","status_history_mismatch")
    n=advance(root/"next",b,previous=prior,runner=runner)
    need(n["pending"]["parentSetSha256"]==db and n["lastGood"]==q["lastGood"] and calls[-1][0]==0 and calls[-1][1]!=calls[0][1],"status_history_next_generation")
    need(optional_status(b,root/"next/history")[0] is None,"status_history_nonblocking")
    cp=root/"next/history/pending/checkpoint.json";x=json.loads(cp.read_bytes());x["parentSetSha256"]=da;write(cp,x)
    reject(lambda:validate(root/"next/history"),"status_history_checkpoint")
    need(optional_status(b,root/"next/history")[1]["reason"]=="optional_status_bundle_invalid","status_history_invalid_nonblocking")
    return {"status":"status_history_fixture_pass","partitionCalls":[i for i,fp in calls],"pinnedParentPreserved":True,"lastGoodPreserved":True,"wrongParentRejected":True,"optionalMismatchNonblocking":True,"supplierCalls":0,"publication":False}
def status_history_review(out):
    a=P.get("statusHistoryRetry",P["statusHistoryAudit"])
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==91 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==44,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    need(all(rows[s]["historyQualification"]["status"]=="tariff_history_fixture_pass" for s in (FULL,DAILY)),"tariff_history_required")
    with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,ELECTROVERSE_API_KEY="placeholder"):
        try:proof=status_history_tests(Path(t)/"status-history")
        except Exception as e:proof={"status":"status_history_fixture_blocked",**err(e)}
    for sid in (STATUS,OVERLAY):rows[sid].update(statusHistoryQualification=proof,newExecution=True)
    if "statusHistoryRetry" in P:
        for sid in (STATUS,OVERLAY):
            rows[sid]["priorStatusHistoryAudit"]={"runId":a["runId"],"artifactId":a["artifactId"],"exceptionType":"NameError","failedLine":249}
    # A single accounting for all 44, without claiming unrelated methods executed.
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":91,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":44,"newExecutions":2,"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"statusHistoryQualification":proof["status"],"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    need(proof["status"]=="status_history_fixture_pass","status_history_qualification_failed")
def scheduled_fixture(root):
    from scripts.v9_electroverse_scheduled import tariff_advance,status_advance,request,DAILY_CRON,FULL_CRON,STATUS_CRON
    root.mkdir();b=fixture_baseline(root/"initial");a=Collector(fail_once="b")
    first,m=tariff_advance(root/"one",request(FULL_CRON),initial=b,runner=a,chunk_size=2)
    need(first["status"]=="checkpoint","scheduled_first_checkpoint")
    def forbid(*args,**kwargs):raise AssertionError("unexpected_provider_phase")
    r=status_advance(root/"status-deferred",root/"one/state",runner=forbid,chunk_size=2)
    need(r["status"]=="deferred" and r["reason"]=="tariff_pending","scheduled_status_deferred")
    second,m=tariff_advance(root/"two",request(DAILY_CRON),previous=root/"one/state",runner=a,chunk_size=2)
    need(second["status"]=="checkpoint" and second["mode"]=="full","scheduled_full_priority")
    third,m=tariff_advance(root/"three",request(DAILY_CRON),previous=root/"two/state",runner=a,chunk_size=2)
    need(third["status"]=="complete" and third["mode"]=="full" and m["pending"] is None,"scheduled_full_complete")
    need(a.selections==[["a","b"],["b"],["c"]] and (root/"three/collection/manifest.json").is_file(),"scheduled_exact_retries")
    need(request(STATUS_CRON)=="status","scheduled_status_slot")
    reject(lambda:request("0 0 * * *"),"electroverse_cron")
    return {"status":"scheduled_entrypoint_fixture_pass","onePhasePerSlot":True,"statusDeferredDuringPendingTariffs":True,"exactRetries":a.selections,"completed":m,"supplierCalls":0,"publication":False}
def schedule_candidate(out):
    import yaml
    from scripts.v9_electroverse_scheduled import DAILY_CRON,FULL_CRON,STATUS_CRON,STATUS_JOB,STATUS_ARTIFACT
    from scripts.v9_electroverse_cycle_history import JOB,ARTIFACT,TITLE
    base=git("show",P["base"]+":.github/workflows/v9-scheduled.yml")
    old=yaml.load(base,Loader=yaml.BaseLoader)
    crons=[x["cron"] for x in old["on"]["schedule"]];new_crons=[DAILY_CRON,FULL_CRON,STATUS_CRON]
    need(len(crons)==37 and not set(crons)&set(new_crons),"schedule_overlap")
    head=git("rev-parse","HEAD").strip()
    def expr(t):return "$"+"{{ "+t+" }}"
    condition="("+" || ".join("github.event.schedule == '"+x+"'" for x in new_crons)+")"
    oldname=old["run-name"];prefix="$"+"{{"
    newname=oldname.replace(prefix,prefix+" "+condition+" && '"+TITLE+"' || ",1)
    group=old["concurrency"]["group"]
    need(prefix in group,"schedule_group")
    newgroup=group.replace(prefix,prefix+" "+condition+" && 'electroverse' || ",1)
    new=base.replace("run-name: "+oldname,"run-name: "+newname,1).replace("group: "+group,"group: "+newgroup,1).replace("  workflow_dispatch:\n","".join("    - cron: '"+x+"'\n" for x in new_crons)+"  workflow_dispatch:\n",1)
    def job(name,slots,artifact):
        cond=" || ".join("github.event.schedule == '"+s+"'" for s in slots)
        return "\n".join(["  "+name+":","    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && ("+cond+")","    runs-on: ubuntu-24.04","    timeout-minutes: 180","    permissions:","      contents: read","      actions: read","    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false","      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'","      - uses: actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020","        with:","          node-version: '22'","      - name: Verify checkout safety","        run: python scripts/public_safety_check.py .","      - name: Advance exactly one provider phase","        env:","          GH_TOKEN: "+expr("github.token"),"          ELECTROVERSE_API_KEY: "+expr("secrets.ELECTROVERSE_API_KEY"),"          SLOT: "+expr("github.event.schedule"),'        run: python scripts/v9_electroverse_scheduled.py --cron "$SLOT" --out "$RUNNER_TEMP/ev"',"      - name: Verify retained state",'        run: python scripts/public_safety_check.py "$RUNNER_TEMP/ev/result/state"',"      - uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: "+artifact,"          path: "+expr("runner.temp")+"/ev/result/state","          if-no-files-found: error","          retention-days: 30","      - name: Retain phase result","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: "+name+"-proof","          path: "+expr("runner.temp")+"/ev/result/result.json","          if-no-files-found: error","          retention-days: 30"])
    new=new.rstrip()+"\n\n"+job(JOB,[DAILY_CRON,FULL_CRON],ARTIFACT)+"\n\n"+job(STATUS_JOB,[STATUS_CRON],STATUS_ARTIFACT)+"\n"
    after=yaml.load(new,Loader=yaml.BaseLoader)
    need([x["cron"] for x in after["on"]["schedule"]]==crons+new_crons,"schedule_scope")
    need({k:v for k,v in after["on"].items() if k!="schedule"}=={k:v for k,v in old["on"].items() if k!="schedule"},"schedule_triggers")
    need(set(after["jobs"])-set(old["jobs"])=={JOB,STATUS_JOB} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"schedule_existing_jobs")
    need(all(after[k]==old[k] for k in old if k not in ("run-name","concurrency","on","jobs")),"schedule_global")
    path=out/"v9-scheduled-electroverse.yml.reviewed";path.write_text(new)
    return {"status":"candidate_review_required","candidateSha256":sha(path.read_bytes()),"checkout":head,"dailyCronUtc":DAILY_CRON,"fullCronUtc":FULL_CRON,"proposedStatusCronUtc":STATUS_CRON,"existingCrons":37,"candidateCrons":40,"installed":False,"statusQuotaReviewPending":True,"collectionArtifactAndOverlayAdmissionPending":True,"publication":False}
def scheduled_review(out):
    a=P["scheduledAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==91 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==44,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    need(all(rows[s]["statusHistoryQualification"]["status"]=="status_history_fixture_pass" for s in (STATUS,OVERLAY)),"status_history_required")
    with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,ELECTROVERSE_API_KEY="placeholder"):
        try:proof=scheduled_fixture(Path(t)/"scheduled")
        except Exception as e:proof={"status":"scheduled_entrypoint_fixture_blocked",**err(e)}
    for sid in (FULL,DAILY,STATUS,OVERLAY):rows[sid].update(scheduledQualification=proof,newExecution=True)
    candidate={"status":"not_generated"}
    if proof["status"]=="scheduled_entrypoint_fixture_pass":
        try:candidate=schedule_candidate(out)
        except Exception as e:candidate={"status":"candidate_blocked",**err(e)}
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":91,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":44,"newExecutions":4,"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"scheduledQualification":proof["status"],"candidate":candidate,"supplierCalls":0,"publication":False})
    need(proof["status"]=="scheduled_entrypoint_fixture_pass" and candidate["status"]=="candidate_review_required","scheduled_qualification_failed")
def admission_fixture(root):
    import copy,io,zipfile,hashlib
    from scripts.v9_electroverse_scheduled import tariff_advance,status_advance,WORKFLOW
    from scripts.v9_electroverse_admission import locate,proof,admit
    from scripts.v9_electroverse_cycle_history import TITLE,JOB,ARTIFACT
    from scripts.v9_global_closure import REPO_ID
    root.mkdir();b=fixture_baseline(root/"initial");a=Collector(fail_once="b")
    first,m=tariff_advance(root/"one","full",initial=b,runner=a,chunk_size=2)
    need(admit(root/"no-partial","full",root/"one/state",json.loads((root/"one/result.json").read_bytes()),chunk_size=2,build_overlay=False)=={},"admission_checkpoint_not_emitted")
    s=status_advance(root/"defer",root/"one/state",runner=lambda *a,**k:None,chunk_size=2)
    need(admit(root/"no-deferred","status",root/"defer/state",s,chunk_size=2)=={},"admission_deferred_not_emitted")
    second,m=tariff_advance(root/"two","daily",previous=root/"one/state",runner=a,chunk_size=2)
    third,m=tariff_advance(root/"three","daily",previous=root/"two/state",runner=a,chunk_size=2)
    result=json.loads((root/"three/result.json").read_bytes())
    rows=admit(root/"complete","daily",root/"three/state",result,chunk_size=2,build_overlay=False)
    need(set(rows)=={FULL} and rows[FULL]["artifactSetSha256"]==m["baselineSetSha256"],"admission_actual_phase")
    tampered=copy.deepcopy(result);tampered["state"]["baselineSetSha256"]="0"*64
    reject(lambda:admit(root/"tamper","daily",root/"three/state",tampered,chunk_size=2),"admission_state_mismatch")
    run={"id":300,"run_number":1,"workflow_id":WORKFLOW,"head_branch":"main","event":"schedule","display_title":TITLE,"repository":{"id":REPO_ID},"run_attempt":1,"head_sha":"1"*40,"status":"in_progress"}
    j={"id":301,"name":JOB,"run_id":300,"head_sha":run["head_sha"],"status":"completed","conclusion":"success"}
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:z.writestr("result.json",json.dumps(result))
    raw=buf.getvalue()
    art={"id":302,"name":JOB+"-proof","expired":False,"digest":"sha256:"+hashlib.sha256(raw).hexdigest(),"size_in_bytes":len(raw),"workflow_run":{"id":300,"head_sha":run["head_sha"],"head_branch":"main","repository_id":REPO_ID}}
    state={**art,"id":303,"name":ARTIFACT}
    records={"actions/runs/300/jobs?per_page=100":{"jobs":[j],"total_count":1},"actions/runs/300/artifacts?per_page=100":{"artifacts":[state,art],"total_count":2},"actions/artifacts/302/zip":raw}
    def get(path,**kw):return copy.deepcopy(records[path])
    selected,pr=locate(run,JOB,[ARTIFACT,JOB+"-proof"],get)
    need(selected[2]["id"]==303 and proof(pr,get)==result,"admission_exact_provenance")
    j["conclusion"]="failure";reject(lambda:locate(run,JOB,[ARTIFACT,JOB+"-proof"],get),"admission_producer");j["conclusion"]="success"
    art["expired"]=True;reject(lambda:locate(run,JOB,[ARTIFACT,JOB+"-proof"],get),"admission_artifact_unavailable");art["expired"]=False
    records["actions/artifacts/302/zip"]=raw+b"tamper";reject(lambda:proof(pr,get),"admission_proof_zip")
    return {"status":"admission_fixture_pass","checkpointsExcluded":True,"deferredStatusExcluded":True,"actualPhasePreserved":True,"tamperedProofRejected":True,"failedProducerRejected":True,"supplierCalls":0,"publication":False}
def admission_candidate(out):
    import yaml
    from scripts.v9_electroverse_scheduled import DAILY_CRON,FULL_CRON,STATUS_CRON,STATUS_JOB
    from scripts.v9_electroverse_cycle_history import JOB
    q=schedule_candidate(out)
    path=out/"v9-scheduled-electroverse.yml.reviewed";raw=path.read_text()
    old=yaml.load(raw,Loader=yaml.BaseLoader)
    head=git("rev-parse","HEAD").strip()
    def expr(t):return "$"+"{{ "+t+" }}"
    # Diagnostic proof upload cannot invalidate already durable provider state.
    tail=raw.index("\n  "+JOB+":")
    front,evjobs=raw[:tail],raw[tail:]
    evjobs=evjobs.replace("      - name: Retain phase result\n","      - name: Retain phase result\n        continue-on-error: true\n")
    raw=front+evjobs
    lines=["  electroverse-admission:","    needs: ["+JOB+", "+STATUS_JOB+"]","    if: always() && github.ref == 'refs/heads/main' && github.event_name == 'schedule' && (needs."+JOB+".result == 'success' || needs."+STATUS_JOB+".result == 'success')","    runs-on: ubuntu-24.04","    timeout-minutes: 60","    permissions:","      contents: read","      actions: read","    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false","      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'","      - uses: actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020","        with:","          node-version: '22'","      - name: Admit only complete current generations and offline overlay","        env:","          GH_TOKEN: "+expr("github.token"),"          SLOT: "+expr("github.event.schedule"),'        run: python scripts/v9_electroverse_admission.py --cron "$SLOT" --out "$RUNNER_TEMP/ev-admission"',"      - name: Safety check and expose admission decisions","        id: safe","        run: |",'          python scripts/public_safety_check.py "$RUNNER_TEMP/ev-admission"','          python - <<\'PY\'',"          import json,os","          from pathlib import Path",'          p=Path(os.environ["RUNNER_TEMP"])/"ev-admission/result/admission.json"','          rows=json.loads(p.read_bytes())["rows"]','          with open(os.environ["GITHUB_OUTPUT"],"a") as f:','              for sid in ("FR:electroverse_full","FR:electroverse_daily","FR:electroverse_status","FR:electroverse_overlay"): print(sid.replace(":","_")+"="+rows.get(sid,{}).get("status","absent"),file=f)',"          PY","      - name: Retain admission proof","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-electroverse-admission-proof","          path: |","            "+expr("runner.temp")+"/ev-admission/result/admission.json","            "+expr("runner.temp")+"/ev-admission/provenance.json","          if-no-files-found: error","          retention-days: 30"]
    for sid in (FULL,DAILY,STATUS,OVERLAY):
        slug=sid.replace(":","_")
        lines+=["      - name: Retain validated "+sid,"        if: steps.safe.outputs."+slug+" == 'ok'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-collection-"+slug,"          path: |","            "+expr("runner.temp")+"/ev-admission/result/collections/"+slug+"/manifest.json","            "+expr("runner.temp")+"/ev-admission/result/collections/"+slug+"/objects","          if-no-files-found: error","          retention-days: 30"]
    raw=raw.rstrip()+"\n\n"+"\n".join(lines)+"\n"
    after=yaml.load(raw,Loader=yaml.BaseLoader)
    need(set(after["jobs"])-set(old["jobs"])=={"electroverse-admission"} and all(after["jobs"][k]==v for k,v in old["jobs"].items() if k not in (JOB,STATUS_JOB)),"admission_other_jobs")
    need("ELECTROVERSE_API_KEY" not in json.dumps(after["jobs"]["electroverse-admission"]),"admission_no_key")
    path.write_text(raw)
    q.update(candidateSha256=sha(path.read_bytes()),status="admission_candidate_review_required",collectionArtifactAndOverlayAdmissionPending=False,productionImporterPending=True,overlaySeparated=True,quotaPolicy={"tariffHistoricalPacingUnchanged":True,"statusHistoricalRunLimit":1500,"statusFailureBudget":48,"statusRequestDelayMs":800,"providerQuotaKnown":False,"statusActivationPending":True})
    return q
def admission_review(out):
    a=P["admissionAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==91 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==44,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        prev=json.loads(z.read("summary.json"))
        need(prev["scheduledQualification"]=="scheduled_entrypoint_fixture_pass" and sha(z.read("v9-scheduled-electroverse.yml.reviewed"))==prev["candidate"]["candidateSha256"],"prior_schedule_candidate")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,ELECTROVERSE_API_KEY="placeholder"):
        try:proof=admission_fixture(Path(t)/"admission")
        except Exception as e:proof={"status":"admission_fixture_blocked",**err(e)}
    for sid in (FULL,DAILY,STATUS,OVERLAY):rows[sid].update(admissionQualification=proof,newExecution=True)
    candidate={"status":"not_generated"}
    if proof["status"]=="admission_fixture_pass":
        try:candidate=admission_candidate(out)
        except Exception as e:candidate={"status":"candidate_blocked",**err(e)}
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":91,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":44,"newExecutions":4,"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"admissionQualification":proof["status"],"candidate":candidate,"supplierCalls":0,"publication":False})
    need(proof["status"]=="admission_fixture_pass" and candidate["status"]=="admission_candidate_review_required","admission_qualification_failed")
def residual_review(out):
    from scripts.v9_global_independent_contracts import run
    a=P["independentAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==91 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==44,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        prev=json.loads(z.read("summary.json"))
        need(prev["admissionQualification"]=="admission_fixture_pass" and sha(z.read("v9-scheduled-electroverse.yml.reviewed"))==prev["candidate"]["candidateSha256"],"prior_admission_candidate")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    with tempfile.TemporaryDirectory() as t:
        results=run(Path(t))
        for sid,proof in results.items():
            need(sid in rows,"residual_scope")
            rows[sid].update(independentQualification=proof,newExecution=True)
    # Verify the full workflow metadata pagination beyond the first 100 jobs
    # and keep the already qualified provider/admission fixture untouched.
    from scripts.v9_electroverse_cycle_history import all_items
    def get(path):
        start=100 if path.endswith("page=2") else 0
        return {"total_count":101,"jobs":[{"id":i} for i in range(start,min(101,start+100))]}
    need(len(all_items(get,"jobs?per_page=100","jobs"))==101,"pagination_101")
    candidate=admission_candidate(out)
    need(candidate["status"]=="admission_candidate_review_required","candidate_generation")
    for sid in (FULL,DAILY,STATUS,OVERLAY):rows[sid]["candidateMaintenance"]={"metadataPaginationPass":True,"scannerSingleRoot":True,"productionImporterPending":True,"statusQuotaReviewPending":True}
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":91,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":44,"newExecutions":len(results),"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"independentOutcomes":{sid:proof["status"] for sid,proof in results.items()},"candidate":candidate,"supplierCalls":0,"publication":False})
def residual_retry(out):
    from scripts.v9_global_independent_contracts import retry
    a=P["independentRetry"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==91 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==44,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        prev=json.loads(z.read("summary.json"))
        candidate=z.read("v9-scheduled-electroverse.yml.reviewed")
        need(sha(candidate)==prev["candidate"]["candidateSha256"],"prior_admission_candidate")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    need(rows["FR:fixed_tariff_watch"]["independentQualification"]["status"]=="fixed_watch_continuation_fixture_pass" and rows["CH:plenitude_official"]["independentQualification"]["status"]=="swiss_pinned_projection_pass","preserved_independent_success")
    with tempfile.TemporaryDirectory() as t:
        results=retry(Path(t))
        need(set(results)==set(a["sources"]),"retry_scope")
        for sid,proof in results.items():
            previous=rows[sid].get("independentQualification")
            rows[sid]["priorIndependentQualification"]={"runId":a["runId"],"artifactId":a["artifactId"],"result":previous}
            rows[sid].update(independentQualification=proof,newExecution=True)
    (out/"v9-scheduled-electroverse.yml.reviewed").write_bytes(candidate)
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":91,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":44,"newExecutions":len(results),"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"independentOutcomes":{r["source"]:r["independentQualification"]["status"] for r in rows.values() if "independentQualification" in r},"candidate":prev["candidate"],"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})

def final_residual_review(out):
    import importlib, concurrent.futures
    from scripts.v9_global_operational_suite import test, S, P as suite_plan
    from v9_rebuild.orchestrator import artifact_digest
    a=P["finalResidualAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==91 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==44,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        prev=json.loads(z.read("summary.json"))
        candidate=z.read("v9-scheduled-electroverse.yml.reviewed")
        need(sha(candidate)==prev["candidate"]["candidateSha256"],"prior_admission_candidate")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    targets=set(a["sources"])
    need(len(targets)==19 and targets=={s for s,r in rows.items() if r["status"]=="contract_implementation_required" and "independentQualification" not in r},"exact_19_scope")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);guard=root/"guard";guard.mkdir()
        (guard/"sitecustomize.py").write_text("import socket\\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\\nsocket.socket.connect=denied\\nsocket.socket.connect_ex=denied\\nsocket.create_connection=denied\\nsocket.getaddrinfo=denied\\n".replace("\\n","\n"))
        (guard/"deny.cjs").write_text("const net=require('node:net'); const dns=require('node:dns');const deny=()=>{throw new Error('offline_network_forbidden')};net.Socket.prototype.connect=deny;net.connect=deny;net.createConnection=deny;dns.lookup=deny;dns.resolve=deny;")
        env=dict(os.environ);env["PYTHONPATH"]=str(guard)+os.pathsep+str(ROOT)+os.pathsep+str(ROOT/"scripts");env["NODE_OPTIONS"]="--require="+str(guard/"deny.cjs")
        probe=subprocess.run([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],env=env,capture_output=True,text=True,timeout=10)
        need(probe.returncode!=0 and "offline_network_forbidden" in probe.stderr,"network_guard")
        suites=sorted({x for s in targets for x in suite_plan["suites"][s]})
        tests={}
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            jobs={pool.submit(test,s,guard):s for s in suites}
            for job in concurrent.futures.as_completed(jobs):
                s=jobs[job]
                try:tests[s]=job.result()
                except Exception as e:tests[s]={"status":"FAIL",**err(e)}
                write(out/"suites"/(s+".json"),tests[s])
        def one(sid):
            proof={"status":"contract_still_open","freshAcquisition":False,"recurringQualification":False,"suiteResults":[tests[x] for x in suite_plan["suites"][sid]]}
            stage=root/sid.replace(":","_");stage.mkdir()
            spec=S[sid]
            try:
                need(all(x["status"]=="PASS" for x in proof["suiteResults"]),"offline_suite")
                proof["stage"]="signed_input_restore"
                rec=restore_receipt(spec["evidence"],stage)
                need(rec["sourceId"]==sid and rec["technicalValidation"]=="PASS","source_receipt")
                proof.update(artifactId=rec["artifactId"],artifactSetSha256=rec["artifactSetSha256"],acquisitionKind=rec.get("acquisitionKind"))
                proof["stage"]="actual_validator"
                mod=importlib.import_module("v9_rebuild."+spec["module"])
                # Execute validation in a network-denied subprocess. No collector is called.
                code="import importlib,sys; from pathlib import Path; m=importlib.import_module('v9_rebuild.'+sys.argv[1]); args=[Path(sys.argv[2])]; args.extend(sys.argv[3:]); m.validate_output(*args)"
                args=[spec["method"]] if spec["module"]=="cwd_script" else []
                p=subprocess.run([sys.executable,"-c",code,spec["module"],str(stage),*args],cwd=ROOT,env=env,capture_output=True,text=True,timeout=300)
                need(p.returncode==0,"signed_validator_failed")
                need(artifact_digest(stage)[0]==rec["artifactSetSha256"],"validator_mutated_signed_input")
                proof["signedValidatorPass"]=True
                proof["stage"]="integrity_tamper"
                fs=rec.get("files",rec.get("sourceFiles"))
                file=stage/fs[0]["path"];raw=file.read_bytes()
                file.write_bytes(raw+b" ")
                try:need(artifact_digest(stage)[0]!=rec["artifactSetSha256"],"tamper_not_detected")
                finally:file.write_bytes(raw)
                proof["tamperDetected"]=True
                # Actual independent archive-derived rebuilds, using signed source inputs only.
                if sid in {"CH:cpi_finalization","BE:final_gap_archive","GB:midhope_verified","CH:ail_emoti","CH:ebs_ecarup","CH:ewo_ecarup","CH:ecarup_owner","CH:iwb_basel"}:
                    proof["stage"]="signed_input_rebuild"
                    dest=root/(sid.replace(":","_")+"-rebuilt")
                    code="import importlib,sys; from pathlib import Path; from unittest.mock import patch; m=importlib.import_module('v9_rebuild.'+sys.argv[1]); args=[Path(sys.argv[3])]; args.extend(sys.argv[4:]); p=patch.object(m,'ROOT',Path(sys.argv[2])); p.start(); m.run(*args); p.stop()"
                    p=subprocess.run([sys.executable,"-c",code,spec["module"],str(stage),str(dest),*args],cwd=ROOT,env=env,capture_output=True,text=True,timeout=480)
                    if p.returncode==0:
                        proof["actualSignedRebuildPass"]=True
                        proof["rebuiltSetSha256"]=artifact_digest(dest)[0]
                    else:
                        proof["actualSignedRebuildPass"]=False
                        proof["rebuildExceptionTypes"]=sorted(set(__import__("re").findall(r"^([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception)):",p.stderr,__import__("re").M)))
                if sid=="FR:atlante_fr_it":
                    import gzip
                    from scripts.atlante.extract_atlante import make_unified,validate_unified,country_view
                    from v9_rebuild.atlante_fr_it import OUTPUTS
                    docs={k:json.loads(gzip.decompress((stage/v).read_bytes())) for k,v in OUTPUTS.items()}
                    unified=make_unified(docs);validate_unified(unified)
                    need(all(country_view(unified,k)==v for k,v in docs.items()),"atlante_lossless")
                    proof["losslessUnifiedParityPass"]=True
                proof["status"]="signed_offline_checks_pass_recurring_pending"
                proof["stage"]="recurring_parent_or_acquisition_contract"
                proof["remainingContract"]=rows[sid].get("recurringReview",{})
            except Exception as e:proof.update(**err(e))
            return proof
        # Run serially to limit artifact storage and avoid redundant supplier traffic.
        for sid in sorted(targets):
            rows[sid].update(finalResidualQualification=one(sid),newExecution=True)
            write(out/"individual"/(sid.replace(":","_")+".json"),rows[sid])
    (out/"v9-scheduled-electroverse.yml.reviewed").write_bytes(candidate)
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":91,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":44,"newExecutions":19,"finalResidualOutcomes":{s:rows[s]["finalResidualQualification"]["status"] for s in sorted(targets)},"candidate":prev["candidate"],"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})


def final_residual_repair(out):
    """Repair actual execution failures, retain all other reports unchanged."""
    from scripts.v9_global_operational_suite import S
    from scripts.v9_global_recurring_chains import national
    from scripts.v9_global_closure import safe_path
    from v9_rebuild import cwd_script,belib,swiss_bundle
    from v9_rebuild.orchestrator import artifact_digest
    import importlib,re
    a=P["finalResidualRepair"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==91 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==44,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        prev=json.loads(z.read("summary.json"))
        candidate=z.read("v9-scheduled-electroverse.yml.reviewed")
        need(sha(candidate)==prev["candidate"]["candidateSha256"],"prior_admission_candidate")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    targets={s for s,r in rows.items() if r.get("finalResidualQualification",{}).get("status")=="contract_still_open" or r.get("finalResidualQualification",{}).get("actualSignedRebuildPass") is False}
    need(targets==set(a["sources"]) and len(targets)==7,"repair_scope")
    def exact_bundle(stage):
        rec=json.loads((ROOT/S["CH:swiss_bundle"]["evidence"]).read_bytes())
        fs=rec["files"];prefix="objects/CH_swiss_bundle/"+rec["artifactSetSha256"]+"/"
        with archive(rec["runId"],rec["runHeadSha"],rec["artifactId"],rec["artifactZipSha256"],None) as z:
            m=json.loads(z.read("manifest.json"))
            matching=[r for r in m["sources"] if r["source"]=="CH:swiss_bundle"]
            need(len(matching)==1 and matching[0]["status"]=="ok" and matching[0]["artifact_set_sha256"]==rec["artifactSetSha256"],"bundle_exact_manifest")
            need(matching[0]["files"]==sorted(fs,key=lambda f:f["path"]),"bundle_manifest_files")
            for f in fs:
                p=stage/safe_path(f["path"]);raw=z.read(prefix+f["path"])
                need(len(raw)==f["bytes"] and sha(raw)==f["sha256"],"bundle_file_integrity")
                p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
        need(artifact_digest(stage)[0]==rec["artifactSetSha256"],"bundle_set_integrity")
        return rec
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);guard=root/"guard";guard.mkdir()
        (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
        env={k:v for k,v in os.environ.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
        env["PYTHONPATH"]=str(guard)+os.pathsep+str(ROOT)+os.pathsep+str(ROOT/"scripts")
        probe=subprocess.run([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],env=env,capture_output=True,text=True,timeout=10)
        need(probe.returncode!=0 and "offline_network_forbidden" in probe.stderr,"network_guard")
        n=root/"national";n.mkdir();pin,m=national(n);d=m["sha256"]
        def invoke(code,args,env2):
            p=subprocess.run([sys.executable,"-c",code,*map(str,args)],env=env2,cwd=ROOT,capture_output=True,text=True,timeout=900)
            return p
        def diagnostic(p):
            return {"returnCode":p.returncode,"exceptionTypes":sorted(set(re.findall(r"^([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception)):",p.stderr,re.M)))}
        def compare_payload(a,b):
            def normal(v):
                if isinstance(v,dict):return {k:normal(x) for k,x in v.items() if k not in ("generatedAt","updatedAt","retrievedAt")}
                if isinstance(v,list):return [normal(x) for x in v]
                return v
            return normal(json.loads(a.read_bytes()))==normal(json.loads(b.read_bytes()))
        for sid in sorted(targets):
            prior=rows[sid]["finalResidualQualification"];proof={"status":"repair_blocked","freshAcquisition":False,"recurringQualification":False,"priorRunId":a["runId"],"priorResult":prior}
            stage=root/(sid.replace(":","_")+"-signed");stage.mkdir();dest=root/(sid.replace(":","_")+"-rebuilt")
            try:
                spec=S[sid];proof["stage"]="restore"
                rec=exact_bundle(stage) if sid=="CH:swiss_bundle" else restore_receipt(spec["evidence"],stage)
                need(rec["sourceId"]==sid and rec["technicalValidation"]=="PASS","source_receipt")
                proof.update(artifactId=rec["artifactId"],artifactSetSha256=rec["artifactSetSha256"])
                proof["stage"]="validate_signed"
                if sid=="FR:belib":
                    belib.validate_output(stage)
                    proof["signedValidatorPass"]=True
                    proof["status"]="belib_signed_chain_validated_recurring_pending"
                elif sid=="CH:swiss_bundle":
                    # Exact object prefix avoids the ambiguous national-file suffix.
                    swiss_bundle.validate_output(stage)
                    proof["signedValidatorPass"]=True
                    source=root/"bundle-input";source.mkdir()
                    for name in swiss_bundle.verify_inputs(stage,built=True):
                        p=source/name;p.parent.mkdir(parents=True,exist_ok=True)
                        original=stage/("input_snapshot/"+name if name==str(swiss_bundle.NATIONAL) else name)
                        shutil.copy2(original,p)
                    shutil.copy2(stage/"input-manifest.json",source/"input-manifest.json")
                    proof["stage"]="bundle_rebuild"
                    p=invoke("from pathlib import Path; import sys; from v9_rebuild.swiss_bundle import run; run(Path(sys.argv[1]),Path(sys.argv[2]))",[dest,source],env)
                    proof.update(rebuildProcess=diagnostic(p))
                    need(p.returncode==0,"bundle_rebuild_failed")
                    need(compare_payload(stage/swiss_bundle.BUNDLE,dest/swiss_bundle.BUNDLE),"bundle_semantic_parity")
                    proof.update(actualSignedRebuildPass=True,rebuiltSetSha256=artifact_digest(dest)[0],status="bundle_exact_rebuild_pass_recurring_pending")
                else:
                    method=spec["method"];env2=dict(env)
                    if sid in {"CH:ecarup_owner","CH:ewo_ecarup"}:
                        need(rec["nationalParent"]["responseSha256"]==d,"national_parent_mismatch")
                        env2.update(TCC_CH_OICP_FILE=str(pin),TCC_CH_OICP_SHA256=d)
                        proof["nationalSha256"]=d
                    validator="import sys; from pathlib import Path; from v9_rebuild.cwd_script import validate_output; validate_output(Path(sys.argv[1]),sys.argv[2])"
                    p=invoke(validator,[stage,method],env2);proof["validatorProcess"]=diagnostic(p)
                    need(p.returncode==0,"signed_validator_failed")
                    proof["signedValidatorPass"]=True
                    proof["stage"]="actual_rebuild"
                    # Use exact signed data and current method code explicitly, not a missing script in the archive.
                    shutil.copytree(stage,dest)
                    script=ROOT/cwd_script.METHODS[method][0]
                    output=Path(cwd_script.METHODS[method][1])
                    proof["methodSha256"]=sha(script.read_bytes())
                    (dest/output).unlink()
                    p=subprocess.run([sys.executable,str(script)],env=env2,cwd=dest,capture_output=True,text=True,timeout=600)
                    proof["rebuildProcess"]=diagnostic(p)
                    need(p.returncode==0,"historical_method_failed")
                    p=invoke(validator,[dest,method],env2)
                    proof["rebuiltValidatorProcess"]=diagnostic(p);need(p.returncode==0,"rebuilt_validator_failed")
                    need(compare_payload(stage/output,dest/output),"rebuild_semantic_parity")
                    proof.update(actualSignedRebuildPass=True,rebuiltSetSha256=artifact_digest(dest)[0],status="signed_rebuild_pass_recurring_pending")
                need(artifact_digest(stage)[0]==rec["artifactSetSha256"],"signed_input_mutation")
                proof["stage"]="recurring_contract"
            except Exception as e:proof.update(**err(e))
            rows[sid].update(finalResidualRepair=proof,newExecution=True)
            write(out/"individual"/(sid.replace(":","_")+".json"),rows[sid])
        need(sha(pin.read_bytes())==d,"national_modified")
    (out/"v9-scheduled-electroverse.yml.reviewed").write_bytes(candidate)
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":91,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":44,"newExecutions":7,"repairOutcomes":{s:rows[s]["finalResidualRepair"]["status"] for s in sorted(targets)},"candidate":prev["candidate"],"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})


def recurring_candidate_review(out):
    """Diagnose bundle parity and qualify concrete schedule changes without activation."""
    import copy,gzip,re,yaml
    from scripts.v9_global_closure import safe_path,REPO_ID
    from scripts.v9_global_operational_suite import S
    from scripts.v9_global_recurring_chains import national
    from scripts.v9_swiss_shared_projection import project,ROUTES
    from scripts.v9_fixed_core_scheduled import latest,restore,bootstrap,WORKFLOW,TITLE,job_name,artifact_name
    from scripts.v9_global_last_good import packed
    from scripts.v9_verified_renewal_inputs import fixed_continuation
    from v9_rebuild import swiss_bundle,france_fixed_watch
    from tests import test_v9_france_fixed_watch as fixture
    a=P["recurringCandidateAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==91 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==44,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        prev=json.loads(z.read("summary.json"))
        candidate=z.read("v9-scheduled-electroverse.yml.reviewed")
        need(sha(candidate)==prev["candidate"]["candidateSha256"],"prior_admission_candidate")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    def record(sid,fn):
        try:proof=fn()
        except Exception as e:proof={"status":"blocked",**err(e)}
        rows[sid].update(recurringCandidateReview=proof,newExecution=True)
        return proof
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);guard=root/"guard";guard.mkdir()
        (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
        env={k:v for k,v in os.environ.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
        env["PYTHONPATH"]=str(guard)+os.pathsep+str(ROOT)+os.pathsep+str(ROOT/"scripts")
        probe=subprocess.run([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],env=env,capture_output=True,text=True,timeout=10)
        need(probe.returncode!=0 and "offline_network_forbidden" in probe.stderr,"network_guard")
        def bundle():
            rec=json.loads((ROOT/S["CH:swiss_bundle"]["evidence"]).read_bytes())
            stage=root/"bundle-signed";stage.mkdir()
            fs=rec["files"];prefix="objects/CH_swiss_bundle/"+rec["artifactSetSha256"]+"/"
            with archive(rec["runId"],rec["runHeadSha"],rec["artifactId"],rec["artifactZipSha256"],None) as z:
                for f in fs:
                    p=stage/safe_path(f["path"]);raw=z.read(prefix+f["path"])
                    need(len(raw)==f["bytes"] and sha(raw)==f["sha256"],"bundle_file_integrity")
                    p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
            need(artifact_digest(stage)[0]==rec["artifactSetSha256"],"bundle_set_integrity")
            swiss_bundle.validate_output(stage)
            source=root/"bundle-source";source.mkdir()
            for name in swiss_bundle.verify_inputs(stage,built=True):
                p=source/name;p.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(stage/("input_snapshot/"+name if name==str(swiss_bundle.NATIONAL) else name),p)
            shutil.copy2(stage/"input-manifest.json",source/"input-manifest.json")
            rebuilt=root/"bundle-current"
            code="from pathlib import Path; import sys; from v9_rebuild.swiss_bundle import run; run(Path(sys.argv[1]),Path(sys.argv[2]))"
            p=subprocess.run([sys.executable,"-c",code,str(rebuilt),str(source)],env=env,cwd=ROOT,capture_output=True,text=True,timeout=600)
            need(p.returncode==0,"bundle_rebuild_failed")
            before=json.loads((stage/swiss_bundle.BUNDLE).read_bytes());after=json.loads((rebuilt/swiss_bundle.BUNDLE).read_bytes())
            raw=gzip.decompress((source/swiss_bundle.NATIONAL).read_bytes())
            nat=json.loads(raw)
            def flatten(x):
                if isinstance(x,dict):
                    if isinstance(x.get("EvseID"),str):yield x["EvseID"]
                    for v in x.values():yield from flatten(v)
                elif isinstance(x,list):
                    for v in x:yield from flatten(v)
            national_counts=collections.Counter(flatten(nat))
            duplicates={k for k,v in national_counts.items() if v>1}
            old_by={r["evseId"]:r for r in before["evses"] if r["evseId"] not in duplicates}
            new_by={r["evseId"]:r for r in after["evses"] if r["evseId"] not in duplicates}
            common=set(old_by)&set(new_by)
            changed={k for k in common if old_by[k]!=new_by[k]}
            fields=collections.Counter(f for k in changed for f in set(old_by[k])|set(new_by[k]) if old_by[k].get(f)!=new_by[k].get(f))
            diff_ids=collections.Counter(r["evseId"] for r in after["evses"])
            suspect=[r for r in after["evses"] if r["evseId"] in duplicates]
            no_bad_tariff=all(r.get("ambiguousNationalEvseId") is True and r["directTariffStatus"]=="unresolved" and not r["directTariffs"] for r in suspect)
            exact_scope=diff_ids==national_counts
            # Re-execute the exact archived constructor and guard on identical input to separate code changes from data changes.
            historical=root/"bundle-archived-method";historical.mkdir()
            for name in (swiss_bundle.SCRIPT,swiss_bundle.GUARD):
                dst=historical/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(stage/name,dst)
            previous=root/"bundle-historical"
            code2="from pathlib import Path; import sys; from unittest.mock import patch; from v9_rebuild import swiss_bundle as m; p=patch.object(m,'ROOT',Path(sys.argv[1])); p.start(); m.run(Path(sys.argv[2]),Path(sys.argv[3])); p.stop()"
            p2=subprocess.run([sys.executable,"-c",code2,str(historical),str(previous),str(source)],env=env,cwd=ROOT,capture_output=True,text=True,timeout=600)
            archived_parity=False
            if p2.returncode==0:
                hist=json.loads((previous/swiss_bundle.BUNDLE).read_bytes())
                archived_parity={k:v for k,v in hist.items() if k!="generatedAt"}=={k:v for k,v in before.items() if k!="generatedAt"}
            proof={"status":"bundle_duplicate_quarantine_parity_pass" if exact_scope and no_bad_tariff and not changed and set(old_by)==set(new_by) and archived_parity else "bundle_parity_blocked",
              "archivedConstructorReproduced":archived_parity,"archivedConstructorReturnCode":p2.returncode,"sameNationalInputSha256":sha(raw),"beforeCounts":before["counts"],"afterCounts":after["counts"],
              "nationalDuplicateIds":len(duplicates),"duplicateRecords":len(suspect),"allNationalRecordsRetained":exact_scope,"duplicateTariffsQuarantined":no_bad_tariff,
              "nonAmbiguousChanged":len(changed),"changedFields":dict(fields),"missingNonAmbiguous":len(set(old_by)-set(new_by)),"extraNonAmbiguous":len(set(new_by)-set(old_by)),
              "sourceStatsChanged":before["sourceStats"]!=after["sourceStats"],"currentMethodSha256":sha((ROOT/swiss_bundle.SCRIPT).read_bytes()),"archivedMethodSha256":sha((stage/swiss_bundle.SCRIPT).read_bytes()),"freshAcquisition":False}
            write(out/"bundle-parity-diagnostic.json",proof)
            return proof
        record("CH:swiss_bundle",bundle)
        n=root/"national";n.mkdir();pin,m=national(n)
        try:
            g=project(root/"swiss-projections",pin,m["sha256"],ROUTES)
            write(out/"swiss-expanded-generation.json",g)
            all_pass=all(v["status"]=="ok" for v in g["rows"].values()) and len(g["rows"])==12
            for sid in ("CH:ionity_national","CH:lidl_official","CH:plenitude_official"):
                rows[sid].update(recurringCandidateReview={"status":"shared_projection_schedule_candidate_pass" if all_pass else "shared_projection_regression_blocked","execution":g["rows"][sid],"all12Passed":all_pass,"freshTariffProof":False},newExecution=True)
        except Exception as e:
            all_pass=False
            for sid in ("CH:ionity_national","CH:lidl_official","CH:plenitude_official"):
                rows[sid].update(recurringCandidateReview={"status":"blocked",**err(e)},newExecution=True)
        def watch():
            sid="FR:fixed_tariff_watch";spec=S[sid];module=france_fixed_watch
            home=root/"watch";home.mkdir();signed=home/"signed";init=bootstrap(signed,spec,module)
            fix=home/"fixtures";fix.mkdir();seeds=fixture.seed_files(fix)
            initial=home/"initial";initial.mkdir();stage=initial/"staged"
            module.run(stage,seeds=seeds,runner=fixture.runner);seal(initial,spec,stage,parent_sha=None)
            first,_=fixed_continuation(home/"first",spec,module,initial,fixture.runner)
            raw=packed(home/"first")
            def run(i,n):
                return {"id":i,"run_number":n,"workflow_id":WORKFLOW,"head_branch":"main","event":"schedule","display_title":TITLE,"repository":{"id":REPO_ID},"run_attempt":1,"head_sha":str(i%10)*40,"status":"completed","created_at":"2026-12-02T05:23:00Z"}
            cur,failed,old=run(105,5),run(104,4),run(103,3)
            job={"id":200,"name":job_name(sid),"run_id":103,"head_sha":old["head_sha"],"status":"completed","conclusion":"success"}
            bad={**job,"run_id":104,"head_sha":failed["head_sha"],"conclusion":"failure"}
            art={"id":300,"name":artifact_name(sid),"expired":False,"digest":"sha256:"+sha(raw),"size_in_bytes":len(raw),"workflow_run":{"id":103,"head_sha":old["head_sha"],"head_branch":"main","repository_id":REPO_ID}}
            records={f"actions/workflows/{WORKFLOW}/runs?branch=main&event=schedule&per_page=100&page=1":{"workflow_runs":[cur,failed,old]},
            "actions/runs/104/jobs?per_page=100":{"jobs":[bad],"total_count":1},"actions/runs/103/jobs?per_page=100":{"jobs":[job],"total_count":1},"actions/runs/103/artifacts?per_page=100":{"artifacts":[art],"total_count":1},"actions/artifacts/300/zip":raw}
            def get(path,**kw):return copy.deepcopy(records[path])
            selection=latest(cur,sid,get);need(selection[0]["id"]==103,"watch_skip_failure")
            proof=restore(selection,home/"restored",spec,get);need(proof["artifactSetSha256"]==first["artifact_set_sha256"],"watch_last_good")
            second,report=fixed_continuation(home/"second",spec,module,home/"restored",fixture.runner)
            need(all(v["status"]=="unchanged" for v in report["results"]),"watch_continuation")
            art["expired"]=True;reject(lambda:latest(cur,sid,get),"last_good_unavailable");art["expired"]=False
            records["actions/artifacts/300/zip"]=raw+b"tamper";reject(lambda:restore(selection,home/"corrupt",spec,get),"last_good_zip_integrity")
            with patch.dict(fixture.PAGES,{"dream-energy.fr":"recharge coûte 0,98 €/kWh"}):
                try:fixed_continuation(home/"changed",spec,module,home/"second",fixture.runner)
                except (ValueError,RuntimeError):pass
                else:raise ValueError("watch_price_change_accepted")
            need(not (home/"changed/manifest.json").exists(),"watch_partial_admitted")
            return {"status":"fixed_watch_schedule_candidate_pass","signedInitial":init,"firstSetSha256":first["artifact_set_sha256"],"secondSetSha256":second["artifact_set_sha256"],"failedExpiredCorruptRejected":True,"changedPriceRejected":True,"mobiveAcquiredBySameWatch":True,"freshAcquisition":False}
        w=record("FR:fixed_tariff_watch",watch)
        base=git("show",P["base"]+":.github/workflows/v9-scheduled.yml")
        old=yaml.load(base,Loader=yaml.BaseLoader);head=git("rev-parse","HEAD").strip()
        selected=[];new=base
        if all_pass:
            start=new.index("  swiss-shared-projection:\n");end=new.index("\n  fixed-core-renewal:",start)
            section=new[start:end]
            section=re.sub(r"(?m)^          ref: [a-f0-9]{40}$","          ref: "+head,section,count=1)
            extra=["CH:ionity_national","CH:lidl_official","CH:plenitude_official"]
            section=section.replace("CH:saascharge_official\n","CH:saascharge_official "+" ".join(extra)+"\n",1)
            marker="      - name: Require complete validated generation"
            template=section[section.index("      - name: Retain projection CH:saascharge_official"):section.index(marker)]
            additions="".join(template.replace("CH:saascharge_official",sid).replace("CH_saascharge_official",sid.replace(":","_")) for sid in extra)
            section=section.replace(marker,additions+marker,1)
            new=new[:start]+section+new[end:];selected+=extra
        if w["status"]=="fixed_watch_schedule_candidate_pass":
            start=new.index("  fixed-core-renewal:\n");end=new.index("\n  independent-residual-renewal:",start)
            section=new[start:end].replace("  fixed-core-renewal:\n","  fixed-watch-renewal:\n",1)
            section=re.sub(r"(?m)^    name: .*\n","",section,count=1)
            section=re.sub(r"(?ms)^    strategy:\n.*?(?=^    steps:)", "",section,count=1)
            section=re.sub(r"(?m)^          ref: [a-f0-9]{40}$","          ref: "+head,section,count=1)
            section=section.replace("$"+"{{ matrix.source }}","FR:fixed_tariff_watch").replace("$"+"{{ matrix.slug }}","FR_fixed_tariff_watch")
            new=new.rstrip()+"\n\n"+section.rstrip()+"\n";selected.append("FR:fixed_tariff_watch")
        after=yaml.load(new,Loader=yaml.BaseLoader)
        need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in after.items() if k!="jobs"},"global_schedule_changed")
        need(all(after["jobs"][k]==v for k,v in old["jobs"].items() if k!="swiss-shared-projection" or not all_pass),"existing_job_changed")
        if all_pass:
            job=after["jobs"]["swiss-shared-projection"]
            need(sum("Acquire national inventory once" in s.get("name","") for s in job["steps"])==1,"shared_national_duplicate")
            need(all(sum(s.get("with",{}).get("name")=="tcc-v9-collection-"+sid.replace(":","_") for s in job["steps"])==1 for sid in ROUTES),"shared_output_contract")
        if selected:
            path=out/"v9-scheduled-expanded-reviewed.yml";path.write_text(new)
            write(out/"recurring-schedule-candidate.json",{"status":"PASS","base":P["base"],"checkout":head,"sources":selected,"candidateSha256":sha(path.read_bytes()),"newCronExpressions":0,"installed":False,"supplierCalls":0})
    (out/"v9-scheduled-electroverse.yml.reviewed").write_bytes(candidate)
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":91,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":44,"newExecutions":5,"candidateSources":selected,"candidate":prev["candidate"],"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    if "multicountryCloseout" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_g2_multicountry_closeout import audit
        audit(out,P,git)
        return
    if "multicountryFinalAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_g2_multicountry_final_audit import audit
        audit(out,P,git)
        return
    if "generalImport" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_g2_general_import import audit
        audit(out,P,git)
        return
    if "derivedRenewalRepair" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_g2_recurring_derived import audit_delta
        audit_delta(out,P,git)
        return
    if "derivedRenewal" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_g2_recurring_derived import audit
        audit(out,P,git)
        return
    if "chatFinalization" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_g2_finish_chat import audit
        audit(out,P,git)
        return
    if "sameRunImportAndGroups" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_same_run_import_and_groups import audit
        audit(out,P,git)
        return
    if "allRemainingOperationalBatch" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_import_transport import audit
        audit(out,P,git)
        return
    if "waatScheduleCandidate" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_waat_scheduled_evidence import audit
        audit(out,P,git)
        return
    if "waatNarrowEvidenceAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_waat_narrow_evidence import audit
        audit(out,P,git)
        return
    if "remaining17Operational" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_swiss_remaining_renewals import audit
        audit(out,P,git)
        return
    if "remaining18Operational" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_izivia_recurring_candidate import audit
        audit(out,P,git)
        return
    if "recurringFinalBatch" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_recurring_final_batch import audit
        audit(out,P,git)
        return
    if "scheduledBindingAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_aggregate_scheduled_bindings import audit
        audit(out,P,git)
        return
    if "swissScopeAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_swiss_official_scope import audit
        audit(out,P,git)
        return
    if "iziviaCapAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_izivia_capped_tariff_review import audit
        audit(out,P,git)
        return
    if "waatHandoffAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_waat_handoff import audit
        audit(out,P,git)
        return
    if "exactWaatAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_waat_exact_identity import audit
        audit(out,P,git)
        return
    if "boundInputsAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_bound_inputs import audit
        audit(out,P,git)
        return
    if "postWaatAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_post_waat import audit
        audit(out,P,git)
        return
    if "postEbsAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_post_ebs import audit
        audit(out,P,git)
        return
    if "all21Resolution" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_remaining_21 import audit
        audit(out,P,git)
        return
    if "postEcarupInstall" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_post_ecarup_install import audit
        audit(out,P,git)
        return
    if "postEcarupAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_post_ecarup import audit
        audit(out,P,git)
        return
    if "postBumpAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_post_bump import audit
        audit(out,P,git)
        return
    if "resolutionAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_resolution import audit
        audit(out,P,git)
        return
    if "allRemainingAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_final_residual import audit
        audit(out,P,git)
        return
    if "afterElectroverseAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_after_electroverse import audit
        audit(out,P,git)
        return
    if "nextResidualAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_next_residual import audit
        audit(out,P,git,admission_candidate)
        return
    if "postInstallAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        from scripts.v9_global_residual_round import audit
        audit(out,P,git,admission_candidate)
        return
    if "recurringCandidateAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        recurring_candidate_review(out)
        return
    if "finalResidualRepair" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        final_residual_repair(out)
        return
    if "finalResidualAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        final_residual_review(out)
        return
    if "independentRetry" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        residual_retry(out)
        return
    if "independentAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        residual_review(out)
        return
    if "admissionAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        admission_review(out)
        return
    if "scheduledAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        scheduled_review(out)
        return
    if "statusHistoryAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        status_history_review(out)
        return
    if "historyAudit" in P:
        need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
        recurring_review(out)
        return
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

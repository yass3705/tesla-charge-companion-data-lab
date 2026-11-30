#!/usr/bin/env python3
"""Qualify concrete remaining renewals and rebase Electroverse without activation."""
import collections,copy,importlib.util,io,json,os,re,shutil,subprocess,sys,tempfile,urllib.error
from pathlib import Path
from unittest.mock import patch
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts"),str(ROOT/"tests")]
from scripts.v9_global_closure import write,sha,REPO_ID
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_global_last_good import packed
from scripts.v9_fixed_core_scheduled import latest,restore,bootstrap,WORKFLOW,TITLE,job_name,artifact_name
from scripts.v9_verified_renewal_inputs import verified_state,fixed_continuation,seal
from scripts.v9_global_operational_suite import test
from scripts.v9_residual_renewals import S,BELIB,WATCH,MOBIVE,bootstrap_belib,belib_advance,mobive_from_watch
from v9_rebuild import belib,france_fixed_watch
from v9_rebuild.orchestrator import artifact_digest
from tests import test_v9_france_fixed_watch as watch_fixture
from tests.test_belib_station_base import row
UK="UK:validated_open_feeds"
def reject(fn):
    try:fn()
    except (ValueError,OSError,RuntimeError,KeyError):return
    raise ValueError("invalid_state_accepted")
def mobive(root):
    root.mkdir();initial=root/"initial"
    init=bootstrap(initial,S[WATCH],france_fixed_watch)
    result=mobive_from_watch(initial,root/"derived")
    parent=verified_state(initial,S[WATCH]);child=verified_state(root/"derived",S[MOBIVE])
    name=S[MOBIVE]["output_file"]
    need((parent/"data/operator_direct"/name).read_bytes()==(child/name).read_bytes(),"mobive_exact_payload")
    reject(lambda:mobive_from_watch(root/"missing",root/"no-parent"))
    raw=(parent/"data/operator_direct"/name).read_bytes()
    try:
        (parent/"data/operator_direct"/name).write_bytes(raw+b" ")
        reject(lambda:mobive_from_watch(initial,root/"tampered"))
    finally:(parent/"data/operator_direct"/name).write_bytes(raw)
    need(not (root/"tampered/manifest.json").exists(),"tampered_watch_admitted")
    return {"status":"same_run_derived_candidate_pass","bootstrap":init,"derived":result,"missingTamperedRejected":True,"freshAcquisition":False}
def belib_test(root,env):
    root.mkdir();initial=root/"initial";init=bootstrap_belib(initial)
    state=verified_state(initial,S[BELIB]);base=artifact_digest(state)
    fixture=root/"static.json";fixture.write_text(json.dumps([row()]))
    calls=[]
    def runner(command,**kwargs):
        calls.append(Path(command[1]).name)
        if Path(command[1]).name=="belib_official.py":
            p=Path(kwargs["cwd"]);need((p/belib.TARIFF).read_bytes()==(state/belib.TARIFF).read_bytes(),"belib_exact_baseline")
            dest=p/"out/belib";dest.mkdir(parents=True)
            shutil.copy2(state/belib.TARIFF,dest/"belib_official_paris.json")
            (dest/"SUMMARY.md").write_text("Offline signed tariff replay\n")
            return subprocess.CompletedProcess(command,0)
        return subprocess.run(command,env=env,**kwargs)
    first=belib_advance(root/"first",initial,runner=runner,static_input=fixture)
    need(calls==["belib_official.py","belib_station_base.py"],"belib_exact_chain")
    need(artifact_digest(state)==base,"belib_parent_mutation")
    raw=packed(root/"first")
    def run(i,n):
        return {"id":i,"run_number":n,"workflow_id":WORKFLOW,"head_branch":"main","event":"schedule","display_title":TITLE,"repository":{"id":REPO_ID},"run_attempt":1,"head_sha":str(i%10)*40,"status":"completed","created_at":"2026-12-02T05:23:00Z"}
    cur,failed,old=run(105,5),run(104,4),run(103,3)
    job={"id":200,"name":job_name(BELIB),"run_id":103,"head_sha":old["head_sha"],"status":"completed","conclusion":"success"}
    bad={**job,"run_id":104,"head_sha":failed["head_sha"],"conclusion":"failure"}
    art={"id":300,"name":artifact_name(BELIB),"expired":False,"digest":"sha256:"+sha(raw),"size_in_bytes":len(raw),"workflow_run":{"id":103,"head_sha":old["head_sha"],"head_branch":"main","repository_id":REPO_ID}}
    records={f"actions/workflows/{WORKFLOW}/runs?branch=main&event=schedule&per_page=100&page=1":{"workflow_runs":[cur,failed,old]},
    "actions/runs/104/jobs?per_page=100":{"jobs":[bad],"total_count":1},"actions/runs/103/jobs?per_page=100":{"jobs":[job],"total_count":1},"actions/runs/103/artifacts?per_page=100":{"artifacts":[art],"total_count":1},"actions/artifacts/300/zip":raw}
    def get(path,**kw):return copy.deepcopy(records[path])
    selected=latest(cur,BELIB,get);need(selected[0]["id"]==103,"belib_skip_failed")
    restored=restore(selected,root/"restored",S[BELIB],get)
    need(restored["artifactSetSha256"]==first["artifactSetSha256"],"belib_restore_exact")
    art["expired"]=True;reject(lambda:latest(cur,BELIB,get));art["expired"]=False
    records["actions/artifacts/300/zip"]=raw+b" ";reject(lambda:restore(selected,root/"corrupt",S[BELIB],get))
    reject(lambda:belib_advance(root/"failed",root/"restored",runner=lambda *a,**k:subprocess.CompletedProcess(a[0],2),static_input=fixture))
    need(not (root/"failed/manifest.json").exists(),"belib_partial_admitted")
    return {"status":"belib_last_good_candidate_pass","bootstrap":init,"first":first,"historyRestore":restored,"failedExpiredCorruptRejected":True,"freshAcquisition":False}
def uk_test(guard):
    q=test("uk_open_feeds",guard);need(q["status"]=="PASS","uk_suite")
    path=ROOT/"scripts/collect_uk_validated_open_feeds.py"
    spec=importlib.util.spec_from_file_location("uk_pacing_fixture",path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    clock=[100.0];calls=[];waits=[]
    class Reply(io.BytesIO):
        headers={}
    def sleep(s):waits.append(s);clock[0]+=s
    def response(req,**kw):
        calls.append((req.full_url,clock[0]))
        if len(calls)==1:raise urllib.error.HTTPError(req.full_url,429,"rate limited",{"Retry-After":"9"},None)
        return Reply(b'{"data":[]}')
    a="https://info.smartcharging.uk/public_feed/locations/4009";b="https://info.smartcharging.uk/public_feed/locations/2463"
    with patch.object(m.time,"monotonic",side_effect=lambda:clock[0]),patch.object(m.time,"sleep",side_effect=sleep),patch.object(m.urllib.request,"urlopen",side_effect=response):
        m.request_json(a);m.request_json(b)
    need(len(calls)==3 and calls[1][1]-calls[0][1]>=9 and calls[2][1]-calls[1][1]>=2,"uk_host_pacing")
    blocked=[]
    def long(req,**kw):
        blocked.append(req.full_url);raise urllib.error.HTTPError(req.full_url,429,"rate limited",{"Retry-After":"600"},None)
    with patch.object(m.time,"monotonic",side_effect=lambda:clock[0]),patch.object(m.time,"sleep",side_effect=sleep),patch.object(m.urllib.request,"urlopen",side_effect=long):
        reject(lambda:m.request_json(a));reject(lambda:m.request_json(b))
    need(len(blocked)==1,"uk_host_deferral")
    return {"status":"host_pacing_fixture_pass_price_watch_pending","suite":q,"retryAfterHonored":True,"sharedHostGapSeconds":2,"fuuseGapSeconds":5,"defaultGapSeconds":1,"longRetryAfterDefersHost":True,"maxRetryWaitSeconds":120,"actualProviderCalls":0,"freshAcquisition":False,"remaining":"Review PoGo fixed price and manual override watch, and obtain live proof within bounded provider pacing before schedule installation."}
def candidate(out,base,head,proof):
    old=yaml.load(base,Loader=yaml.BaseLoader);new=base;selected=[]
    start=new.index("  fixed-watch-renewal:\n")
    watch=new[start:]
    need(watch.strip().startswith("fixed-watch-renewal:") and not re.search(r"(?m)^  [a-z][a-z-]+:$",watch.split("\n",1)[1]),"watch_job_boundary")
    if proof[MOBIVE]["status"]=="same_run_derived_candidate_pass":
        marker="      - name: Retain renewal provenance"
        # Watch retains its own collection before deriving; failure of supplemental artifact never invalidates watch.
        section=re.sub(r"(?m)^          ref: [a-f0-9]{40}$","          ref: "+head,watch,count=1)
        section=section.rstrip()+"\n"
        extra=[
          "      - name: Derive Mobive without another supplier request","        id: mobive","        continue-on-error: true",
          '        run: |','          python scripts/v9_residual_renewals.py --source FR:mobive --parent "$RUNNER_TEMP/fixed/collection" --out "$RUNNER_TEMP/mobive"','          python scripts/public_safety_check.py "$RUNNER_TEMP/mobive"',
          "      - name: Retain derived Mobive generation","        if: steps.mobive.outcome == 'success'","        continue-on-error: true",
          "        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-collection-FR_mobive","          path: |",
          "            "+"$"+"{{ runner.temp }}/mobive/manifest.json","            "+"$"+"{{ runner.temp }}/mobive/objects","          if-no-files-found: error","          retention-days: 30"]
        new=new[:start]+section+"\n".join(extra)+"\n";selected.append(MOBIVE)
    if proof[BELIB]["status"]=="belib_last_good_candidate_pass":
        section=watch.replace("  fixed-watch-renewal:","  belib-last-good-renewal:",1)
        section=re.sub(r"(?m)^          ref: [a-f0-9]{40}$","          ref: "+head,section,count=1)
        section=section.replace("FR:fixed_tariff_watch",BELIB).replace("FR_fixed_tariff_watch","FR_belib").replace("scripts/v9_fixed_core_scheduled.py","scripts/v9_residual_renewals.py")
        section=section.replace("      - name: Renew from last verified generation","      - name: Ensure PDF text parser exists\n        run: command -v pdftotext >/dev/null || (sudo apt-get update && sudo apt-get install -y poppler-utils)\n      - name: Renew from last verified generation")
        new=new.rstrip()+"\n\n"+section.rstrip()+"\n";selected.append(BELIB)
    after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in after.items() if k!="jobs"},"global_schedule_changed")
    need(all(after["jobs"][k]==v for k,v in old["jobs"].items() if k!="fixed-watch-renewal" or MOBIVE not in selected),"existing_job_changed")
    if selected:
        p=out/"v9-scheduled-residual-reviewed.yml";p.write_text(new)
        return {"status":"PASS","sources":selected,"candidateSha256":sha(p.read_bytes()),"checkout":head,"newCronExpressions":0,"installed":False}
    return {"status":"no_candidate","sources":[]}
def audit(out,plan,git,admission_candidate):
    a=plan["postInstallAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==91 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==44,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        installed=json.loads(z.read("recurring-schedule-candidate.json"))
        need(installed["status"]=="PASS" and set(installed["sources"])==set(a["installedNow"]),"installed_delta")
        need(sha(z.read("v9-scheduled-expanded-reviewed.yml"))==installed["candidateSha256"],"installed_candidate_sha")
    base=git("show",plan["base"]+":.github/workflows/v9-scheduled.yml")
    need(sha(base.encode())==installed["candidateSha256"],"installed_workflow_exact")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    for sid in a["installedNow"]:
        write(out/"installed"/(sid.replace(":","_")+".json"),rows.pop(sid))
    need(len(rows)==40 and sum(r["status"]=="preserved_disposition" for r in rows.values())==8,"remaining_scope")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);guard=root/"guard";guard.mkdir()
        (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
        (guard/"deny.cjs").write_text("const net=require('node:net'); const dns=require('node:dns');const deny=()=>{throw new Error('offline_network_forbidden')};net.Socket.prototype.connect=deny;net.connect=deny;net.createConnection=deny;dns.lookup=deny;dns.resolve=deny;")
        env={k:v for k,v in os.environ.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
        env["PYTHONPATH"]=str(guard)+os.pathsep+str(ROOT)+os.pathsep+str(ROOT/"scripts")
        probe=subprocess.run([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],env=env,capture_output=True,text=True,timeout=10)
        need(probe.returncode!=0 and "offline_network_forbidden" in probe.stderr,"network_guard")
        proofs={}
        for sid,fn in [(MOBIVE,lambda:mobive(root/"mobive")),(BELIB,lambda:belib_test(root/"belib",env)),(UK,lambda:uk_test(guard))]:
            try:proofs[sid]=fn()
            except Exception as e:proofs[sid]={"status":"blocked",**err(e)}
            rows[sid].update(postInstallQualification=proofs[sid],newExecution=True)
        try:q=candidate(out,base,git("rev-parse","HEAD").strip(),proofs)
        except Exception as e:q={"status":"candidate_blocked","sources":[],**err(e)}
        write(out/"residual-schedule-candidate.json",q)
    try:ev=admission_candidate(out)
    except Exception as e:ev={"status":"candidate_blocked",**err(e)}
    for sid in ("FR:electroverse_full","FR:electroverse_daily","FR:electroverse_status","FR:electroverse_overlay"):
        rows[sid]["rebasedScheduleCandidate"]=ev
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":95,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":40,"activeRemaining":32,"installed":95,"newExecutions":3,"residualOutcomes":{s:p["status"] for s,p in proofs.items()},"residualCandidate":q,"candidate":ev,"supplierCalls":0,"publication":False})

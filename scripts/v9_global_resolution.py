#!/usr/bin/env python3
"""Advance residual contracts with recurring code and fresh live proof."""
import copy,json,shutil,tempfile
from pathlib import Path
from unittest.mock import patch
import yaml
from scripts.v9_global_closure import write,sha,REPO_ID
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_global_next_residual import signed
from scripts.v9_global_last_good import packed
from scripts.v9_bump_scheduled import advance,decide,latest,restore,WORKFLOW,ART,JOB
from scripts.v9_g2_bump_checkpoint_transport import BumpCheckpoint,BINDING,UNITS,ok,valid_map_unit
from scripts.v9_uk_verified_price_scope import project
from scripts.v9_global_final_residual import GATES
from scripts.v9_global_operational_suite import test
from v9_rebuild import bump_tariffs
def reject(fn):
    try:fn()
    except (ValueError,OSError,RuntimeError,KeyError):return
    raise ValueError("invalid_state_accepted")
def bump(root,guard):
    root.mkdir();source=root/"signed";r=signed("FR:bump_tariffs",source)
    suites=[test(s,guard) for s in ("bump_tariffs","bump_checkpoint","bump_checkpoint_transport")]
    need(all(s["status"]=="PASS" for s in suites),"bump_regression")
    def run(i,stamp):
        return {"id":i,"run_number":i,"workflow_id":WORKFLOW,"head_branch":"main","event":"schedule","repository":{"id":REPO_ID},"run_attempt":1,"head_sha":str(i%10)*40,"status":"completed","created_at":stamp}
    a=run(101,"2026-12-02T07:41:00Z");b=run(102,"2026-12-03T07:41:00Z");c=run(103,"2026-12-04T07:41:00Z")
    from scripts.v9_bump_scheduled import dt
    need(decide(a,None)=="fresh" and decide(b,None)=="skip_nonweekly","weekly_gate")
    calls=[]
    def first(stage,*,checkpoint,checkpoint_sha256,runner):
        need(checkpoint_sha256 is None,"fresh_checkpoint")
        def fetch(unit):
            calls.append(unit["key"])
            return {"status":429,"retryAfterSeconds":3600} if unit["key"]=="1:3" else ok(unit)
        BumpCheckpoint(checkpoint,BINDING,clock=lambda:dt(a["created_at"]).timestamp()).phase("map",UNITS,lambda u:u["key"],fetch,valid_map_unit)
    with patch.object(bump_tariffs,"run",first):
        p=advance(root/"attempt1",a)
    need(p["status"]=="checkpoint" and calls==["1:2","1:3"],"checkpoint_only")
    need(not (root/"attempt1/collection/manifest.json").exists(),"partial_admitted")
    need(decide(a,p)=="skip_cooldown","cooldown_gate")
    raw=packed(root/"attempt1/state")
    j={"id":200,"name":JOB,"run_id":a["id"],"head_sha":a["head_sha"],"status":"completed","conclusion":"failure"}
    art={"id":300,"name":ART,"expired":False,"digest":"sha256:"+sha(raw),"size_in_bytes":len(raw),"created_at":"2026-12-02T08:00:00Z","workflow_run":{"id":a["id"],"head_sha":a["head_sha"],"head_branch":"main","repository_id":REPO_ID}}
    records={"actions/artifacts?name="+ART+"&per_page=100":{"artifacts":[art],"total_count":1},"actions/runs/101":a,"actions/runs/101/jobs?per_page=100":{"jobs":[j],"total_count":1},"actions/artifacts/300/zip":raw}
    def get(path,**kw):return copy.deepcopy(records[path])
    selected=latest(b,get);q=restore(selected,root/"restored",get)
    need(q==p and decide(b,q)=="resume","checkpoint_selected")
    replay=[]
    def second(stage,*,checkpoint,checkpoint_sha256,runner):
        def fetch(unit):replay.append(unit["key"]);return ok(unit)
        BumpCheckpoint(checkpoint,BINDING,checkpoint_sha256,clock=lambda:dt(b["created_at"]).timestamp()).phase("map",UNITS,lambda u:u["key"],fetch,valid_map_unit)
        shutil.copytree(source,stage)
    with patch.object(bump_tariffs,"run",second):
        final=advance(root/"attempt2",b,q,root/"restored/restored.json")
    need(final["status"]=="complete" and replay==["1:3","1:4"] and decide(c,final)=="skip_recent_complete","no_replay_or_duplicate")
    records["actions/artifacts/300/zip"]=raw+b" ";reject(lambda:restore(selected,root/"tampered",get))
    art["expired"]=True;reject(lambda:latest(b,get))
    return {"status":"bump_recurring_candidate_pass","checkpointContinued":True,"replayedSuccessfulUnits":0,"retriedUnits":len(replay),"cooldownEnforced":True,"expiredAndTamperedRejected":True,"weeklyFreshAndDailyRetry":True,"maxCheckpointAgeDays":2,"signedSourceArtifact":r["artifactId"],"artifactSetSha256":final["artifactSetSha256"],"suites":suites,"freshAcquisition":False}
def candidate(out,base,head):
    old=yaml.load(base,Loader=yaml.BaseLoader)
    def expr(t):return "$"+"{{ "+t+" }}"
    lines=["  bump-tariff-renewal:","    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.event.schedule == '41 7 * * *'","    runs-on: ubuntu-24.04","    timeout-minutes: 130","    permissions:","      contents: read","      actions: read","    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false","      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'","      - run: python -m pip install --disable-pip-version-check -q PyYAML defusedxml==0.7.1","      - name: Advance bounded tariff generation","        id: collect","        env:","          GH_TOKEN: "+expr("github.token"),"          SLOT: "+expr("github.event.schedule"),'        run: python scripts/v9_bump_scheduled.py --out "$RUNNER_TEMP/bump"',"      - name: Verify state and complete collection","        id: safe","        if: steps.collect.outputs.status != 'skipped'","        run: |",'          python scripts/public_safety_check.py "$RUNNER_TEMP/bump/result/state"','          if test "'+expr("steps.collect.outputs.status")+'" = complete; then python scripts/public_safety_check.py "$RUNNER_TEMP/bump/result/collection"; fi',"      - name: Retain verified renewal state","        if: steps.safe.outcome == 'success'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: "+ART,"          path: "+expr("runner.temp")+"/bump/result/state","          if-no-files-found: error","          retention-days: 30","      - name: Retain complete tariff generation","        if: steps.safe.outcome == 'success' && steps.collect.outputs.status == 'complete'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-collection-FR_bump_tariffs","          path: |","            "+expr("runner.temp")+"/bump/result/collection/manifest.json","            "+expr("runner.temp")+"/bump/result/collection/objects","          if-no-files-found: error","          retention-days: 30","      - name: Require complete or intentionally skipped renewal","        if: always()","        run: test '"+expr("steps.collect.outputs.status")+"' = 'complete' || test '"+expr("steps.collect.outputs.status")+"' = 'skipped'"]
    new=base.rstrip()+"\n\n"+"\n".join(lines)+"\n";after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in after.items() if k!="jobs"} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"existing_schedule_modified")
    need("41 7 * * *" in [x["cron"] for x in old["on"]["schedule"]],"existing_slot")
    p=out/"v9-scheduled-bump-reviewed.yml";p.write_text(new)
    return {"status":"PASS","sources":["FR:bump_tariffs"],"candidateSha256":sha(p.read_bytes()),"checkout":head,"newCronExpressions":0,"installed":False}
def audit(out,plan,git):
    a=plan["resolutionAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==101 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==34,"prior_count")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
    active={r["source"] for r in rows if r["status"]!="preserved_disposition"}
    need(active==set(GATES)==set(a["sources"]),"scope")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    live={}
    for sid,rec in a["liveProofs"].items():
        with archive(a["runId"],a["headSha"],rec["artifactId"],rec["sha256"],rec["bytes"]) as z:
            p=json.loads(z.read("proof.json"));need(p["source"]==sid and p["publication"] is False,"live_proof")
            live[sid]=p;rows[sid]["verifiedLiveProof"]=p
    need(live["FR:bump_tariffs"]["status"]=="bounded_live_tariff_collection_pass" and live["UK:validated_open_feeds"]["feedCount"]==12,"live_success_required")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);guard=root/"guard";guard.mkdir()
        (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
        (guard/"deny.cjs").write_text("const net=require('node:net'); const dns=require('node:dns');const deny=()=>{throw new Error('offline_network_forbidden')};net.Socket.prototype.connect=deny;net.connect=deny;net.createConnection=deny;dns.lookup=deny;dns.resolve=deny;")
        try:b=bump(root/"bump",guard)
        except Exception as e:b={"status":"blocked",**err(e)}
        rows["FR:bump_tariffs"].update(resolution=b,newExecution=True)
        try:
            state=root/"uk-signed";r=signed("UK:validated_open_feeds",state)
            q=project(state,root/"uk-projection")
            q.update(status="native_price_quarantine_candidate_pass",signedArtifact=r["artifactId"],liveManualPriceCount=live["UK:validated_open_feeds"]["manualPriceCount"],cliAdmissionPending=True)
        except Exception as e:q={"status":"blocked",**err(e)}
        rows["UK:validated_open_feeds"].update(resolution=q,newExecution=True)
        try:ca=candidate(out,git("show",plan["base"]+":.github/workflows/v9-scheduled.yml"),git("rev-parse","HEAD").strip()) if b["status"]=="bump_recurring_candidate_pass" else {"status":"blocked","sources":[]}
        except Exception as e:ca={"status":"candidate_blocked",**err(e)}
        write(out/"bump-schedule-candidate.json",ca)
    for sid in ("CH:ecarup_owner","CH:ecarup_coordinate","CH:ecarup_finalization","CH:ewo_ecarup"):
        rows[sid]["resolution"]={"status":"fresh_shared_generation_job","job":"live-ecarup","gate":"live_proof_and_schedule_qualification"}
    rows["FR:atlante_fr_it"]["resolution"]={"status":"fresh_unified_job","job":"live-atlante","gate":"fresh_single_file_and_cli_runtime_parity"}
    rows["BE:final_gap_archive"]["resolution"]={"status":"archive_disposition_proposed","gate":"retain_history_no_recurring_collection"}
    rows["GB:midhope_verified"]["resolution"]={"status":"archive_disposition_proposed","gate":"retain_exact_station_proof_until_current_evidence"}
    for sid in active:
        if "resolution" not in rows[sid]:rows[sid]["resolution"]={"status":"dependency_still_open","gate":GATES[sid],"previousTechnicalQualificationRetained":True}
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":101,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":34,"activeRemaining":26,"installed":101,"newExecutions":2,"outcomes":{s:rows[s]["resolution"]["status"] for s in sorted(active)},"bumpCandidate":ca,"liveJobs":["live-ecarup","live-atlante"],"publication":False})

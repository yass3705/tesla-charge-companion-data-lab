#!/usr/bin/env python3
"""Qualify the four recurring eCarUp outputs and preserve every remaining contract."""
import copy,io,json,tempfile,zipfile
from pathlib import Path
import yaml
from scripts.v9_global_closure import write,sha,REPO_ID
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_global_next_residual import signed
from scripts.v9_global_recurring_chains import national
from scripts.v9_ecarup_scheduled import national_parent,build_collections,due,ROUTES,WORKFLOW
from scripts.v9_ecarup_live_chain import RAW
from scripts.v9_verified_renewal_inputs import verified_state
from scripts.v9_residual_renewals import S
from scripts.swiss_national_input import URL
from scripts.v9_global_post_bump import transport_test
from scripts.v9_global_final_residual import GATES
def reject(fn):
    try:fn()
    except (ValueError,OSError,RuntimeError,KeyError):return
    raise ValueError("invalid_state_accepted")
def test_chain(root):
    root.mkdir();n=root/"national";n.mkdir();pin,m=national(n);d=m["sha256"]
    source=root/"signed";r=signed("CH:ecarup_owner",source)
    raw=source/RAW
    before=sha(raw.read_bytes())
    current={"id":105,"workflow_id":WORKFLOW,"head_branch":"main","event":"schedule","repository":{"id":REPO_ID},"run_attempt":1,"head_sha":"a"*40,"created_at":"2026-12-02T02:17:00Z"}
    need(due(current) and not due(dict(current,created_at="2026-12-03T02:17:00Z")),"weekly_gate")
    j={"id":200,"name":"swiss-shared-projection","run_id":105,"head_sha":current["head_sha"],"status":"completed","conclusion":"success"}
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("national/national.json",pin.read_bytes())
        z.writestr("national/manifest.json",json.dumps(dict(m,runId="105")))
        z.writestr("projections/generation.json",json.dumps({"status":"complete","nationalSha256":d}))
    b=buf.getvalue()
    a={"id":300,"name":"tcc-v9-swiss-national-generation","expired":False,"digest":"sha256:"+sha(b),"size_in_bytes":len(b),"workflow_run":{"id":105,"head_sha":current["head_sha"],"head_branch":"main","repository_id":REPO_ID}}
    records={"actions/runs/105/jobs?per_page=100":{"jobs":[j],"total_count":1},"actions/runs/105/artifacts?per_page=100":{"artifacts":[a],"total_count":1},"actions/artifacts/300/zip":b}
    def get(path,**kw):return copy.deepcopy(records[path])
    proof=national_parent(current,root/"bound",get)
    need(proof["nationalSha256"]==d,"same_national")
    out=root/"sealed"
    result=build_collections(out,root/"bound/national.json",d,raw)
    need(result["status"]=="complete" and set(result["rows"])==set(ROUTES),"complete_chain")
    need(sha(raw.read_bytes())==before,"raw_mutated")
    for sid in ROUTES:
        folder=out/"collections"/sid.replace(":","_")
        state=verified_state(folder,S[sid]);need(state.is_dir(),"collection_state")
    j["conclusion"]="failure";reject(lambda:national_parent(current,root/"failed",get));j["conclusion"]="success"
    a["expired"]=True;reject(lambda:national_parent(current,root/"expired",get));a["expired"]=False
    records["actions/artifacts/300/zip"]=b+b" ";reject(lambda:national_parent(current,root/"corrupt",get))
    reject(lambda:build_collections(root/"bad_pin",pin,"0"*64,raw))
    need(not (root/"bad_pin/collections").exists(),"bad_pin_admitted")
    return {"status":"ecarup_recurring_candidate_pass","sameRunNational":True,"freshGridOnce":True,"historicalFixtureOnly":True,"nationalSha256":d,"signedRawArtifact":r["artifactId"],"completeSealedObjects":4,"failedExpiredCorruptRejected":True,"weeklyGate":True,"rows":result["rows"],"transport":transport_test()}
def candidate(out,base,head):
    old=yaml.load(base,Loader=yaml.BaseLoader)
    def expr(t):return "$"+"{{ "+t+" }}"
    lines=["  ecarup-shared-renewal:","    needs: [swiss-shared-projection]","    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.event.schedule == '17 2 * * *' && needs.swiss-shared-projection.result == 'success'","    runs-on: ubuntu-24.04","    timeout-minutes: 100","    permissions:","      contents: read","      actions: read","    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false","      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'","      - run: python -m pip install --disable-pip-version-check -q PyYAML defusedxml==0.7.1","      - name: Renew one eCarUp generation from the shared national pin","        id: collect","        env:","          GH_TOKEN: "+expr("github.token"),"          SLOT: "+expr("github.event.schedule"),'        run: python scripts/v9_ecarup_scheduled.py --out "$RUNNER_TEMP/ecarup"',"      - name: Verify all sealed outputs before retaining any","        id: safe","        if: steps.collect.outputs.status == 'complete'","        run: |",'          python scripts/public_safety_check.py "$RUNNER_TEMP/ecarup/result/collections"','          python scripts/public_safety_check.py "$RUNNER_TEMP/ecarup/proof.json"',"      - name: Retain shared provenance","        if: steps.safe.outcome == 'success'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-ecarup-generation-proof","          path: "+expr("runner.temp")+"/ecarup/proof.json","          if-no-files-found: error","          retention-days: 30"]
    for sid in ROUTES:
        slug=sid.replace(":","_")
        lines+=["      - name: Retain "+sid,"        if: steps.safe.outcome == 'success'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-collection-"+slug,"          path: |","            "+expr("runner.temp")+"/ecarup/result/collections/"+slug+"/manifest.json","            "+expr("runner.temp")+"/ecarup/result/collections/"+slug+"/objects","          if-no-files-found: error","          retention-days: 30"]
    new=base.rstrip()+"\n\n"+"\n".join(lines)+"\n";after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in after.items() if k!="jobs"} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"existing_schedule_modified")
    need("17 2 * * *" in [x["cron"] for x in old["on"]["schedule"]],"existing_slot")
    p=out/"v9-scheduled-ecarup-reviewed.yml";p.write_text(new)
    return {"status":"PASS","sources":list(ROUTES),"candidateSha256":sha(p.read_bytes()),"checkout":head,"newCronExpressions":0,"installed":False}
def audit(out,plan,git):
    a=plan["postEcarupAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==102 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==33,"prior_count")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
    lp=a["ecarup"]
    with archive(a["runId"],a["headSha"],lp["artifactId"],lp["sha256"],lp["bytes"]) as z:
        live=json.loads(z.read("proof.json"))
    need(live["status"]=="fresh_shared_generation_pass" and live["freshAcquisition"] is True and set(live["rows"])==set(ROUTES) and live["raw"]["gridUnits"]==726,"ecarup_live_proof")
    need(all(r["status"]=="ok" and r["nationalSha256"]==live["nationalSha256"] and r["rawSha256"]==live["raw"]["rawSha256"] for r in live["rows"].values()),"live_generation_consistency")
    rows={r["source"]:dict(r,newExecution=False) for r in rows};active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(active==set(GATES)-{"FR:bump_tariffs"} and len(active)==25,"remaining_scope")
    with tempfile.TemporaryDirectory() as t:
        try:q=test_chain(Path(t)/"test")
        except Exception as e:q={"status":"blocked",**err(e)}
    for sid in ROUTES:
        rows[sid].update(resolution={"status":q["status"],"liveProof":live["rows"][sid],"recurringQualification":q,"liveArtifact":lp["artifactId"],"actualScheduledRunPending":True},newExecution=True)
    try:ca=candidate(out,git("show",plan["base"]+":.github/workflows/v9-scheduled.yml"),git("rev-parse","HEAD").strip()) if q["status"]=="ecarup_recurring_candidate_pass" else {"status":"blocked","sources":[]}
    except Exception as e:ca={"status":"candidate_blocked",**err(e)}
    write(out/"ecarup-schedule-candidate.json",ca)
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":102,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":33,"activeRemaining":25,"installed":102,"newExecutions":4,"ecarup":q,"candidate":ca,"outcomes":{s:rows[s]["resolution"]["status"] for s in sorted(active)},"publication":False})

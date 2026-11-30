#!/usr/bin/env python3
"""Qualify recurring Electra binding and shared WAAT map on exact 100-route baseline."""
import collections,copy,json,os,re,subprocess,sys,tempfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts"),str(ROOT/"tests")]
from scripts.v9_global_closure import write,sha,REPO_ID
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_global_next_residual import parent,electra_bound
from scripts.v9_global_last_good import packed
from scripts.v9_fixed_core_scheduled import restore,WORKFLOW,artifact_name
from scripts.v9_electra_residual_scheduled import same_run,recent_irve,ELECTRA,IRVE
from scripts.v9_residual_renewals import S
from scripts.v9_waat_shared_map import chain,export_map
from v9_rebuild import waat_monta_public as wp,waat_monta_sharded as ws
from v9_rebuild.cwd_script import run as inventory_run
from tests.test_v9_waat_inventory import FixtureRunner
from tests.test_v9_waat_monta_public import archived_fixture
def reject(fn):
    try:fn()
    except (ValueError,OSError,RuntimeError,KeyError):return
    raise ValueError("invalid_state_accepted")
def electra(root,env):
    root.mkdir();e=parent(ELECTRA,root/"e");n=parent(IRVE,root/"n")
    raw_e=packed(root/"e");raw_n=packed(root/"n")
    def run(i,stamp,status):
        return {"id":i,"run_number":i,"workflow_id":WORKFLOW,"head_branch":"main","event":"schedule","repository":{"id":REPO_ID},"run_attempt":1,"head_sha":str(i%10)*40,"status":status,"created_at":stamp}
    cur=run(105,"2026-12-07T04:47:00Z","in_progress");prior=run(104,"2026-12-07T02:17:00Z","completed")
    def job(r,name,i):
        return {"id":i,"name":name,"run_id":r["id"],"head_sha":r["head_sha"],"status":"completed","conclusion":"success"}
    ej=job(cur,"reviewed-renewal (FR:electra_platform)",200)
    nj=job(prior,"restored-national-direct (FR:irve_national, FR_irve_national, 50, , )",201)
    def art(r,sid,raw,i,stamp):
        return {"id":i,"name":artifact_name(sid),"expired":False,"digest":"sha256:"+sha(raw),"size_in_bytes":len(raw),"created_at":stamp,"workflow_run":{"id":r["id"],"head_sha":r["head_sha"],"head_branch":"main","repository_id":REPO_ID}}
    ea=art(cur,ELECTRA,raw_e,300,"2026-12-07T05:10:00Z");na=art(prior,IRVE,raw_n,301,"2026-12-07T02:40:00Z")
    npath="actions/artifacts?name="+artifact_name(IRVE)+"&per_page=100"
    records={"actions/runs/105/jobs?per_page=100":{"jobs":[ej],"total_count":1},"actions/runs/104/jobs?per_page=100":{"jobs":[nj],"total_count":1},"actions/runs/105/artifacts?per_page=100":{"artifacts":[ea],"total_count":1},npath:{"artifacts":[na],"total_count":1},"actions/runs/104":prior,"actions/artifacts/300/zip":raw_e,"actions/artifacts/301/zip":raw_n}
    def get(path,**kw):return copy.deepcopy(records[path])
    es=same_run(cur,get);ns=recent_irve(cur,get)
    ep=restore(es,root/"restored_e",S[ELECTRA],get);np=restore(ns,root/"restored_n",S[IRVE],get)
    need(ep["artifactSetSha256"]==e["artifactSetSha256"] and np["artifactSetSha256"]==n["artifactSetSha256"],"parent_set_mismatch")
    def runner(command,**kw):return subprocess.run(command,env=env,**kw)
    proof=electra_bound(root/"collection",root/"restored_e",root/"restored_n",runner)
    need(proof["automaticPublication"]==0,"residual_price_not_admitted")
    ej["conclusion"]="failure";reject(lambda:same_run(cur,get));ej["conclusion"]="success"
    na["expired"]=True;reject(lambda:recent_irve(cur,get));na["expired"]=False
    na["created_at"]="2026-12-01T02:40:00Z";reject(lambda:recent_irve(cur,get));na["created_at"]="2026-12-07T02:40:00Z"
    records["actions/artifacts/301/zip"]=raw_n+b" ";reject(lambda:restore(ns,root/"corrupt",S[IRVE],get))
    proof.update(status="electra_recurring_candidate_pass",sameRunProvider=True,scheduledNationalMaxAgeDays=3,failedExpiredStaleCorruptRejected=True,fixtureMetadata=True)
    return proof
def waat(root,env):
    root.mkdir();inventory=root/"inventory";inventory_run(inventory,"waat_inventory",runner=FixtureRunner())
    full=archived_fixture(root);data=json.loads(full.read_text())
    original=data["map:48.85,2.35"]["data"]["list"][0]
    far=copy.deepcopy(original);far["id"]=900000001;far["location"]="48.856,2.35"
    data["map:48.85,2.35"]["data"]["list"].append(far)
    for suffix in ("detail","children"):
        old=f"/api/v1/charge_point_groups/{original['id']}" if suffix=="detail" else f"/api/v1/charge_points?charge_point_group_id={original['id']}&size=200"
        new=f"/api/v1/charge_point_groups/{far['id']}" if suffix=="detail" else f"/api/v1/charge_points?charge_point_group_id={far['id']}&size=200"
        data[new]=copy.deepcopy(data[old])
    full.write_text(json.dumps(data));shard=root/"shard-map.json";shard.write_text(json.dumps({"FRWA2P000001":data["map:48.85,2.35"]}))
    detail=root/"detail-only.json";detail.write_text(json.dumps({k:v for k,v in data.items() if not k.startswith("map:")}))
    def runner(command,**kw):
        child=dict(env);child.update({k:v for k,v in kw.pop("env",{}).items() if k.startswith("WAAT_")})
        return subprocess.run(command,env=child,**kw)
    wp.run(root/"baseline",inventory,fixture_map=full,runner=runner)
    result=chain(root/"combined",inventory,shard_fixture=shard,detail_fixture=detail,runner=runner)
    a=wp.validate_output(root/"baseline");b=wp.validate_output(root/"combined/detail")
    need(a["stations"]==b["stations"] and a["directGroups"]==b["directGroups"] and a["counts"]==b["counts"],"shared_public_detail_parity")
    need(result["additionalStationMapCalls"]==0 and result["detailedGroups"]==2,"shared_detail_only")
    ws.run(root/"old-shards",inventory,fixture_map=shard,runner=runner)
    reject(lambda:export_map(root/"old-shards",root/"invalid-map.json"))
    need(ws.validate_output(root/"old-shards")["stations"]==[{k:v for k,v in x.items() if k!="publicMap"} for x in ws.validate_output(root/"combined/shards")["stations"]],"fixture_rankable_projection_parity")
    return dict(result,status="shared_map_fixture_pass_live_scope_pending",publicDetailParity=True,legacyMapRejected=True,fixtureRankableProjectionParity=True)
def candidate(out,base,head):
    old=yaml.load(base,Loader=yaml.BaseLoader)
    def expr(t):return "$"+"{{ "+t+" }}"
    lines=["  electra-residual-audit:","    needs: [reviewed-renewal]","    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.event.schedule == '47 4 * * 1' && needs.reviewed-renewal.result == 'success'","    runs-on: ubuntu-24.04","    timeout-minutes: 60","    permissions:","      contents: read","      actions: read","    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false","      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'","      - uses: actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020","        with:","          node-version: '22'","      - run: python -m pip install --disable-pip-version-check -q PyYAML defusedxml==0.7.1","      - name: Audit verified Electra and IRVE generations","        env:","          GH_TOKEN: "+expr("github.token"),"          SLOT: "+expr("github.event.schedule"),'        run: python scripts/v9_electra_residual_scheduled.py --out "$RUNNER_TEMP/electra-audit"',"      - name: Verify safe output",'        run: python scripts/public_safety_check.py "$RUNNER_TEMP/electra-audit/collection"',"      - uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-collection-FR_electra_residual_audit","          path: |","            "+expr("runner.temp")+"/electra-audit/collection/manifest.json","            "+expr("runner.temp")+"/electra-audit/collection/objects","          if-no-files-found: error","          retention-days: 30","      - name: Retain audit provenance","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-electra-residual-proof","          path: "+expr("runner.temp")+"/electra-audit/renewal-proof.json","          if-no-files-found: error","          retention-days: 30"]
    new=base.rstrip()+"\n\n"+"\n".join(lines)+"\n";after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in after.items() if k!="jobs"} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"existing_schedule_modified")
    need("47 4 * * 1" in [x["cron"] for x in old["on"]["schedule"]],"electra_existing_slot")
    p=out/"v9-scheduled-electra-audit-reviewed.yml";p.write_text(new)
    return {"status":"PASS","sources":["FR:electra_residual_audit"],"candidateSha256":sha(p.read_bytes()),"checkout":head,"newCronExpressions":0,"installed":False}
def audit(out,plan,git):
    a=plan["afterElectroverseAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==97 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==38,"prior_count")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        prev=json.loads(z.read("electroverse-tariff-only-candidate.json"))
        prior_yaml=z.read("v9-scheduled-electroverse-tariffs-only.yml.reviewed")
        need(sha(prior_yaml)==prev["candidateSha256"] and set(prev["sources"])==set(a["installedNow"]),"installed_delta")
    base=git("show",plan["base"]+":.github/workflows/v9-scheduled.yml");need(base.encode()==prior_yaml,"installed_exact")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    for sid in a["installedNow"]:write(out/"installed"/(sid.replace(":","_")+".json"),rows.pop(sid))
    need(len(rows)==35 and sum(r["status"]=="preserved_disposition" for r in rows.values())==8,"remaining_scope")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);guard=root/"guard";guard.mkdir()
        (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
        (guard/"deny.cjs").write_text("const net=require('node:net'); const dns=require('node:dns');const deny=()=>{throw new Error('offline_network_forbidden')};net.Socket.prototype.connect=deny;net.connect=deny;net.createConnection=deny;dns.lookup=deny;dns.resolve=deny;")
        env={k:v for k,v in os.environ.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
        env["PYTHONPATH"]=str(guard)+os.pathsep+str(ROOT)+os.pathsep+str(ROOT/"scripts");env["NODE_OPTIONS"]="--require="+str(guard/"deny.cjs")
        probe=subprocess.run([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],env=env,capture_output=True,text=True,timeout=10)
        need(probe.returncode!=0 and "offline_network_forbidden" in probe.stderr,"network_guard")
        proofs={}
        for sid,fn in [("FR:electra_residual_audit",lambda:electra(root/"electra",env)),("FR:waat_monta_public",lambda:waat(root/"waat",env))]:
            try:proofs[sid]=fn()
            except Exception as e:proofs[sid]={"status":"blocked",**err(e)}
            rows[sid].update(afterElectroverseQualification=proofs[sid],newExecution=True)
        try:q=candidate(out,base,git("rev-parse","HEAD").strip()) if proofs["FR:electra_residual_audit"]["status"]=="electra_recurring_candidate_pass" else {"status":"blocked","sources":[]}
        except Exception as e:q={"status":"candidate_blocked",**err(e)}
        write(out/"electra-audit-candidate.json",q)
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":100,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":35,"activeRemaining":27,"installed":100,"newExecutions":2,"outcomes":{s:p["status"] for s,p in proofs.items()},"electraCandidate":q,"supplierCalls":0,"publication":False})

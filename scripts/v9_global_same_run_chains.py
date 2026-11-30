#!/usr/bin/env python3
"""Qualify actual same-run dependency transport, WAAT shard execution, PowerUp chain."""
import collections,copy,gzip,io,json,os,runpy,subprocess,sys,tempfile,zipfile,hashlib
from pathlib import Path
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts"),str(ROOT/"tests")]
from scripts.v9_global_closure import write,sha,REPO_ID
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_same_run_chains import parent_zip,restore_waat,restore_national,powerup_chain,waat_chain,S,ROUTES,WORKFLOW
from scripts.v9_verified_renewal_inputs import verified_state
from v9_rebuild.orchestrator import read_sources,run_batch,artifact_digest,validated_dependency
from v9_rebuild import swiss_powerup,swiss_powerup_closeout,waat_monta_sharded
from v9_rebuild.cwd_script import run as inventory_run
from tests.test_v9_waat_inventory import FixtureRunner
from tests.test_v9_waat_monta_public import archived_fixture
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
P=json.loads((D/"global-same-run-chains-20261130.json").read_bytes())
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def reject(fn,code):
    try:fn()
    except (ValueError,OSError,KeyError,TypeError) as e:need(str(e)==code,"wrong_rejection")
    else:raise ValueError("invalid_parent_accepted")
def packed(folder):
    f=io.BytesIO()
    with zipfile.ZipFile(f,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file():z.write(p,p.relative_to(folder).as_posix())
    return f.getvalue()
def transport(mode,raw):
    run_id=1234;head="a"*40;name,artifact=ROUTES[mode]
    run={"id":run_id,"workflow_id":WORKFLOW,"head_branch":"main","event":"schedule","repository":{"id":REPO_ID},"head_sha":head,"run_attempt":1}
    job={"id":200,"name":name,"run_id":run_id,"head_sha":head,"status":"completed","conclusion":"success"}
    art={"id":300,"name":artifact,"expired":False,"digest":"sha256:"+sha(raw),"size_in_bytes":len(raw),"workflow_run":{"id":run_id,"head_sha":head,"head_branch":"main","repository_id":REPO_ID}}
    records={f"actions/runs/{run_id}":run,f"actions/runs/{run_id}/jobs?per_page=100":{"jobs":[job],"total_count":1},f"actions/runs/{run_id}/artifacts?per_page=100":{"artifacts":[art],"total_count":1},"actions/artifacts/300/zip":raw}
    def get(path,**kw):return copy.deepcopy(records[path])
    restored,proof=parent_zip(mode,run_id,head,get);need(restored==raw and proof["zipSha256"]==sha(raw),"transport_parity")
    job["conclusion"]="failure";reject(lambda:parent_zip(mode,run_id,head,get),"parent_job_not_successful");job["conclusion"]="success"
    art["expired"]=True;reject(lambda:parent_zip(mode,run_id,head,get),"same_run_parent_unavailable");art["expired"]=False
    art["workflow_run"]["id"]=run_id-1;reject(lambda:parent_zip(mode,run_id,head,get),"same_run_parent_origin");art["workflow_run"]["id"]=run_id
    records["actions/artifacts/300/zip"]=raw+b"tamper";reject(lambda:parent_zip(mode,run_id,head,get),"same_run_parent_zip")
    return restored,proof
def waat(root):
    root.mkdir()
    # Check actual historical receipts before choosing one map collector.
    reports={}
    for sid in ("FR:waat_monta_public","FR:waat_monta_sharded"):
        p=root/sid.replace(":","_");p.mkdir();rec=restore_receipt(S[sid]["evidence"],p)
        need(rec["sourceId"]==sid and rec["technicalValidation"]=="PASS","waat_receipt")
        doc=json.loads(gzip.decompress((p/S[sid]["output_file"]).read_bytes()))
        reports[sid]={"artifactId":rec["artifactId"],"counts":doc["counts"],"rankableStations":sum(bool(r.get("rankableDirect")) for r in doc["stations"])}
    need(reports["FR:waat_monta_sharded"]["rankableStations"]>0 and reports["FR:waat_monta_public"]["rankableStations"]==0,"waat_primary_scope")
    def inventory_outer(command,**kwargs):
        inventory_run(Path(command[command.index("--out")+1]),"waat_inventory",runner=FixtureRunner())
        return SimpleNamespace(returncode=0)
    parent=root/"fixture-parent";m=run_batch([S["FR:waat_inventory"]],parent,workers=1,attempts=1,runner=inventory_outer)
    need(m["status"]=="complete","fixture_inventory")
    raw,proof=transport("waat",packed(parent))
    restored=root/"restored";state=restore_waat(raw,restored,S["FR:waat_inventory"]["manifest_sha256"])
    fixture=root/"map.json";public=json.loads(archived_fixture(root).read_text());fixture.write_text(json.dumps({"FRWA2P000001":{"status":200,"data":public["map:48.85,2.35"]["data"]}}))
    def outer(command,**kwargs):
        waat_monta_sharded.run(Path(command[command.index("--out")+1]),Path(command[command.index("--inventory")+1]),fixture_map=fixture)
        return SimpleNamespace(returncode=0)
    out=root/"collections";out.mkdir()
    rows=waat_chain(out,restored,outer);r=rows["FR:waat_monta_sharded"]
    need(r["status"]=="ok" and r["parentSetSha256"]==artifact_digest(state)[0],"waat_chain")
    data=waat_monta_sharded.validate_output(verified_state(out/"FR_waat_monta_sharded",S["FR:waat_monta_sharded"]))
    need(data["counts"]["inventoryStations"]==1,"waat_scope")
    return {"status":"same_run_candidate_pass","fixtureParent":proof,"fixtureChild":r,"historicalComparison":reports,"oneMapCollector":True,"freshAcquisition":False}
def powerup(root):
    root.mkdir();seed=root/"national-fixture";(seed/"national").mkdir(parents=True);(seed/"projections").mkdir()
    national={"EVSEData":[{"OperatorID":"CH*POW","EVSEDataRecord":[{"EvseID":"CH*POW*E1"},{"EvseID":"CH*POW*E137808"}]}]}
    pin=seed/"national/national.json";pin.write_text(json.dumps(national));digest=sha(pin.read_bytes())
    write(seed/"national/manifest.json",{"runId":"1234","sha256":digest,"bytes":pin.stat().st_size})
    write(seed/"projections/generation.json",{"nationalSha256":digest,"scope":"national_projection_only","status":"complete"})
    raw,proof=transport("powerup",packed(seed));pin,digest=restore_national(raw,root/"restored",1234)
    urls=[]
    def urlopen(req,**kw):
        url=req.full_url;urls.append(url)
        if url=="https://monta.imgix.net/roaming-data/monta-as-a-cpo-pricing.json":
            return io.BytesIO(json.dumps({"data":[{"evse_id":"CH*POW*E1","currency":"CHF","price_kw":.5}]}).encode())
        if url=="https://management.charge.agrola.ch/d/c166136":
            return io.BytesIO(b'<p class="text-lg font-bold">PowerUp 137808</p> 0.55 CHF<span>/kWh</span>')
        raise AssertionError("unapproved_provider_request")
    def adapter(command,**kwargs):
        old=Path.cwd()
        try:
            os.chdir(kwargs["cwd"])
            with patch("urllib.request.urlopen",side_effect=urlopen),redirect_stdout(io.StringIO()):
                runpy.run_path(command[1],run_name="__main__")
            return subprocess.CompletedProcess(command,0,stdout="",stderr="")
        finally:os.chdir(old)
    def outer(command,**kwargs):
        out=Path(command[command.index("--out")+1])
        if command[1].endswith("swiss_powerup.py"):swiss_powerup.run(out,runner=adapter)
        else:swiss_powerup_closeout.run(out,Path(command[command.index("--source")+1]),runner=adapter)
        return subprocess.CompletedProcess(command,0,stdout="",stderr="")
    out=root/"collections";rows=powerup_chain(out,pin,digest,outer)
    need(all(r["status"]=="ok" for r in rows.values()),"powerup_chain")
    need(len(urls)==2 and all("geo.admin" not in u for u in urls),"duplicate_national_request")
    final=swiss_powerup_closeout.validate_output(verified_state(out/"CH_powerup_closeout",S["CH:powerup_closeout"]))
    need(final["resolvedByDirectPageEvidence"]==["CH*POW*E137808"] and final["counts"]["currentPricedEvseCount"]==2,"powerup_exact_scope")
    return {sid:{"status":"same_run_candidate_pass","fixtureParent":proof,"fixtureChain":r,"nationalSha256":digest,"supplierFixtureCalls":len(urls),"extraNationalCalls":0,"freshAcquisition":False} for sid,r in rows.items()}
def expr(t):return "$"+"{{ "+t+" }}"
def candidate(out,selected,base):
    old=yaml.load(base,Loader=yaml.BaseLoader);head=git("rev-parse","HEAD").strip()
    j=[];jobs=[]
    for mode,sids,needs,cron,timeout in (("waat",["FR:waat_monta_sharded"],"reviewed-renewal",P["waat"]["cron"],90),("powerup",["CH:powerup_monta","CH:powerup_closeout"],"swiss-shared-projection",P["powerup"]["cron"],60)):
        if not set(sids)<=set(selected):continue
        need(all(s not in base for s in sids),"duplicate_route")
        key=mode+"-same-run-chain";jobs.append(key)
        j += ["", "  "+key+":","    needs: "+needs,"    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.event.schedule == '"+cron+"'",
              "    runs-on: ubuntu-24.04","    timeout-minutes: "+str(timeout),"    permissions:","      contents: read","      actions: read","    steps:",
              "      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false",
              "      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'"]
        if mode=="waat":
            j += ["      - uses: actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020","        with:","          node-version: '22'"]
        j += ["      - name: Restore exact current-run parent and execute chain","        id: collect","        env:","          GH_TOKEN: "+expr("github.token"),
              "        run: |","          set +e",'          python scripts/v9_same_run_chains.py --mode '+mode+' --out "$RUNNER_TEMP/chain"'+(" --waat-adapter-sha "+P["waat"]["adapterSha256"] if mode=="waat" else ""),
              "          code=$?","          echo \"code=$code\" >> \"$GITHUB_OUTPUT\"",'          test -f "$RUNNER_TEMP/chain/chain-result.json"',
              "      - name: Validate retained evidence","        id: safe","        if: always() && steps.collect.outcome == 'success'","        run: |",
              '          python scripts/public_safety_check.py "$RUNNER_TEMP/chain/collections"','          python scripts/public_safety_check.py "$RUNNER_TEMP/chain/chain-result.json"',
              "          python - <<'PY'","          import json,os","          from pathlib import Path",
              '          r=json.loads((Path(os.environ["RUNNER_TEMP"])/"chain/chain-result.json").read_text())',
              '          with open(os.environ["GITHUB_OUTPUT"],"a") as f:',
              '              for sid,row in r["rows"].items(): print(sid.replace(":","_")+"="+row["status"],file=f)',"          PY",
              "      - name: Retain chain provenance","        if: always() && steps.safe.outcome == 'success'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
              "          name: tcc-v9-"+mode+"-chain-proof","          path: "+expr("runner.temp")+"/chain/chain-result.json","          if-no-files-found: error","          retention-days: 30"]
        for sid in sids:
            slug=sid.replace(":","_");p=expr("runner.temp")+"/chain/collections/"+slug
            j += ["      - name: Retain validated "+sid,"        if: always() && steps.safe.outputs."+slug+" == 'ok'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-collection-"+slug,"          path: |","            "+p+"/manifest.json","            "+p+"/objects","          if-no-files-found: error","          retention-days: 30",
                  "      - name: Retain sanitized failure "+sid,"        if: always() && steps.safe.outcome == 'success' && steps.safe.outputs."+slug+" != 'ok'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-failure-"+slug,"          path: |","            "+p+"/manifest.json","            "+p+"/failures/*/attempt-*/process.json","          if-no-files-found: warn","          retention-days: 30"]
        if mode=="waat":
            j += ["      - name: Validate retained WAAT checkpoint","        id: checkpoint","        if: always() && steps.safe.outcome == 'success' && steps.collect.outputs.code != '0'","        run: |","          python - <<'PY'","          import os","          from pathlib import Path","          from v9_rebuild.waat_monta_sharded import validate_checkpoint",
                  '          p=Path(os.environ["RUNNER_TEMP"])/"chain/collections/FR_waat_monta_sharded/checkpoints/FR_waat_monta_sharded"',
                  '          if p.is_dir(): validate_checkpoint(p)',"          PY",
                  "      - name: Retain validated WAAT checkpoint","        if: always() && steps.checkpoint.outcome == 'success'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-waat-sharded-checkpoint","          path: "+expr("runner.temp")+"/chain/collections/FR_waat_monta_sharded/checkpoints/FR_waat_monta_sharded","          if-no-files-found: warn","          retention-days: 30"]
        j += ["      - name: Require complete validated chain","        if: always()","        run: test '"+expr("steps.collect.outputs.code")+"' = '0' && test '"+expr("steps.safe.outcome")+"' = 'success'"]
    need(bool(jobs),"no_candidate")
    new=base.rstrip()+"\n"+"\n".join(j)+"\n";after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in after.items() if k!="jobs"}=={k:v for k,v in old.items() if k!="jobs"},"global_schedule")
    need(set(after["jobs"])-set(old["jobs"])==set(jobs) and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"existing_jobs")
    path=out/"v9-scheduled-same-run-chains.yml.reviewed";path.write_text(new)
    return {"status":"PASS","base":P["base"],"checkout":head,"sources":selected,"candidateSha256":sha(path.read_bytes()),"newCronExpressions":0,"supplierCalls":0,"installed":False}
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
    base=git("show",P["base"]+":.github/workflows/v9-scheduled.yml")
    a=P["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"))["rows"]
        need(len(old)==len({r["source"] for r in old})==51,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in old),"prior_rows")
        prev=json.loads(z.read("independent-candidate.json"))
        need({r["source"] for r in prev["sources"]}==set(P["installedNow"]) and prev["status"]=="PASS","installed_delta")
    rows={r["source"]:dict(r,newExecution=False) for r in old if r["source"] not in P["installedNow"]}
    need(len(rows)==47,"remaining_scope")
    # Pin exact SHA of adapter at historical scheduled ref, not current adapter.
    need(git("rev-parse",P["waat"]["historicalParentRef"]+":v9_rebuild/cwd_script.py").strip()==P["waat"]["historicalAdapterBlob"],"parent_adapter_blob")
    P["waat"]["adapterSha256"]=sha(subprocess.check_output(["git","show",P["waat"]["historicalParentRef"]+":v9_rebuild/cwd_script.py"],cwd=ROOT))
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        try:rows["FR:waat_monta_sharded"].update(waat(root/"waat"),newExecution=True)
        except Exception as e:rows["FR:waat_monta_sharded"].update(status="same_run_candidate_blocked",newExecution=True,**err(e))
        try:
            for sid,result in powerup(root/"powerup").items():rows[sid].update(result,newExecution=True)
        except Exception as e:
            for sid in ("CH:powerup_monta","CH:powerup_closeout"):rows[sid].update(status="same_run_candidate_blocked",newExecution=True,**err(e))
    selected=[s for s in P["candidates"] if rows[s]["status"]=="same_run_candidate_pass"]
    if selected:
        try:write(out/"same-run-candidate.json",candidate(out,selected,base))
        except Exception as e:
            for s in selected:rows[s].update(status="candidate_generation_blocked",**err(e))
    rows["FR:waat_monta_public"]["nextImplementation"]="Do not schedule a redundant map collection; derive supplemental detail from the selected sharded map only after equivalent scope and contract verification."
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":88,"supplierCalls":0,"publication":False})
    write(out/"summary.json",{"accounted":47,"newExecutions":3,"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))

#!/usr/bin/env python3
"""Validate actual orchestration contract and build one reviewed matrix candidate."""
import collections,json,os,re,shutil,subprocess,sys,tempfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,gh,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_global_parent_chains import err
from scripts.v9_reviewed_direct_renewal import run,RECIPES
from v9_rebuild.orchestrator import read_sources,artifact_digest
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
p=json.loads((D/"global-national-direct.json").read_bytes())
registry={s["id"]:s for s in read_sources()}
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def expr(t):return "$"+"{{ "+t+" }}"
def qualify(recipe,root):
    sid=recipe["source"];spec=registry[sid]
    need(set(recipe["secretNames"])==set(spec["secret_names"]),"secret_routing")
    stage=root/"signed";stage.mkdir()
    r=restore_receipt(spec["evidence"],stage)
    need(r["sourceId"]==sid and r["technicalValidation"]=="PASS" and r["acquisitionKind"]=="source_execution","source_execution")
    need((r["runId"],r["jobId"],r["runHeadSha"])==(recipe["run"],recipe["job"],recipe["head"]),"exact_receipt")
    j=gh("actions/jobs/"+str(recipe["job"]))
    need(j["run_id"]==recipe["run"] and j["head_sha"]==recipe["head"] and j["conclusion"]=="success","historical_job")
    calls=[]
    def replay(command,**kwargs):
        calls.append(command[1])
        dest=Path(command[command.index("--out")+1]) if "--out" in command else Path(kwargs["cwd"])
        need(dest.resolve().is_relative_to(root.resolve()) and dest.is_dir(),"isolated_replay")
        shutil.copytree(stage,dest,dirs_exist_ok=True)
        return subprocess.CompletedProcess(command,0,stdout="",stderr="")
    result=run(sid,root/"renewed",runner=replay,require_secrets=False)
    row=result["sources"][0]
    if row["status"]!="ok":return {"status":"direct_contract_blocked","collectorReason":row.get("reason"),"exceptionType":row.get("exceptionType"),"replayCalls":len(calls)}
    need(len(calls)==1 and row["artifact_set_sha256"]==r["artifactSetSha256"],"artifact_reproduction")
    proof={"status":"direct_contract_candidate_pass","sourceArtifactId":r["artifactId"],"sourceRun":r["runId"],"artifactSetSha256":row["artifact_set_sha256"],"replayCalls":1,"historicalSourceExecution":True,"freshAcquisition":False,"cronUtc":recipe["cron"],"credentialNamesOnly":recipe["secretNames"],"timeoutSeconds":recipe["timeout"]}
    if sid=="FR:irve_national":
        import gzip
        data=json.loads(gzip.decompress((stage/"data/national/france-irve-dynamic-status-v9.json.gz").read_bytes()))
        proof["dynamicOperationalEvidence"]={"enService":len(data["enServicePdcIds"]),"explicitlyExcluded":len(data["records"]),"states":data["states"],"rawStaticIsNotRuntimeEligibleSnapshot":True}
    return proof
def candidate(out,selected):
    base=git("show",p["base"]+":.github/workflows/v9-scheduled.yml")
    need(base==(D/"v9-scheduled-kilowatt-chain.yml.reviewed").read_text(),"main_blob")
    old=yaml.load(base,Loader=yaml.BaseLoader)
    crons=[x["cron"] for x in old["on"]["schedule"]]
    extra=sorted({r["cron"] for r in selected}-set(crons))
    new=base.replace("  workflow_dispatch:\n","".join("    - cron: '"+c+"'\n" for c in extra)+"  workflow_dispatch:\n",1)
    head=git("rev-parse","HEAD").strip()
    bycron=collections.defaultdict(list)
    for r in selected:
        bycron[r["cron"]].append({"source":r["source"],"slug":r["source"].replace(":","_"),"timeout":r["jobTimeout"],"node":"22" if r["node"] else "","package":r.get("package","")})
    dispatch=" || ".join("(github.event.schedule == '"+c+"' && '"+json.dumps(v,separators=(",",":"))+"')" for c,v in sorted(bycron.items()))
    ifexpr="github.ref == 'refs/heads/main' && github.event_name == 'schedule' && contains(fromJSON('"+json.dumps(sorted(bycron),separators=(",",":"))+"'), github.event.schedule)"
    j=["  restored-national-direct:",
       "    if: "+ifexpr,"    runs-on: ubuntu-24.04","    timeout-minutes: "+expr("matrix.timeout"),
       "    strategy:","      fail-fast: false","      matrix:","        include: "+expr("fromJSON("+dispatch+" || '[]')"),
       "    steps:",
       "      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false",
       "      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'",
       "      - uses: actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020","        if: matrix.node == '22'","        with:","          node-version: '22'",
       "      - name: Restore exact EnergyVision dependency","        if: matrix.package == 'defusedxml==0.7.1'","        run: python -m pip install --disable-pip-version-check -q defusedxml==0.7.1",
       "      - name: Renew one reviewed source once","        id: collect","        env:","          SOURCE_ID: "+expr("matrix.source")]
    for r in selected:
        for name in r["secretNames"]:
            v="secrets."+name
            if name=="UBITRICITY_PCPR_TOKEN":v="(secrets.UBITRICITY_UK_TOKEN || secrets.UBITRICITY_PCPR_TOKEN || secrets.UBITRICITY_UK_PCPR_API_KEY || secrets.UBITRICITY_API_KEY)"
            j.append("          "+name+": "+expr("(matrix.source == '"+r["source"]+"') && "+v+" || ''"))
    j += ["        run: |","          set +e",'          python scripts/v9_reviewed_direct_renewal.py --source "$SOURCE_ID" --out "$RUNNER_TEMP/v9"',"          code=$?",'          echo "code=$code" >> "$GITHUB_OUTPUT"','          test -f "$RUNNER_TEMP/v9/manifest.json"',
          "      - name: Verify safe output","        id: safety","        if: always() && steps.collect.outcome == 'success'",'        run: python scripts/public_safety_check.py "$RUNNER_TEMP/v9"',
          "      - name: Retain validated collection","        if: always() && steps.safety.outcome == 'success' && steps.collect.outputs.code == '0'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-collection-"+expr("matrix.slug"),"          path: |","            "+expr("runner.temp")+"/v9/manifest.json","            "+expr("runner.temp")+"/v9/objects","          if-no-files-found: error","          retention-days: 30",
          "      - name: Retain sanitized failure","        if: always() && steps.safety.outcome == 'success' && steps.collect.outputs.code != '0'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-failure-"+expr("matrix.slug"),"          path: |","            "+expr("runner.temp")+"/v9/manifest.json","            "+expr("runner.temp")+"/v9/failures/*/attempt-*/process.json","          if-no-files-found: error","          retention-days: 30",
          "      - name: Require complete validated source","        if: always()","        run: test '"+expr("steps.collect.outputs.code")+"' = '0' && test '"+expr("steps.safety.outcome")+"' = 'success'"]
    new=new.rstrip()+"\n\n"+"\n".join(j)+"\n"
    after=yaml.load(new,Loader=yaml.BaseLoader)
    need(set(after["jobs"])-set(old["jobs"])=={"restored-national-direct"} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"old_jobs")
    need([x["cron"] for x in after["on"]["schedule"]]==crons+extra,"cron_scope")
    need({k:v for k,v in after.items() if k not in ("on","jobs")}=={k:v for k,v in old.items() if k not in ("on","jobs")},"global")
    need({k:v for k,v in after["on"].items() if k!="schedule"}=={k:v for k,v in old["on"].items() if k!="schedule"},"triggers")
    f=out/"v9-scheduled-national-direct.yml.reviewed";f.write_text(new)
    return {"status":"PASS","base":p["base"],"checkout":head,"candidateSha256":sha(f.read_bytes()),"sources":selected,"newCrons":extra,"firstScheduledGeneration":False,"supplierCalls":0}
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    a=p["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        prior=json.loads(z.read("recurring-results.json"))["rows"]
        need(len(prior)==len({r["source"] for r in prior})==72,"previous_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in prior),"individual_equality")
    rows={r["source"]:dict(r) for r in prior if r["source"] not in p["installedNow"]};need(len(rows)==69,"scope")
    selected=[]
    for recipe in p["recipes"]:
        sid=recipe["source"]
        with tempfile.TemporaryDirectory() as t:
            try:rows[sid].update(qualify(recipe,Path(t)))
            except Exception as e:rows[sid].update(status="direct_contract_failed",**err(e))
        if rows[sid]["status"]=="direct_contract_candidate_pass":selected.append(recipe)
    if selected:
        try:write(out/"national-direct-candidate.json",candidate(out,selected))
        except Exception as e:
            for r in selected:rows[r["source"]].update(status="direct_candidate_generation_failed",**err(e))
    for sid,row in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),row)
    result=list(rows.values())
    write(out/"national-direct-results.json",{"rows":result,"installed":66,"supplierCalls":0,"publication":False})
    write(out/"summary.json",{"accounted":69,"outcomes":dict(collections.Counter(r["status"] for r in result)),"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))

#!/usr/bin/env python3
"""Global executable regression and independent-source candidate review."""
import collections,concurrent.futures,hashlib,json,os,re,subprocess,sys,tempfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_global_all_residual import runtime
from v9_rebuild.orchestrator import read_sources
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
P=json.loads((D/"global-operational-suite-20261130.json").read_bytes())
S={s["id"]:s for s in read_sources()}
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def expr(t):return "$"+"{{ "+t+" }}"
def receipt(sid):
    p=S[sid].get("evidence");return json.loads((ROOT/p).read_bytes()) if p else {}
def files(r):
    return {f["path"]:f["sha256"] for f in (r.get("files") or r.get("sourceFiles") or []) if isinstance(f,dict) and "path" in f and "sha256" in f}
def test(suite,guard):
    env={k:v for k,v in os.environ.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
    env["PYTHONPATH"]=str(guard)+os.pathsep+str(ROOT)+os.pathsep+str(ROOT/"scripts")
    env["NODE_OPTIONS"]="--require="+str(guard/"deny.cjs")
    name="test_v9_"+suite+".py"
    need((ROOT/"tests"/name).is_file(),"suite_not_found")
    try:
        p=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",name,"-v"],cwd=ROOT,env=env,capture_output=True,text=True,timeout=360)
    except subprocess.TimeoutExpired:return {"suite":name,"status":"timeout","seconds":360}
    m=re.search(r"Ran (\d+) tests? in",p.stderr)
    count=int(m.group(1)) if m else 0
    failed=re.findall(r"^(?:FAIL|ERROR): (test_[A-Za-z0-9_]+)",p.stderr,re.M)
    exc=sorted(set(re.findall(r"^([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception|Failure)):",p.stderr,re.M)))
    return {"suite":name,"status":"PASS" if p.returncode==0 and count>0 else "FAIL","testCount":count,"returnCode":p.returncode,"failedTestNames":failed,"exceptionTypes":exc}
def qualify(recipe,row,base):
    sid=recipe["source"];spec=S[sid]
    need(row["suiteStatus"]=="PASS","offline_suite")
    need(sid not in base,"already_scheduled")
    need(spec["secret_names"]==recipe["secret"],"credential_contract")
    with tempfile.TemporaryDirectory() as t:
        proof=restore_receipt(spec["evidence"],Path(t))
        need(proof["sourceId"]==sid and proof["technicalValidation"]=="PASS" and proof["acquisitionKind"]=="source_execution","source_receipt")
        historical=runtime(spec,proof)
        need(historical.get("jobVerified") and historical.get("jobKey") and not historical.get("jobDefinitionError"),"historical_job")
        need(historical.get("toolchain",{}).get("python")=="3.11" and historical.get("toolchain",{}).get("node")=="22","historical_toolchain")
        need(set(recipe["secret"])<=set(historical.get("credentialNamesInWorkflow",[])),"historical_credential_routing")
        own=files(proof);overlaps=[]
        for other in recipe["overlaps"]:
            other_files=files(receipt(other));common=set(own)&set(other_files)
            need(not common,"exact_output_overlap")
            overlaps.append({"source":other,"commonPaths":[],"otherFileCount":len(other_files),"scopeNotEquivalence":True})
        if sid=="GB:connected_kerb_operator":
            need(S["GB:connected_kerb_app"]["module"]=="uk_connected_kerb_app" and spec["module"]=="uk_connected_kerb_operator","kerb_scope")
        return {"status":"independent_candidate_pass","source":sid,"historicalRuntime":historical,"artifactId":proof["artifactId"],"artifactSetSha256":proof["artifactSetSha256"],"overlapReview":overlaps,"recipe":recipe,"freshAcquisition":False}
def candidate(out,selected,base):
    old=yaml.load(base,Loader=yaml.BaseLoader)
    crons=[x["cron"] for x in old["on"]["schedule"]]
    groups={}
    for r in selected:
        need(r["cron"] in crons,"existing_cron")
        groups.setdefault(r["cron"],[]).append({"source":r["source"],"slug":r["source"].replace(":","_"),"timeout":r["timeout"]})
    matrix=" || ".join("(github.event.schedule == '"+c+"' && '"+json.dumps(v,separators=(",",":"))+"')" for c,v in groups.items())
    head=git("rev-parse","HEAD").strip()
    j=["  independent-residual-renewal:",
       "    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && contains(fromJSON('"+json.dumps(list(groups),separators=(",",":"))+"'), github.event.schedule)",
       "    runs-on: ubuntu-24.04","    timeout-minutes: "+expr("matrix.timeout"),
       "    strategy:","      fail-fast: false","      max-parallel: 2","      matrix:","        include: "+expr("fromJSON("+matrix+" || '[]')"),
       "    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false",
       "      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'",
       "      - uses: actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020","        with:","          node-version: '22'",
       "      - name: Run the verified independent collector","        id: collect","        env:","          SOURCE_ID: "+expr("matrix.source")]
    if any(r["secret"] for r in selected):j += ["          CONNECTED_KERB_TOKEN: "+expr("(matrix.source == 'GB:connected_kerb_operator') && secrets.CONNECTED_KERB_TOKEN || ''")]
    j += ["        run: |","          set +e",'          python -m v9_rebuild.orchestrator --source "$SOURCE_ID" --out "$RUNNER_TEMP/v9" --workers 1 --attempts 1',
          "          code=$?","          echo \"code=$code\" >> \"$GITHUB_OUTPUT\"",'          test -f "$RUNNER_TEMP/v9/manifest.json"',
          "      - name: Verify safe output","        id: safe","        if: always() && steps.collect.outcome == 'success'",
          '        run: python scripts/public_safety_check.py "$RUNNER_TEMP/v9"',
          "      - name: Retain verified generation","        if: always() && steps.safe.outcome == 'success' && steps.collect.outputs.code == '0'",
          "        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
          "          name: tcc-v9-collection-"+expr("matrix.slug"),"          path: |",
          "            "+expr("runner.temp")+"/v9/manifest.json","            "+expr("runner.temp")+"/v9/objects",
          "          if-no-files-found: error","          retention-days: 30",
          "      - name: Retain sanitized failure","        if: always() && steps.safe.outcome == 'success' && steps.collect.outputs.code != '0'",
          "        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
          "          name: tcc-v9-failure-"+expr("matrix.slug"),"          path: |",
          "            "+expr("runner.temp")+"/v9/manifest.json","            "+expr("runner.temp")+"/v9/failures/*/attempt-*/process.json",
          "          if-no-files-found: warn","          retention-days: 30"]
    if any(r["source"]=="CH:swisscharge_full" for r in selected):
        j += ["      - name: Retain only validated Swisscharge shards","        id: checkpoint","        if: always() && steps.safe.outcome == 'success' && steps.collect.outputs.code != '0' && matrix.source == 'CH:swisscharge_full'",
              "        run: |","          python - <<'PY'","          import os,shutil","          from pathlib import Path","          from v9_rebuild.swisscharge import validate_checkpoint",
              '          base=Path(os.environ["RUNNER_TEMP"]);src=base/"v9/checkpoints/CH_swisscharge_full";dest=base/"swisscharge-checkpoint"',
              "          if src.is_dir():","              valid=validate_checkpoint(src)","              if valid:","                  dest.mkdir()","                  for i in valid:",
              '                      for suffix in ("json","sha256"): shutil.copy2(src/f"shard-{i}.{suffix}",dest)',
              "          PY",
              "      - name: Preserve validated Swisscharge checkpoint","        if: always() && steps.checkpoint.outcome == 'success'",
              "        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
              "          name: tcc-v9-swisscharge-checkpoint","          path: "+expr("runner.temp")+"/swisscharge-checkpoint",
              "          if-no-files-found: warn","          retention-days: 30"]
    j += ["      - name: Require complete validated generation","        if: always()","        run: test '"+expr("steps.collect.outputs.code")+"' = '0' && test '"+expr("steps.safe.outcome")+"' = 'success'"]
    new=base.rstrip()+"\n\n"+"\n".join(j)+"\n";after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in after.items() if k!="jobs"}=={k:v for k,v in old.items() if k!="jobs"},"global_schedule")
    need(set(after["jobs"])-set(old["jobs"])=={"independent-residual-renewal"} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"existing_jobs")
    path=out/"v9-scheduled-independent-residual.yml.reviewed";path.write_text(new)
    return {"status":"PASS","base":P["base"],"checkout":head,"sources":selected,"candidateSha256":sha(path.read_bytes()),"newCronExpressions":0,"supplierCalls":0,"installed":False}
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
    base=git("show",P["base"]+":.github/workflows/v9-scheduled.yml")
    a=P["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"))["rows"]
        need(len(old)==len({r["source"] for r in old})==53,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in old),"prior_rows")
        prev=json.loads(z.read("fixed-core-candidate.json"))
        need(set(prev["sources"])==set(P["installedNow"]) and prev["status"]=="PASS","installed_delta")
    rows={r["source"]:dict(r,newExecution=False) for r in old if r["source"] not in P["installedNow"]}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(rows)==51 and len(active)==43 and active==set(P["suites"]),"remaining_scope")
    suites=sorted(set(x for v in P["suites"].values() for x in v));results={}
    with tempfile.TemporaryDirectory() as t:
        guard=Path(t)
        (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
        (guard/"deny.cjs").write_text("const net=require('node:net'); const dns=require('node:dns');const deny=()=>{throw new Error('offline_network_forbidden')};net.Socket.prototype.connect=deny;net.connect=deny;net.createConnection=deny;dns.lookup=deny;dns.resolve=deny;")
        p=subprocess.run([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],env={**os.environ,"PYTHONPATH":str(guard)},capture_output=True,text=True,timeout=10)
        need(p.returncode!=0 and "offline_network_forbidden" in p.stderr,"network_guard")
        with concurrent.futures.ThreadPoolExecutor(max_workers=P["workers"]) as pool:
            futures={pool.submit(test,s,guard):s for s in suites}
            for f in concurrent.futures.as_completed(futures):
                s=futures[f]
                try:results[s]=f.result()
                except Exception as e:results[s]={"suite":s,"status":"FAIL",**err(e)}
                write(out/"suites"/(s+".json"),results[s])
    for sid in active:
        r=rows[sid];checks=[results[x] for x in P["suites"][sid]]
        r.update(newExecution=True,suiteResults=checks,suiteStatus="PASS" if all(x["status"]=="PASS" for x in checks) else "FAIL")
        r["operationalStatus"]="fixture_contract_validated_not_scheduled" if r["suiteStatus"]=="PASS" else "fixture_contract_blocked"
    selected=[]
    for recipe in P["recipes"]:
        r=rows[recipe["source"]]
        try:r.update(qualify(recipe,r,base));selected.append(recipe)
        except Exception as e:r.update(status="independent_candidate_blocked",**err(e))
    if selected:
        try:write(out/"independent-candidate.json",candidate(out,selected,base))
        except Exception as e:
            for r in selected:rows[r["source"]].update(status="candidate_generation_blocked",**err(e))
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":84,"supplierCalls":0,"publication":False})
    write(out/"summary.json",{"accounted":51,"activeContractTests":43,"uniqueSuites":len(suites),"suiteOutcomes":dict(collections.Counter(r["status"] for r in results.values())),"routeSuiteOutcomes":dict(collections.Counter(rows[s]["suiteStatus"] for s in active)),"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))

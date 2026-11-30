#!/usr/bin/env python3
"""Exercise real signed last-good bootstrap, selection, restoration and continuation."""
import collections,copy,hashlib,io,json,os,subprocess,sys,tempfile,zipfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts"),str(ROOT/"tests")]
from scripts.v9_global_closure import write,sha,REPO_ID
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_fixed_core_scheduled import latest,restore,bootstrap,MOD,WORKFLOW,TITLE,job_name,artifact_name
from scripts.v9_verified_renewal_inputs import fixed_continuation,verified_state
from v9_rebuild.orchestrator import read_sources,artifact_digest
import test_v9_france_fixed_core as frtest
import test_v9_spain_fixed_core as estest
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
P=json.loads((D/"global-last-good-20261130.json").read_bytes())
S={s["id"]:s for s in read_sources()}
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def reject(fn,code):
    try:fn()
    except (ValueError,OSError,KeyError,TypeError) as e:need(str(e)==code,"unexpected_rejection")
    else:raise ValueError("invalid_parent_accepted")
def packed(folder):
    f=io.BytesIO()
    with zipfile.ZipFile(f,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file():z.write(p,p.relative_to(folder).as_posix())
    return f.getvalue()
def qualify(sid,root):
    root.mkdir();spec=S[sid];module=MOD[sid];test=frtest if sid.startswith("FR:") else estest
    initial=root/"initial";proof=bootstrap(initial,spec,module)
    fixture=root/"fixture";fixture.mkdir();_,pages=test.seeds_and_pages(fixture)
    if sid.startswith("FR:"):pages["stations-e.com"]=pages["stations-e.com"].replace("0,54","0,59")
    a,report=fixed_continuation(root/"first",spec,module,initial,test.runner_for(pages))
    need(all(r["status"]=="unchanged" for r in report["results"]),"first_continuation")
    raw=packed(root/"first")
    def run(i,n):
        return {"id":i,"run_number":n,"workflow_id":WORKFLOW,"head_branch":"main","event":"schedule","display_title":TITLE,"repository":{"id":REPO_ID},"run_attempt":1,"head_sha":str(i%10)*40,"status":"completed","created_at":"2026-12-02T05:23:00Z"}
    cur=run(105,5);old=run(103,3);failed=run(104,4)
    job={"id":200,"name":job_name(sid),"run_id":old["id"],"head_sha":old["head_sha"],"status":"completed","conclusion":"success"}
    badjob={**job,"run_id":failed["id"],"head_sha":failed["head_sha"],"conclusion":"failure"}
    art={"id":300,"name":artifact_name(sid),"expired":False,"digest":"sha256:"+sha(raw),"size_in_bytes":len(raw),"workflow_run":{"id":old["id"],"head_sha":old["head_sha"],"head_branch":"main","repository_id":REPO_ID}}
    records={f"actions/workflows/{WORKFLOW}/runs?branch=main&event=schedule&per_page=100&page=1":{"workflow_runs":[cur,failed,old]},
             "actions/runs/104/jobs?per_page=100":{"jobs":[badjob],"total_count":1},
             "actions/runs/103/jobs?per_page=100":{"jobs":[job],"total_count":1},
             "actions/runs/103/artifacts?per_page=100":{"artifacts":[art],"total_count":1},
             "actions/artifacts/300/zip":raw}
    def get(path,**kw):return copy.deepcopy(records[path])
    selected=latest(cur,sid,get);need(selected[0]["id"]==old["id"],"failed_job_not_last_good")
    r=restore(selected,root/"restored",spec,get);need(r["artifactSetSha256"]==a["artifact_set_sha256"],"restored_exact")
    b,second=fixed_continuation(root/"second",spec,module,root/"restored",test.runner_for(pages))
    need(all(x["status"]=="unchanged" for x in second["results"]),"second_continuation")
    state=verified_state(root/"second",spec);hist=state/"data/tariff_history"
    need(not hist.exists() or not list(hist.iterdir()),"duplicate_history")
    art["expired"]=True;reject(lambda:latest(cur,sid,get),"last_good_unavailable");art["expired"]=False
    records["actions/runs/103/artifacts?per_page=100"]={"artifacts":[],"total_count":0}
    reject(lambda:latest(cur,sid,get),"last_good_unavailable")
    records["actions/runs/103/artifacts?per_page=100"]={"artifacts":[art],"total_count":1}
    records["actions/artifacts/300/zip"]=raw+b"tamper";reject(lambda:restore(selected,root/"corrupt",spec,get),"last_good_zip_integrity")
    records["actions/artifacts/300/zip"]=raw
    art["workflow_run"]["head_sha"]="a"*40;reject(lambda:latest(cur,sid,get),"last_good_origin")
    art["workflow_run"]["head_sha"]=old["head_sha"]
    records[f"actions/workflows/{WORKFLOW}/runs?branch=main&event=schedule&per_page=100&page=1"]={"workflow_runs":[cur]}
    need(latest(cur,sid,get) is None,"first_generation_selection")
    return {"status":"fixed_last_good_candidate_pass","bootstrap":proof,"firstSetSha256":a["artifact_set_sha256"],"secondSetSha256":b["artifact_set_sha256"],"failedJobSkipped":True,"missingExpiredCorruptWrongOriginRejected":True,"newProviderCalls":0,"freshAcquisition":False}
def expr(t):return "$"+"{{ "+t+" }}"
def candidate(out,selected,base):
    cron=P["proposedCronUtc"];old=yaml.load(base,Loader=yaml.BaseLoader)
    crons=[x["cron"] for x in old["on"]["schedule"]]
    need(cron not in crons and all(s not in json.dumps(old["jobs"]) for s in selected),"duplicate_schedule")
    head=git("rev-parse","HEAD").strip()
    oldname=old["run-name"];need(oldname.startswith(expr("")[:3]) and oldname.endswith("}}"),"run_name")
    newname=oldname.replace(expr("")[:3],expr("")[:3]+"github.event.schedule == '"+cron+"' && 'V9 fixed core renewal' || ",1)
    new=base.replace("run-name: "+oldname,"run-name: "+newname,1).replace("  workflow_dispatch:\n","    - cron: '"+cron+"'\n  workflow_dispatch:\n",1)
    matrix=json.dumps([{"source":s,"slug":s.replace(":","_")} for s in selected],separators=(",",":"))
    j=["  fixed-core-renewal:","    name: fixed-core-renewal ("+expr("matrix.source")+")",
       "    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.event.schedule == '"+cron+"'",
       "    runs-on: ubuntu-24.04","    timeout-minutes: 30","    permissions:","      contents: read","      actions: read",
       "    strategy:","      fail-fast: false","      matrix:","        include: "+expr("fromJSON('"+matrix+"')"),
       "    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false",
       "      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'",
       "      - name: Renew from last verified generation","        env:","          GH_TOKEN: "+expr("github.token"),"          SOURCE_ID: "+expr("matrix.source"),
       '        run: python scripts/v9_fixed_core_scheduled.py --source "$SOURCE_ID" --out "$RUNNER_TEMP/fixed"',
       "      - name: Verify safe output",'        run: python scripts/public_safety_check.py "$RUNNER_TEMP/fixed/collection"',
       "      - name: Retain verified generation","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
       "          name: tcc-v9-collection-"+expr("matrix.slug"),"          path: |",
       "            "+expr("runner.temp")+"/fixed/collection/manifest.json","            "+expr("runner.temp")+"/fixed/collection/objects",
       "          if-no-files-found: error","          retention-days: 30",
       "      - name: Retain renewal provenance","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
       "          name: tcc-v9-fixed-proof-"+expr("matrix.slug"),"          path: "+expr("runner.temp")+"/fixed/renewal-proof.json","          if-no-files-found: error","          retention-days: 30"]
    new=new.rstrip()+"\n\n"+"\n".join(j)+"\n"
    after=yaml.load(new,Loader=yaml.BaseLoader)
    need([x["cron"] for x in after["on"]["schedule"]]==crons+[cron],"schedule_change")
    need({k:v for k,v in after["on"].items() if k!="schedule"}=={k:v for k,v in old["on"].items() if k!="schedule"},"triggers")
    need(all(after[k]==old[k] for k in old if k not in ("run-name","on","jobs")),"global")
    need(set(after["jobs"])-set(old["jobs"])=={"fixed-core-renewal"} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"old_jobs")
    path=out/"v9-scheduled-fixed-core.yml.reviewed";path.write_text(new)
    return {"status":"PASS","base":P["base"],"checkout":head,"sources":selected,"candidateSha256":sha(path.read_bytes()),"cronUtc":cron,"newCronExpressions":1,"installed":False,"supplierCalls":0}
def receipt(sid):
    p=S[sid].get("evidence");return json.loads((ROOT/p).read_bytes()) if p else {}
def paths(r):
    return {f["path"]:f["sha256"] for f in (r.get("files") or r.get("sourceFiles") or []) if isinstance(f,dict) and "path" in f and "sha256" in f}
def review(row,base):
    sid=row["source"];r=receipt(sid);own=paths(r)
    old=row.get("priorEvidence",{})
    # Review the actual receipt file list from both sides; do not treat same filenames as identical data.
    o=[]
    for p in row.get("overlapProofs",[]):
        other=p["source"]
        if other not in S:continue
        remote=paths(receipt(other));common=set(own)&set(remote)
        o.append({"source":other,"alreadyScheduled":other in base,"sameHashPaths":sorted(k for k in common if own[k]==remote[k]),"differentHashPaths":sorted(k for k in common if own[k]!=remote[k]),"onlyThisPaths":sorted(set(own)-set(remote)),"onlyOtherPaths":sorted(set(remote)-set(own))})
    return {"receiptArtifactId":r.get("artifactId"),"acquisitionKind":r.get("acquisitionKind"),"acquisitionScope":r.get("acquisitionScope",S[sid].get("acquisition_scope")),"sourceFileCount":len(own),"overlaps":o,"parents":[{"source":p["source"],"scheduled":p["source"] in base} for p in row.get("parentContracts",[])],"newExecution":False}
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
    base=git("show",P["base"]+":.github/workflows/v9-scheduled.yml")
    a=P["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"))["rows"]
        need(len(old)==len({r["source"] for r in old})==62,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in old),"prior_rows")
        prev=json.loads(z.read("swiss-projection-candidate.json"))
        need(set(prev["sources"])==set(P["installedNow"]) and prev["status"]=="PASS","installed_delta")
    rows={r["source"]:dict(r,newExecution=False) for r in old if r["source"] not in P["installedNow"]}
    need(len(rows)==53,"remaining_scope")
    selected=[]
    with tempfile.TemporaryDirectory() as t:
        for sid in P["fixed"]:
            r=rows[sid];r["newExecution"]=True
            try:r.update(qualify(sid,Path(t)/sid.replace(":","_")));selected.append(sid)
            except Exception as e:r.update(status="fixed_last_good_blocked",**err(e))
        if selected:
            try:write(out/"fixed-core-candidate.json",candidate(out,selected,base))
            except Exception as e:
                for s in selected:rows[s].update(status="candidate_generation_blocked",**err(e))
    for sid,r in rows.items():
        if sid not in P["fixed"] and r["status"]!="preserved_disposition":
            try:r["currentInputReview"]=review(r,base)
            except Exception as e:r["currentInputReviewError"]=err(e)
        write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":82,"supplierCalls":0,"publication":False})
    write(out/"summary.json",{"accounted":53,"newExecution":2,"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))

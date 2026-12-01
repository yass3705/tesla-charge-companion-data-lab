#!/usr/bin/env python3
"""Renew the raw IZIVIA capture from a verified same-run IRVE parent; retain unadmitted evidence."""
import argparse,collections,gzip,json,math,os,sys,tempfile
from datetime import datetime
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID,sha,write
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_electroverse_cycle_history import all_items
from scripts.v9_fixed_core_scheduled import WORKFLOW,restore
from scripts.v9_aggregate_scheduled_bindings import load_producer_specs
from scripts.v9_global_next_residual import signed
from scripts.v9_verified_renewal_inputs import verified_state
from scripts.v9_izivia_irve_candidate import norm,run as capture
from v9_rebuild import france_irve as fr,izivia_fast as iz
SID="FR:izivia_fast"; PARENT="FR:irve_national"; SLOT="17 2 * * *"
PRODUCER="48b8ea4a013e7716cc2ced5fb0f916267e9b119f"
def inputs(state,reference,meta):
    m=fr.validate_output(state)
    hist=json.loads(gzip.decompress(reference.read_bytes()))
    refs={norm(s["stationId"]):s for s in hist["stations"] if s.get("network")=="IZIVIA FAST"}
    national=json.loads(gzip.decompress((state/fr.STATIC/"all.json.gz").read_bytes()))
    dynamic=json.loads(gzip.decompress((state/fr.DYNAMIC).read_bytes()))
    excluded={norm(r["id_pdc_itinerance"]) for r in dynamic["records"]}
    by=collections.defaultdict(list)
    import re
    for r in national:
        sid=norm(r[0])
        if re.fullmatch(r"FRIZFPFAST\d+",sid):by[sid].append(r)
    stations=[];ledger=[];counts=collections.Counter()
    for sid,rs in sorted(by.items()):
        status="candidate_new_requires_official_identity"
        if len(rs)!=1:status="ambiguous_station"
        else:
            r=rs[0];ids={norm(v) for g in r[8] for v in g[6]};active=sorted(ids-excluded)
            if r[5]!="IZIVIA":status="operator_mismatch"
            elif not all(type(v) in (float,int) and math.isfinite(v) for v in r[3:5]):status="invalid_coordinates"
            elif not active:status="no_remaining_supported_evse"
            elif sid in refs:
                status="known_exact_station_evse" if ids & {norm(v) for v in refs[sid]["pdcIds"]} else "historical_evse_mismatch"
            if status in ("known_exact_station_evse","candidate_new_requires_official_identity"):
                stations.append({"stationId":sid,"network":"IZIVIA FAST","name":r[1],"address":r[2],"lat":r[3],"lon":r[4],"pdcIds":active})
        counts[status]+=1;ledger.append({"stationId":sid,"state":status})
    need(sum(counts.values())==len(by) and len(stations)==counts["known_exact_station_evse"]+counts["candidate_new_requires_official_identity"],"input_scope")
    return {"stations":stations},dict(meta,irveAllSha256=m["allSha256"],historicalReferenceSha256=sha(reference.read_bytes()),historicalReferenceForIdentityOnly=True,inputCounts=dict(counts),inputLedger=ledger,freshNationalAcquisition=False)
def identity(r):
    return r["workflow_id"]==WORKFLOW and r["head_branch"]=="main" and r["event"]=="schedule" and r["repository"]["id"]==REPO_ID and r["run_attempt"]==1
def parent(run,root):
    need(identity(run),"current_run_identity")
    jobs=all_items(gh,f"actions/runs/{run['id']}/jobs?per_page=100","jobs")
    hit=[j for j in jobs if j["name"].startswith("restored-national-direct ("+PARENT+",")]
    need(len(hit)==1,"irve_job")
    j=hit[0]
    need(j["run_id"]==run["id"] and j["head_sha"]==run["head_sha"] and j["status"]=="completed" and j["conclusion"]=="success","irve_job_origin")
    arts=all_items(gh,f"actions/runs/{run['id']}/artifacts?per_page=100","artifacts")
    hits=[a for a in arts if a["name"]=="tcc-v9-collection-FR_irve_national"]
    need(len(hits)==1,"irve_artifact")
    a=hits[0];o=a["workflow_run"]
    need(not a["expired"] and o["id"]==run["id"] and o["head_sha"]==run["head_sha"] and o["head_branch"]=="main" and o["repository_id"]==REPO_ID,"irve_origin")
    # Read the actual scheduled workflow at its recorded head; do not assume producer version.
    import subprocess
    subprocess.run(["git","fetch","--no-tags","--depth=1","--filter=blob:none","origin",run["head_sha"]],cwd=ROOT,check=True,capture_output=True,timeout=300)
    body=subprocess.check_output(["git","show",run["head_sha"]+":.github/workflows/v9-scheduled.yml"],cwd=ROOT,text=True)
    job=yaml.load(body,Loader=yaml.BaseLoader)["jobs"]["restored-national-direct"]
    need(job["steps"][0]["with"]["ref"]==PRODUCER and '"source":"FR:irve_national"' in job["strategy"]["matrix"]["include"],"irve_producer")
    spec=load_producer_specs(root,PRODUCER,[PARENT])[PARENT]
    info=restore((run,j,a),root/"parent",spec)
    return verified_state(root/"parent",spec),dict(irveArtifactId=a["id"],irveSetSha256=info["artifactSetSha256"],irveRunId=run["id"],irveJobId=j["id"])
def execute(out):
    need(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule" and os.environ.get("SLOT")==SLOT,"scheduled_main_only")
    need(not out.exists() and not out.resolve().is_relative_to(ROOT),"new_isolated_output")
    out.mkdir()
    proof={"status":"blocked","publication":False,"admitted":False}
    try:
        run=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
        need(identity(run) and run["head_sha"]==os.environ["GITHUB_SHA"],"current_run")
        if datetime.fromisoformat(run["created_at"].replace("Z","+00:00")).weekday()!=2:proof["status"]="skipped"
        else:
            with tempfile.TemporaryDirectory() as t:
                state,meta=parent(run,Path(t))
                args=inputs(state,ROOT/iz.NATIONAL,meta)
                os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
                proof=capture(out,prepared=args)
    except Exception as e:proof.update(exceptionType=type(e).__name__)
    write(out/"proof.json",proof)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:print("status="+proof["status"],file=f)
    return 0 if proof["status"] in ("skipped","official_irve_bound_candidate_pass") else 1
def candidate(base,head):
    old=yaml.load(base,Loader=yaml.BaseLoader)
    need(SLOT in [x["cron"] for x in old["on"]["schedule"]],"existing_slot")
    need("izivia-fast-candidate-renewal" not in old["jobs"] and SID not in base,"duplicate_route")
    need(old["jobs"]["restored-national-direct"]["steps"][0]["with"]["ref"]==PRODUCER,"parent_route")
    def ex(s):return "$"+"{{ "+s+" }}"
    lines=["","  izivia-fast-candidate-renewal:","    needs: restored-national-direct","    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.event.schedule == '17 2 * * *'","    runs-on: ubuntu-24.04","    timeout-minutes: 130","    permissions:","      contents: read","      actions: read","    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false","      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'","      - run: python -m pip install --disable-pip-version-check -q PyYAML defusedxml==0.7.1","      - name: Renew raw capture on weekly same-run IRVE","        id: collect","        env:","          GH_TOKEN: "+ex("github.token"),"          SLOT: "+ex("github.event.schedule"),'        run: python scripts/v9_izivia_recurring_candidate.py --out "$RUNNER_TEMP/izivia"',"      - name: Verify safe output","        id: safe","        if: always() && steps.collect.outputs.status != 'skipped'",'        run: python scripts/public_safety_check.py "$RUNNER_TEMP/izivia"',"      - name: Retain diagnostic proof","        if: always() && steps.safe.outcome == 'success'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-izivia-fast-renewal-proof","          path: "+ex("runner.temp")+"/izivia/proof.json","          if-no-files-found: error","          retention-days: 30","      - name: Retain raw validated candidate only","        if: steps.safe.outcome == 'success' && steps.collect.outputs.status == 'official_irve_bound_candidate_pass'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-candidate-FR_izivia_fast","          path: "+ex("runner.temp")+"/izivia/candidate","          if-no-files-found: error","          retention-days: 30"]
    new=base.rstrip()+"\n"+"\n".join(lines)+"\n"
    after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in after.items() if k!="jobs"} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"existing_routes_changed")
    return new
def audit(out,plan,git):
    a=plan["remaining18Operational"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json")); rr=old["rows"]
        need(old["installed"]==107 and old["publication"] is False and len(rr)==28,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rr),"prior_rows")
        ca=json.loads(z.read("recurring-schedule-candidate.json"))
        need(set(ca["sources"])==set(a["installedNow"]) and ca["status"]=="PASS","installed_delta")
        previous=z.read("v9-scheduled-final-batch-reviewed.yml")
        need(sha(previous)==ca["candidateSha256"],"prior_candidate")
    base=git("show",plan["base"]+":.github/workflows/v9-scheduled.yml")
    need(base.encode()==previous,"exact_installed_workflow")
    rows={r["source"]:dict(r,newExecution=False) for r in rr if r["source"] not in a["installedNow"]}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(rows)==26 and len(active)==18 and active==set(a["sources"]),"scope")
    selected=[]
    try:
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);n=root/"irve";h=root/"historical"
            x=signed(PARENT,n);y=signed(SID,h)
            need(sha((h/iz.NATIONAL).read_bytes())==sha((ROOT/iz.NATIONAL).read_bytes()),"pinned_identity_reference")
            doc,meta=inputs(n,ROOT/iz.NATIONAL,{"irveArtifactId":x["artifactId"],"irveSetSha256":x["artifactSetSha256"]})
            p=plan["iziviaCapAudit"];q=p["candidate"]
            with archive(p["runId"],p["headSha"],q["artifactId"],q["sha256"],q["bytes"]) as z:
                proof=json.loads(z.read("manifest.json"))
                need(proof["irveSetSha256"]==meta["irveSetSha256"] and proof["irveAllSha256"]==meta["irveAllSha256"],"exact_prior_irve")
                raw=z.read(iz.NATIONAL.as_posix())
                need(sha(raw)==proof["inputSha256"] and json.loads(gzip.decompress(raw))==doc,"national_input_parity")
                need(proof["inputLedger"]==meta["inputLedger"] and proof["inputCounts"]==meta["inputCounts"],"identity_ledger_parity")
                need(proof["admitted"] is False and proof["status"]=="official_irve_bound_candidate_pass","raw_candidate_verified")
            head=git("rev-parse","HEAD").strip()
            new=candidate(base,head)
            (out/"v9-scheduled-izivia-reviewed.yml").write_text(new)
            write(out/"recurring-schedule-candidate.json",{"status":"PASS","sources":[SID],"base":plan["base"],"checkout":head,"candidateSha256":sha(new.encode()),"newCronExpressions":0,"slot":SLOT,"weekdayUTC":"Wednesday","rawCandidateOnly":True,"installed":False})
            rows[SID]["operationalReview"]={"status":"raw_candidate_renewal_pass","sourceArtifactId":q["artifactId"],"inputParity":True,"runtimeAdmissionPending":True,"supplierCalls":0};selected=[SID]
    except Exception as e:rows[SID]["operationalReview"]={"status":"blocked","exceptionType":type(e).__name__}
    rows[SID]["newExecution"]=True
    for sid in active-{SID}:
        r=rows[sid]
        if sid in {"BE:final_gap_archive","GB:midhope_verified","FR:treated_reliability"}:
            status="archive_or_audit_no_supplier_cadence_proposed"
        elif sid=="FR:electroverse_status":status="optional_quota_deferred"
        elif sid in {"FR:canonical","CH:swiss_bundle","CH:swiss_integration"}:status="derived_import_dependency_not_supplier_collection"
        else:status="existing_renewal_gate_preserved"
        r["operationalReview"]={"status":status,"priorGate":r.get("allRemainingQualification",{}).get("gate"),"noNewSupplierCalls":True,"lastGoodPreserved":True}
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":109,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":26,"active":18,"installed":109,"candidateSources":selected,"supplierCalls":0,"publication":False})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    raise SystemExit(execute(a.out))

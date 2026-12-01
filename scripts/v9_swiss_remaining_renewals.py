#!/usr/bin/env python3
"""Qualify remaining renewable evidence without replaying archived tariffs as fresh."""
import argparse,collections,json,os,sys,datetime,re
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID,sha,write,check_zip
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_electroverse_cycle_history import all_items
from scripts.v9_fixed_core_scheduled import WORKFLOW
from scripts.swiss_national_input import validate,operator_records,URL
from scripts.v9_residual_supplier_proofs import official,OFFICIAL
SLOT="17 2 * * *"
PRODUCER="df994ec2e6d31fd6c7b7d5c36ecd7384a31d5e10"
PARENT="swiss-shared-projection"
ART="tcc-v9-swiss-national-generation"
WATCH={"CH:ebs_closeout":"CH*EBS","CH:iwb_basel":"CH*IWB","CH:ail_emoti":"CH*AIL","CH:plenitude_closeout":"CH*PLN"}
ATLAS={"CH:cci_move","CH:mmn_move","CH:soc_move","CH:cpi_finalization","CH:easy_closeouts"}
WAAT="FR:waat_monta_public"
def verify_national(raw,manifest,generation,run_id):
    validate(raw)
    digest=sha(raw)
    need(str(manifest["runId"])==str(run_id) and manifest["source"]==URL and manifest["sha256"]==digest and manifest["bytes"]==len(raw),"national_manifest")
    need(generation["nationalSha256"]==digest and generation["scope"]=="national_projection_only","national_generation")
    return digest
def identity(run):
    return run["workflow_id"]==WORKFLOW and run["head_branch"]=="main" and run["event"]=="schedule" and run["repository"]["id"]==REPO_ID and run["run_attempt"]==1
def parent(run):
    need(identity(run),"current_run_identity")
    jobs=all_items(gh,f"actions/runs/{run['id']}/jobs?per_page=100","jobs")
    hit=[j for j in jobs if j["name"]==PARENT]
    need(len(hit)==1,"national_job")
    j=hit[0]
    need(j["run_id"]==run["id"] and j["head_sha"]==run["head_sha"] and j["status"]=="completed" and j["conclusion"]=="success","national_job_origin")
    arts=all_items(gh,f"actions/runs/{run['id']}/artifacts?per_page=100","artifacts")
    hits=[a for a in arts if a["name"]==ART]
    need(len(hits)==1,"national_artifact")
    a=hits[0];o=a["workflow_run"]
    need(not a["expired"] and o["id"]==run["id"] and o["head_sha"]==run["head_sha"] and o["head_branch"]=="main" and o["repository_id"]==REPO_ID,"national_origin")
    import subprocess
    subprocess.run(["git","fetch","--no-tags","--depth=1","--filter=blob:none","origin",run["head_sha"]],cwd=ROOT,check=True,capture_output=True,timeout=300)
    body=subprocess.check_output(["git","show",run["head_sha"]+":.github/workflows/v9-scheduled.yml"],cwd=ROOT,text=True)
    job=yaml.load(body,Loader=yaml.BaseLoader)["jobs"][PARENT]
    need(job["steps"][0]["with"]["ref"]==PRODUCER,"national_producer")
    b=gh("actions/artifacts/"+str(a["id"])+"/zip",binary=True)
    need(len(b)==a["size_in_bytes"] and a["digest"].startswith("sha256:"),"national_zip_size")
    with check_zip(b,a["digest"].split(":",1)[1]) as z:
        def entry(name):
            paths=[p for p in z.namelist() if p==name or p.endswith("/"+name)]
            need(len(paths)==1,"national_archive_path")
            return z.read(paths[0])
        raw=entry("national.json");m=json.loads(entry("manifest.json"));g=json.loads(entry("generation.json"))
    digest=verify_national(raw,m,g,run["id"])
    return raw,dict(nationalSha256=digest,nationalArtifactId=a["id"],nationalRunId=run["id"],nationalJobId=j["id"])
def bind(raw,meta,pages):
    need(set(pages["sources"])==set(WATCH),"official_scope")
    groups=json.loads(raw)["EVSEData"]
    rows={}
    for sid,op in WATCH.items():
        rec,amb=operator_records(groups,op)
        p=pages["sources"][sid]
        need(set(p)==set(OFFICIAL[sid]),"official_url_scope")
        for value in p.values():
            if value["status"]=="retrieved_review_required":
                need(all(re.fullmatch(r"[a-f0-9]{64}",value[k]) for k in ("bodySha256","textSha256")) and isinstance(value["priceContext"],list),"page_proof")
        rows[sid]={"status":"raw_evidence_review_required" if all(v["status"]=="retrieved_review_required" for v in p.values()) else "partial_evidence_review_required","operatorId":op,"nationalEvseCount":len(rec),"ambiguousNationalIds":sorted(amb),"nationalEvseIds":sorted(set(rec)-amb),"pages":p,"freshTariffProof":False,"admitted":False,"publication":False,**meta}
    return rows
def execute(out):
    need(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule" and os.environ.get("SLOT")==SLOT,"scheduled_main_only")
    need(not out.exists() and not out.resolve().is_relative_to(ROOT),"isolated_output")
    out.mkdir()
    report={"status":"blocked","publication":False,"admitted":False}
    try:
        run=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
        need(identity(run) and run["head_sha"]==os.environ["GITHUB_SHA"],"current_run")
        if datetime.datetime.fromisoformat(run["created_at"].replace("Z","+00:00")).weekday()!=2:
            report["status"]="skipped"
        else:
            raw,meta=parent(run)
            os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
            rows=bind(raw,meta,official(out))
            for sid,row in rows.items():write(out/(sid.replace(":","_")+".json"),row)
            report.update(status="evidence_review_required",rows={s:r["status"] for s,r in rows.items()},**meta)
    except Exception as e:report.update(exceptionType=type(e).__name__)
    write(out/"proof.json",report)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:print("status="+report["status"],file=f)
    return 0 if report["status"]!="blocked" else 1
def candidate(base,head):
    old=yaml.load(base,Loader=yaml.BaseLoader)
    need(SLOT in [x["cron"] for x in old["on"]["schedule"]],"existing_slot")
    need(old["jobs"][PARENT]["steps"][0]["with"]["ref"]==PRODUCER,"producer_pin")
    need("swiss-residual-evidence-renewal" not in old["jobs"],"duplicate_route")
    def ex(s):return "$"+"{{ "+s+" }}"
    lines=["","  swiss-residual-evidence-renewal:",
      "    needs: "+PARENT,
      "    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.event.schedule == '17 2 * * *'",
      "    runs-on: ubuntu-24.04","    timeout-minutes: 30","    permissions:","      contents: read","      actions: read","    steps:",
      "      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false",
      "      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'",
      "      - run: python -m pip install --disable-pip-version-check -q PyYAML defusedxml==0.7.1",
      "      - name: Renew raw public evidence on shared national generation","        id: collect","        env:","          GH_TOKEN: "+ex("github.token"),"          SLOT: "+ex("github.event.schedule"),
      '        run: python scripts/v9_swiss_remaining_renewals.py --out "$RUNNER_TEMP/swiss-residual"',
      "      - name: Verify safe output","        id: safe","        if: always() && steps.collect.outputs.status != 'skipped'",
      '        run: python scripts/public_safety_check.py "$RUNNER_TEMP/swiss-residual"',
      "      - name: Retain evidence or sanitized failure","        if: always() && steps.safe.outcome == 'success'",
      "        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
      "          name: tcc-v9-swiss-residual-evidence","          path: "+ex("runner.temp")+"/swiss-residual","          if-no-files-found: error","          retention-days: 30"]
    new=base.rstrip()+"\n"+"\n".join(lines)+"\n"
    after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in after.items() if k!="jobs"} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"existing_routes_changed")
    return new
def audit(out,plan,git):
    a=plan["remaining17Operational"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rr=old["rows"]
        need(old["installed"]==109 and old["publication"] is False and len(rr)==26,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rr),"prior_rows")
        ca=json.loads(z.read("recurring-schedule-candidate.json"))
        need(ca["status"]=="PASS" and ca["sources"]==["FR:izivia_fast"],"installed_delta")
        previous=z.read("v9-scheduled-izivia-reviewed.yml")
        need(sha(previous)==ca["candidateSha256"],"prior_candidate")
    base=git("show",plan["base"]+":.github/workflows/v9-scheduled.yml")
    need(base.encode()==previous,"exact_installed_workflow")
    rows={r["source"]:dict(r,newExecution=False) for r in rr if r["source"]!="FR:izivia_fast"}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(rows)==25 and len(active)==17 and set(WATCH)|ATLAS|{WAAT}=={s for s,r in rows.items() if r.get("operationalReview",{}).get("status")=="existing_renewal_gate_preserved"},"remaining_scope")
    p=plan["swissScopeAudit"];q=p["official"]
    with archive(p["officialRunId"],p["officialHeadSha"],q["artifactId"],q["sha256"],q["bytes"]) as z:
        pages=json.loads(z.read("proof.json"))
        need(pages["mode"]=="official" and pages["publication"] is False and pages["automaticTariffAdmission"]==0,"official_archive")
    # Exercise exact contract and negative controls with a synthetic national parent;
    # retained page evidence is historical and cannot be called a fresh tariff.
    raw=json.dumps({"EVSEData":[{"OperatorID":op,"EVSEDataRecord":[{"EvseID":op+"*E1"}]} for op in WATCH.values()]}).encode()
    m={"source":URL,"runId":"fixture","sha256":sha(raw),"bytes":len(raw)}
    g={"nationalSha256":sha(raw),"scope":"national_projection_only"}
    d=verify_national(raw,m,g,"fixture")
    try:verify_national(raw,m,g,"wrong")
    except ValueError:pass
    else:raise ValueError("wrong_run_accepted")
    try:verify_national(raw+b" ",m,g,"fixture")
    except ValueError:pass
    else:raise ValueError("tamper_accepted")
    fixture=bind(raw,{"nationalSha256":d},pages)
    need(set(fixture)==set(WATCH) and all(not row["admitted"] for row in fixture.values()),"fixture_scope")
    head=git("rev-parse","HEAD").strip();new=candidate(base,head)
    (out/"v9-scheduled-swiss-evidence-reviewed.yml").write_text(new)
    write(out/"recurring-schedule-candidate.json",{"status":"PASS","sources":sorted(WATCH),"base":plan["base"],"checkout":head,"candidateSha256":sha(new.encode()),"newCronExpressions":0,"slot":SLOT,"weekdayUTC":"Wednesday","rawEvidenceOnly":True,"strictRenewalsQualified":0,"installed":False})
    for sid in WATCH:rows[sid].update(newExecution=True,nextRenewalReview={"status":"raw_evidence_candidate_pass","historicalFixtureOnly":True,"officialProofArtifact":q["artifactId"],"sameRunNationalRequired":True,"freshTariffProof":False,"strictRenewalQualified":False})
    for sid in ATLAS:
        prior=rows[sid]["postEbsReview"]
        need(prior["status"]=="atlas_provider_limit_deferred","atlas_prior_gate")
        rows[sid].update(nextRenewalReview={"status":"provider_limit_held","providerEvidenceArtifact":prior["artifactId"],"previousOutcome":prior["providerOutcome"],"retryLaunched":False,"lastGoodPreserved":True})
    rows[WAAT].update(nextRenewalReview={"status":"shared_map_scope_pending_no_duplicate_acquisition","priorExactProof":rows[WAAT]["exactWaatReview"]["artifactId"],"installedNarrowRoutePreserved":True,"runtimeParitySeparate":True,"supplierCalls":0})
    for sid,row in sorted(rows.items()):
        row.setdefault("nextRenewalReview",{"status":"prior_disposition_preserved"})
        write(out/"individual"/(sid.replace(":","_")+".json"),row)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":110,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":25,"active":17,"installed":110,"rawEvidenceCandidates":sorted(WATCH),"strictRenewalsQualified":0,"providerLimitHeld":sorted(ATLAS),"waat":WAAT,"supplierCalls":0,"publication":False})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    raise SystemExit(execute(a.out))

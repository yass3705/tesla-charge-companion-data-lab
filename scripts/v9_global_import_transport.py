#!/usr/bin/env python3
"""One operational batch: reusable scheduled import receipts, all open gates, country coverage.
No supplier calls, new tariff research, runtime admission, or deployment.
"""
import argparse,collections,concurrent.futures,json,os,re,subprocess,sys,tempfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID,sha,write,check_zip
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_electroverse_cycle_history import all_items
from scripts.v9_fixed_core_scheduled import WORKFLOW,restore
from scripts.v9_aggregate_scheduled_bindings import load_producer_specs
from scripts.v9_verified_renewal_inputs import verified_state
from v9_rebuild.orchestrator import artifact_digest,read_sources
PATH=".github/workflows/v9-scheduled.yml"
PREFIX="tcc-v9-collection-"
S={s["id"]:s for s in read_sources()}
SLUGS={s.replace(":","_"):s for s in S}
PARTIAL={"CH:ebs_closeout","CH:iwb_basel","CH:ail_emoti","CH:plenitude_closeout","FR:waat_monta_public"}
ATLAS={"CH:cci_move","CH:mmn_move","CH:soc_move","CH:cpi_finalization","CH:easy_closeouts"}
AGG={"FR:canonical","CH:swiss_bundle","CH:swiss_integration"}
ARCHIVE={"BE:final_gap_archive","GB:midhope_verified","FR:treated_reliability"}
OPTIONAL={"FR:electroverse_status"}
def git(*a):
    return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=300)
def fetch_workflow(head):
    need(re.fullmatch(r"[a-f0-9]{40}",head) is not None,"workflow_head")
    subprocess.run(["git","fetch","--no-tags","--filter=blob:none","--depth=1","origin",head],cwd=ROOT,check=True,capture_output=True,timeout=300)
    return git("show",head+":"+PATH)
def routes(body):
    w=yaml.load(body,Loader=yaml.BaseLoader)
    # A broken workflow envelope gives no trustworthy scope to isolate.
    need(isinstance(w,dict) and isinstance(w.get("jobs"),dict),"workflow_jobs")
    result={};unknown=[];quarantined=set()
    for job,j in w["jobs"].items():
        uploads=[s.get("with",{}).get("name","") for s in j.get("steps",[]) if s.get("uses","").startswith("actions/upload-artifact@")]
        uploads=[n for n in uploads if n.startswith(PREFIX)]
        if not uploads:continue
        checkouts=[s.get("with",{}) for s in j["steps"] if s.get("uses","").startswith("actions/checkout@")]
        # Keep the existing explicit REVE classification without admitting its archive.
        if (job=="reve" and uploads==[PREFIX+"ES_reve_stream"]
                and len(checkouts)==2
                and re.fullmatch(r"[a-f0-9]{40}",checkouts[0].get("ref",""))
                and checkouts[0]=={"ref":checkouts[0]["ref"],"persist-credentials":"false"}
                and checkouts[1]=={"ref":"$"+"{{ github.sha }}","path":"reve-recovery-control",
                                  "persist-credentials":"false"}):
            unknown.append({"job":job,"artifact":uploads[0],"reason":"unverified_reve_dual_checkout"})
            quarantined.add("ES:reve_stream")
            continue
        scoped=[]
        for n in uploads:
            if n==PREFIX+"$"+"{{ matrix.slug }}":
                matrix=j.get("strategy",{}).get("matrix",{}).get("include",[])
                if isinstance(matrix,str):
                    matrix=[v for block in re.findall(r"'\s*(\[\{.*?\}\])\s*'",matrix) for v in json.loads(block)]
                # If artifact ownership cannot be enumerated, do not attest other
                # artifacts: an unknown producer might have used their name.
                need(isinstance(matrix,list) and matrix and all(isinstance(v,dict) and
                     isinstance(v.get("source"),str) and v.get("slug")==v["source"].replace(":","_")
                     for v in matrix),"matrix_upload_scope")
                scoped.extend((v["source"],v) for v in matrix)
            elif n[len(PREFIX):] in SLUGS:scoped.append((SLUGS[n[len(PREFIX):]],{}))
            elif "$"+"{{" in n:
                raise ValueError("unscoped_collection_upload")
            else:unknown.append({"job":job,"artifact":n})
        local={}
        for sid,v in scoped:
            if sid not in S:unknown.append({"job":job,"source":sid});continue
            try:
                need(len(checkouts)==1,"one_producer_checkout")
                pin=checkouts[0].get("ref","")
                if re.fullmatch(r"[a-f0-9]{40}",pin):ref=pin
                elif pin=="$"+"{{ matrix.ref }}":ref=v.get("ref","")
                else:
                    m=re.fullmatch(r"\$\{\{ matrix\.ref \|\| '([a-f0-9]{40})' \}\}",pin)
                    need(m is not None,"matrix_checkout")
                    ref=v.get("ref",m.group(1))
                need(isinstance(ref,str) and re.fullmatch(r"[a-f0-9]{40}",ref) is not None,"producer_checkout")
                k=(sid,job);need(k not in local,"duplicate_producer")
                local[k]={"source":sid,"job":job,"ref":ref,"matrix":bool(v),"artifact":PREFIX+sid.replace(":","_")}
            except ValueError as exc:
                quarantined.add(sid)
                unknown.append({"job":job,"source":sid,"artifact":PREFIX+sid.replace(":","_"),
                                "reason":"invalid_producer_route","detail":str(exc)})
        result.update(local)
    # Source-level quarantine also suppresses any competing route for its
    # artifact slug, because GitHub's archive metadata does not name its job.
    return {k:v for k,v in result.items() if k[0] not in quarantined},unknown
def eligible_run(run):
    common=run["workflow_id"]==WORKFLOW and run["head_branch"]=="main" and run["event"]=="schedule" and run["repository"]["id"]==REPO_ID and run["run_attempt"]==1 and run["path"]==PATH
    same_run=(run["status"]=="in_progress" and os.environ.get("GITHUB_EVENT_NAME")=="schedule" and os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and str(run["id"])==os.environ.get("GITHUB_RUN_ID") and run["head_sha"]==os.environ.get("GITHUB_SHA"))
    return common and (run["status"]=="completed" or same_run)
def matches(j,r):
    n=j["name"];sid=r["source"];job=r["job"]
    return n==job if not r["matrix"] else n==job+" ("+sid+")" or n.startswith(job+" ("+sid+",")
def origin(run,j,a,r):
    o=a["workflow_run"]
    need(eligible_run(run) and j["status"]=="completed" and j["conclusion"]=="success" and j["run_id"]==run["id"] and j["head_sha"]==run["head_sha"] and matches(j,r),"producer_job")
    need(a["name"]==r["artifact"] and not a["expired"] and o["id"]==run["id"] and o["head_sha"]==run["head_sha"] and o["head_branch"]=="main" and o["repository_id"]==REPO_ID and re.fullmatch(r"sha256:[a-f0-9]{64}",a["digest"]) is not None,"producer_artifact")
def admission_proof(run,j,arts):
    hits=[a for a in arts if a["name"]=="tcc-v9-electroverse-admission-proof" and not a["expired"]]
    need(len(hits)==1,"electroverse_admission_proof")
    a=hits[0]
    with archive(run["id"],run["head_sha"],a["id"],a["digest"].split(":",1)[1],a["size_in_bytes"]) as z:
        need(set(z.namelist())=={"result/admission.json","provenance.json"},"admission_entries")
        q=json.loads(z.read("result/admission.json"));p=json.loads(z.read("provenance.json"))
    need(q["publication"] is False and p["publication"] is False and p["producerRunId"]==run["id"] and p["producerHeadSha"]==run["head_sha"] and p["rows"]==q["rows"],"admission_scope")
    return q["rows"],a["id"]
def prepare(run_id,base,out,*,expected_ids=None):
    out.mkdir(parents=True,exist_ok=False)
    run=gh("actions/runs/"+str(run_id));need(eligible_run(run),"scheduled_run_only")
    current=fetch_workflow(base)
    older=current if base==run["head_sha"] else fetch_workflow(run["head_sha"])
    cur,unmapped=routes(current);past,_=routes(older)
    jobs=all_items(gh,f"actions/runs/{run_id}/jobs?per_page=100","jobs")
    arts=all_items(gh,f"actions/runs/{run_id}/artifacts?per_page=100","artifacts")
    collections=[a for a in arts if a["name"].startswith(PREFIX)]
    if expected_ids is not None:need({a["id"] for a in collections}==set(expected_ids),"expected_collection_scope")
    candidates=[];reports={}
    for a in collections:
        sid=SLUGS.get(a["name"][len(PREFIX):])
        key=sid or a["name"]
        try:
            need(sid is not None and sum(x["name"]==a["name"] for x in collections)==1,"collection_identity")
            choices=[(r,j) for (s,k),r in past.items() if s==sid for j in jobs if matches(j,r) and j["conclusion"]=="success"]
            need(len(choices)==1,"unique_successful_producer")
            r,j=choices[0];need(cur.get((sid,r["job"]))==r,"producer_route_changed")
            origin(run,j,a,r);candidates.append((sid,r,j,a))
        except Exception as e:reports[key]={"status":"blocked","artifactId":a["id"],**err(e)}
    refs=collections_module(candidates)
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);producer={};failures={}
        for ref,ids in refs.items():
            try:producer.update(load_producer_specs(root,ref,ids))
            except Exception as e:
                for sid in ids:failures[sid]=err(e)
        for sid,r,j,a in candidates:
            try:
                need(sid not in failures,"producer_registry_unavailable")
                spec=producer[sid]
                if sid=="FR:atlante_fr_it" and r["job"]=="atlante-unified-renewal":
                    spec=dict(spec,output_file="data/national/atlante_direct_fr_it.json.gz")
                raw=gh("actions/artifacts/"+str(a["id"])+"/zip",binary=True)
                def get(path,**kw):
                    need(path=="actions/artifacts/"+str(a["id"])+"/zip" and kw.get("binary") is True,"single_archive")
                    return raw
                folder=root/("collection-"+sid.replace(":","_"))
                q=restore((run,j,a),folder,spec,get=get);state=verified_state(folder,spec)
                digest,files=artifact_digest(state);need(q["artifactSetSha256"]==digest,"artifact_set")
                m=json.loads((folder/"manifest.json").read_bytes());row=m["sources"][0]
                proof=None
                if r["job"]=="electroverse-admission":
                    rows,proof=admission_proof(run,j,arts)
                    need(rows[sid]["status"]=="ok" and rows[sid]["artifactSetSha256"]==digest,"electroverse_set")
                subprocess.run([sys.executable,str(ROOT/"scripts/public_safety_check.py"),str(folder)],check=True,capture_output=True,timeout=180)
                receipt={"sourceId":sid,"runId":run_id,"jobId":j["id"],"headSha":run["head_sha"],"runHeadSha":run["head_sha"],"producerCheckoutSha":r["ref"],"artifactId":a["id"],"artifactZipSha256":a["digest"].split(":",1)[1],"artifactZipBytes":len(raw),"artifactSetSha256":digest,"manifestSha256":row["manifest_sha256"],"files":files,"jobConclusion":"success","technicalValidation":"PASS","acquisitionKind":"scheduled_source_execution","producerJobName":j["name"],"jobCompletedAt":j.get("completed_at"),"admissionProofArtifactId":proof,"publication":False,"runtimeAdmission":False}
                write(out/"receipts"/(sid.replace(":","_")+".json"),receipt)
                reports[sid]={"status":"verified_import_input","receipt":receipt,"originalArtifactRetained":True,"normalizationPending":True}
            except Exception as e:reports[sid]={"status":"blocked","artifactId":a["id"],**failures.get(sid,err(e))}
    q={"runId":run_id,"sourceHead":run["head_sha"],"reviewedMain":base,"rows":reports,"registeredProducerRoutes":len(cur),"unmappedProducerDefinitions":unmapped,"nonCollectionArtifacts":[a["name"] for a in arts if not a["name"].startswith(PREFIX)],"supplierCalls":0,"publication":False,"runtimeAdmission":False}
    write(out/"result.json",q);return q
def collections_module(candidates):
    refs=collections.defaultdict(set)
    for sid,r,_,_ in candidates:refs[r["ref"]].add(sid)
    return refs
def workflow_candidate(head):
    def ex(s):return "$"+"{{ "+s+" }}"
    lines=["name: V9 verified import-input preparation","on:","  workflow_run:","    workflows: ['V9 scheduled collections']","    types: [completed]","    branches: [main]","permissions:","  contents: read","  actions: read","concurrency:","  group: v9-import-input-"+ex("github.event.workflow_run.id"),"  cancel-in-progress: false","jobs:","  prepare:",
    "    if: github.repository == 'yass3705/tesla-charge-companion-data-lab' && github.event.workflow_run.event == 'schedule' && github.event.workflow_run.head_branch == 'main' && github.event.workflow_run.head_repository.full_name == github.repository",
    "    runs-on: ubuntu-24.04","    timeout-minutes: 90","    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false","      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'","      - run: python -m pip install --disable-pip-version-check -q PyYAML defusedxml==0.7.1",
    "      - name: Prepare verified inputs only","        env:","          GH_TOKEN: "+ex("github.token"),"          PRODUCER_RUN: "+ex("github.event.workflow_run.id"),
    '        run: python scripts/v9_global_import_transport.py --run "$PRODUCER_RUN" --out "$RUNNER_TEMP/inputs"',
    "      - name: Verify safe receipts",'        run: python scripts/public_safety_check.py "$RUNNER_TEMP/inputs"',
    "      - uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-prepared-import-inputs","          path: "+ex("runner.temp")+"/inputs","          if-no-files-found: error","          retention-days: 30"]
    data="\n".join(lines)+"\n";w=yaml.load(data,Loader=yaml.BaseLoader)
    need(w["on"]=={"workflow_run":{"workflows":["V9 scheduled collections"],"types":["completed"],"branches":["main"]}} and w["permissions"]=={"contents":"read","actions":"read"},"event_only_workflow")
    return data
def residual_ledger(rows,imports):
    groups=PARTIAL|ATLAS|AGG|ARCHIVE|OPTIONAL
    need(groups=={s for s,r in rows.items() if r["status"]!="preserved_disposition"} and len(groups)==17,"all_open_scope")
    result={};new={}
    for q in imports:
        for sid,v in q.get("rows",{}).items():
            if v.get("status")=="verified_import_input":new[sid]=v["receipt"]
    for sid in sorted(groups):
        r=rows[sid];v={"source":sid,"previousGate":r["operationalReview"]["priorGate"],"strictRenewalClosed":False,"lastGoodPreserved":True}
        if sid in PARTIAL:v.update(status="partial_evidence_installed_awaiting_actual_scheduled_generation",noExtraSupplierCalls=True)
        elif sid in ATLAS:v.update(status="provider_limit_held",retryLaunched=False,providerEvidence=r["nextRenewalReview"])
        elif sid in ARCHIVE:v.update(status="archive_or_post_import_audit_proposed",cadenceNotRequiredForArchivedEvidence=True,policyApprovalPending=True)
        elif sid in OPTIONAL:v.update(status="optional_status_quota_deferred",supplierCalls=0,blocking=False)
        elif sid=="CH:swiss_integration":v.update(status="await_complete_swiss_bundle_generation",parent="CH:swiss_bundle")
        else:
            p=r["scheduledBindingReview"]["paths"];delta={}
            for path,prior in sorted(p.items()):
                owners=prior["configuredOwners"]
                if len(owners)!=1 or owners[0] not in new:continue
                rec=new[owners[0]];hit=[f for f in rec["files"] if f["path"]==path]
                if len(hit)==1:delta[path]={"source":owners[0],"artifactId":rec["artifactId"],"artifactSetSha256":rec["artifactSetSha256"],"fileSha256":hit[0]["sha256"],"runId":rec["runId"]}
            v.update(status="explicit_input_binding_incomplete",requiredPaths=len(p),previouslyVerified=r["scheduledBindingReview"]["verifiedPaths"],newExactPathBindings=delta,manualPolicyRequired=sid=="FR:canonical",sameNationalGenerationRequired=sid=="CH:swiss_bundle",fallbackApproved=False)
        result[sid]=v
    return result
def multicountry():
    d=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
    one=json.loads((d/"g2-operator-unification-46281400961.json").read_bytes())
    two=json.loads((d/"g2-operator-unification-46282068906.json").read_bytes())
    names={"atlante_direct_fr_it.json.gz":"Atlante","ionity_direct_multicountry.json.gz":"IONITY","fastned_direct_multicountry.json.gz":"Fastned"}
    rows={}
    for doc in (one,two):
        need(doc["publication"] is False and doc["runtimeAdmission"] is False,"prior_multicountry_scope")
        for f in doc["files"]:
            path=f.get("path",f.get("file"))
            if path not in names and "operator" not in f:continue
            name=f.get("operator",names.get(path))
            rows[name]={"operator":name,"existingCountries":sorted(f["countries"]),"candidateArtifactId":doc["artifactId"],"candidateRunId":doc["runId"],"candidatePath":path,"candidateSha256":f["sha256"],"preservePrevious":True,"freshAcquisition":False}
    need(set(rows)=={"Atlante","IONITY","Fastned","Allego","Plenitude","Lidl"},"existing_groups")
    for name,countries in {"Plenitude":["IT"],"Lidl":["BE","NL","DE","LU"]}.items():
        row=rows[name];missing=[]
        for c in countries:
            available=[s for s in S if s.startswith(c+":") and name.lower() in s.lower() and S[s].get("evidence")]
            missing.append({"country":c,"registeredCountrySpecificSources":available,"status":"exact_country_input_review_needed" if available else "no_registered_country_specific_tariff_source","withinV9NineCountries":c!="LU"})
        row["requestedCountryExtensions"]=missing
    rows["AVIA"]={"operator":"AVIA","status":"separate_fr_ch_user_decision","doNotMerge":True}
    rows["Shell"]={"operator":"Shell","status":"separate_scope_preserved","doNotMerge":True}
    return {"groups":rows,"noHistoricRepackaging":True,"noNewTariffSearch":True,"publication":False}
def audit(out,plan,git_fn):
    a=plan["allRemainingOperationalBatch"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rr=old["rows"]
        need(old["installed"]==110 and old["rawEvidenceRoutesInstalled"]==4 and old["publication"] is False and len(rr)==25,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rr),"prior_rows")
        ca=json.loads(z.read("recurring-schedule-candidate.json"));previous=z.read("v9-scheduled-waat-reviewed.yml")
        need(ca["status"]=="PASS" and ca["partialEvidenceOnly"] is True and ca["strictRenewalsQualified"]==0 and sha(previous)==ca["candidateSha256"],"waat_candidate")
    base=plan["base"];body=git_fn("show",base+":"+PATH)
    need(body.encode()==previous,"exact_installed_workflow")
    rows={r["source"]:dict(r,newExecution=False) for r in rr}
    tasks=a["newScheduledRuns"];results=[]
    # Distinct producer runs and the country coverage work are one batch. Per-source
    # errors are retained; one failed input cannot hide another result.
    # Worktree creation is serialized inside each run; run roots differ.
    for t in tasks:
        try:q=prepare(t["runId"],base,out/"import-inputs"/str(t["runId"]),expected_ids=t["collectionArtifacts"])
        except Exception as e:q={"runId":t["runId"],"status":"blocked",**err(e)}
        results.append(q)
    ledger=residual_ledger(rows,results)
    groups=multicountry()
    write(out/"global-operational-ledger.json",{"rows":ledger,"strictOpen":17,"partialInstalled":5,"priorInstalled":110,"preservedDispositions":8,"publication":False})
    write(out/"multicountry-coverage.json",groups)
    ref=git_fn("rev-parse","HEAD").strip();candidate=workflow_candidate(ref)
    (out/"v9-import-inputs-workflow-candidate.yml").write_text(candidate)
    verified=[s for q in results for s,v in q.get("rows",{}).items() if v["status"]=="verified_import_input"]
    expected={"MA:evgo","FR:electroverse_daily","FR:electroverse_overlay"}
    ca={"status":"PASS" if set(verified)==expected else "partial_or_blocked","sourcesVerified":sorted(verified),"expectedSources":sorted(expected),"candidateSha256":sha(candidate.encode()),"checkout":ref,"newCronExpressions":0,"eventBased":True,"inputPreparationOnly":True,"productionImportOrRuntimeAdmission":False,"installed":False}
    write(out/"automatic-import-input-candidate.json",ca)
    for sid,r in sorted(rows.items()):
        r["globalOperationalBatch"]=ledger.get(sid,{"status":"preserved_disposition"})
        write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":110,"rawEvidenceRoutesInstalled":5,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"],"importInputCandidate":ca})
    write(out/"summary.json",{"accounted":25,"active":17,"installed":110,"rawEvidenceRoutesInstalled":5,"verifiedNewImportInputs":verified,"importRuns":results,"multicountryGroups":list(groups["groups"]),"automaticImportInputCandidate":ca,"supplierCalls":0,"publication":False})
def main():
    p=argparse.ArgumentParser();p.add_argument("--run",type=int,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    need(os.environ.get("GITHUB_EVENT_NAME")=="workflow_run" and os.environ.get("GITHUB_REF")=="refs/heads/main","event_main_only")
    run=gh("actions/runs/"+str(a.run));need(eligible_run(run),"scheduled_run_only")
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    need(event["workflow_run"]["id"]==a.run and event["workflow_run"]["head_sha"]==run["head_sha"],"trigger_identity")
    base=gh("git/ref/heads/main")["object"]["sha"]
    prepare(a.run,base,a.out)
if __name__=="__main__":main()

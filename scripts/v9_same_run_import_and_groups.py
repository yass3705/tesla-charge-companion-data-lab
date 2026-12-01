#!/usr/bin/env python3
"""Read-only same-run input preparation and exact operator package candidates."""
import argparse,copy,gzip,json,os,re,sys
from pathlib import Path
from unittest.mock import patch
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID,sha,write,check_zip
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts import v9_global_import_transport as t
from scripts.atlante.extract_atlante import validate_unified
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
BASES=["g2-operator-unification-46281400961.json","g2-operator-unification-46282068906.json"]
UPDATES={
    "Allego":("official_rules","FR:allego_official","data/operator_direct/allego_official_france.json"),
    "Plenitude":("official_rules","FR:plenitude_official","data/operator_direct/plenitude_official_france.json"),
    "Lidl":("lidl_plus_official_rules","FR:lidl_plus_official","data/operator_direct/lidl_plus_france.json"),
}
NAMES={"atlante_direct_fr_it.json.gz":"Atlante","ionity_direct_multicountry.json.gz":"IONITY","fastned_direct_multicountry.json.gz":"Fastned"}
def same_run_candidate(body,head):
    old=yaml.load(body,Loader=yaml.BaseLoader)
    deps=list(old["jobs"])
    need("prepare-import-inputs" not in deps and len(deps)>10,"existing_jobs")
    def ex(s):return "$"+"{{ "+s+" }}"
    lines=["","  prepare-import-inputs:",
        "    needs: ["+", ".join(deps)+"]",
        "    if: always() && !cancelled() && github.repository == 'yass3705/tesla-charge-companion-data-lab' && github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.run_attempt == 1",
        "    runs-on: ubuntu-24.04","    timeout-minutes: 90","    permissions:","      contents: read","      actions: read","    steps:",
        "      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false",
        "      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'",
        "      - run: python -m pip install --disable-pip-version-check -q PyYAML defusedxml==0.7.1",
        "      - name: Prepare verified inputs from completed jobs in this run","        env:","          GH_TOKEN: "+ex("github.token"),
        '        run: python scripts/v9_same_run_import_and_groups.py --out "$RUNNER_TEMP/inputs"',
        "      - name: Verify safe receipts",'        run: python scripts/public_safety_check.py "$RUNNER_TEMP/inputs"',
        "      - uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
        "          name: tcc-v9-prepared-import-inputs","          path: "+ex("runner.temp")+"/inputs","          if-no-files-found: error","          retention-days: 30"]
    new=body.rstrip()+"\n"+"\n".join(lines)+"\n"
    doc=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in doc.items() if k!="jobs"} and set(doc["jobs"])==set(deps)|{"prepare-import-inputs"} and all(doc["jobs"][k]==v for k,v in old["jobs"].items()),"old_workflow_unchanged")
    need(doc["jobs"]["prepare-import-inputs"]["needs"]==deps and "workflow_run" not in doc["on"] and doc["jobs"]["prepare-import-inputs"]["permissions"]=={"contents":"read","actions":"read"},"no_chained_workflow")
    return new
def fixture():
    # The containing workflow cannot be completed yet; only current scheduled run
    # identity can relax that status, and each actual producer job must be completed.
    head="a"*40;rid=17
    r={"id":rid,"workflow_id":t.WORKFLOW,"head_branch":"main","event":"schedule","repository":{"id":REPO_ID},"run_attempt":1,"status":"in_progress","path":t.PATH,"head_sha":head}
    route={"source":"MA:evgo","job":"global-qualified-renewal","matrix":True,"artifact":"tcc-v9-collection-MA_evgo"}
    job={"id":18,"name":"global-qualified-renewal (MA:evgo, fixture)","status":"completed","conclusion":"success","run_id":rid,"head_sha":head}
    a={"name":route["artifact"],"expired":False,"digest":"sha256:"+"b"*64,"workflow_run":{"id":rid,"head_sha":head,"head_branch":"main","repository_id":REPO_ID}}
    env={"GITHUB_EVENT_NAME":"schedule","GITHUB_REF":"refs/heads/main","GITHUB_RUN_ATTEMPT":"1","GITHUB_RUN_ID":str(rid),"GITHUB_SHA":head}
    with patch.dict(os.environ,env,clear=True):
        need(t.eligible_run(r),"same_run_allowed");t.origin(r,job,a,route)
        for obj in [dict(r,id=19),dict(r,head_sha="b"*40),dict(r,event="push"),dict(r,run_attempt=2),dict(r,head_branch="other")]:need(not t.eligible_run(obj),"wrong_run_rejected")
        for bad in [dict(job,status="in_progress"),dict(job,conclusion="failure"),dict(job,run_id=19)]:
            try:t.origin(r,bad,a,route)
            except ValueError:pass
            else:raise ValueError("unverified_parent_accepted")
    need(t.eligible_run(dict(r,status="completed")),"completed_history_retained")
    return {"sameRunAllowed":True,"unrelatedRunRejected":True,"unfinishedOrFailedParentRejected":True,"completedRunCompatible":True,"fixtureOnly":True}
def verified_component(path,v):
    # Reuse the previously verified exact path binding; no second supplier acquisition.
    need(v["status"]=="verified_scheduled_binding" and v["configuredOwners"]==[v["source"]],"verified_binding")
    a=gh("actions/artifacts/"+str(v["artifactId"]));o=a["workflow_run"]
    need(a["name"]==t.PREFIX+v["source"].replace(":","_") and o["head_branch"]=="main" and o["repository_id"]==REPO_ID and o["id"]==v["runId"] and o["head_sha"]==v["scheduledWorkflowHeadSha"],"component_origin")
    j=gh("actions/jobs/"+str(v["jobId"]))
    need(j["run_id"]==v["runId"] and j["head_sha"]==o["head_sha"] and j["status"]=="completed" and j["conclusion"]=="success","component_job")
    with archive(v["runId"],o["head_sha"],a["id"],a["digest"].split(":",1)[1],a["size_in_bytes"]) as z:
        m=json.loads(z.read("manifest.json"));row,=m["sources"]
        need(m["status"]=="complete" and row["source"]==v["source"] and row["status"]=="ok" and row["artifact_set_sha256"]==v["artifactSetSha256"],"component_manifest")
        f=[x for x in row["files"] if x["path"]==path];need(len(f)==1 and f[0]["bytes"]==v["bytes"] and f[0]["sha256"]==v["sha256"],"component_file")
        b=z.read("objects/"+v["source"].replace(":","_")+"/"+v["artifactSetSha256"]+"/"+path)
        need(len(b)==v["bytes"] and sha(b)==v["sha256"],"component_digest")
    return json.loads(b),{"sourceId":v["source"],"sourceRun":v["runId"],"sourceArtifact":v["artifactId"],"originalFileSha256":v["sha256"],"originalPath":path,"producerCompletedAt":v["producerCompletedAt"],"producerCheckoutSha":v["producerCheckoutSha"],"sourceArtifactSetSha256":v["artifactSetSha256"],"latestGenerationProved":False}
def groups(out,ledger):
    out.mkdir();result={}
    for name in BASES:
        d=json.loads((D/name).read_bytes())
        need(d["publication"] is False and d["runtimeAdmission"] is False,"archive_scope")
        with archive(d["runId"],d["headSha"],d["artifactId"],d["artifactZipSha256"],d["artifactZipBytes"]) as z:
            for f in d["files"]:
                file=f.get("path",f.get("file"))
                if file not in NAMES and "operator" not in f:continue
                op=f.get("operator",NAMES.get(file));raw=z.read(file)
                need(len(raw)==f["bytes"] and sha(raw)==f["sha256"],"baseline_file_integrity")
                data=json.loads(gzip.decompress(raw));need(data["operator"]==op,"operator_identity")
                if op=="Atlante":validate_unified(data);countries=sorted(data["countries"])
                else:countries=sorted(data.get("countryComponents",data.get("countryPayloads",{})))
                need(countries==sorted(f["countries"]),"country_scope")
                row={"operator":op,"file":file,"countries":countries,"baselineArtifactId":d["artifactId"],"baselineFileSha256":f["sha256"],"status":"existing_candidate_retained","fullRenewal":False,"published":False}
                if op in UPDATES:
                    role,sid,path=UPDATES[op]
                    try:
                        v=ledger[path];need(v["source"]==sid,"explicit_component_owner")
                        before=copy.deepcopy(data);old=before["provenanceByCountry"]["FR"][role]
                        need(old["sourceId"]==sid and old["originalPath"]==path and old["sourceRun"]<v["runId"],"component_lineage")
                        doc,proof=verified_component(path,v)
                        prev=before["countryComponents"]["FR"][role]
                        for k in ("dataset","operator","provider","country","countryCode","schemaVersion"):
                            if k in prev:need(doc.get(k)==prev[k],"component_identity_or_schema")
                        data["countryComponents"]["FR"][role]=doc
                        data["provenanceByCountry"]["FR"][role]=proof
                        restored=copy.deepcopy(data);restored["countryComponents"]["FR"][role]=prev;restored["provenanceByCountry"]["FR"][role]=old
                        need(restored==before,"other_components_preserved")
                        candidate=gzip.compress((json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode(),mtime=0)
                        need(json.loads(gzip.decompress(candidate))==data,"package_roundtrip")
                        raw=candidate;row.update(status="partial_component_refresh_candidate",updatedComponent={"country":"FR","role":role,**proof},otherComponentsUnchanged=True)
                    except Exception as e:row.update(status="component_refresh_blocked_baseline_retained",**err(e))
                (out/file).write_bytes(raw);row.update(sha256=sha(raw),bytes=len(raw));result[op]=row
    need(set(result)=={"Atlante","IONITY","Fastned","Allego","Lidl","Plenitude"},"six_groups")
    return result
def audit(out,plan,git):
    a=plan["sameRunImportAndGroups"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rr=old["rows"]
        need(old["installed"]==110 and old["rawEvidenceRoutesInstalled"]==5 and len(rr)==25 and old["publication"] is False,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rr),"prior_rows")
        ca=json.loads(z.read("automatic-import-input-candidate.json"));need(ca["status"]=="PASS" and ca["inputPreparationOnly"] is True,"previous_transport")
        receipts={s:json.loads(z.read("import-inputs/"+str(r)+"/receipts/"+s.replace(":","_")+".json")) for s,r in (("MA:evgo",46634426193),("FR:electroverse_daily",46634617711),("FR:electroverse_overlay",46634617711))}
        coverage=json.loads(z.read("multicountry-coverage.json"));residual=json.loads(z.read("global-operational-ledger.json"))
    rows={r["source"]:dict(r,newExecution=False) for r in rr}
    need(len(residual["rows"])==17 and all(r["technicalValidation"]=="PASS" for r in receipts.values()),"retained_results")
    body=git("show",plan["base"]+":"+t.PATH);head=git("rev-parse","HEAD").strip()
    need("v9-import-inputs.yml" not in git("ls-tree","-r","--name-only",plan["base"]),"no_separate_trigger")
    q=fixture();candidate=same_run_candidate(body,head)
    (out/"v9-scheduled-import-reviewed.yml").write_text(candidate)
    cap={"status":"PASS","candidateSha256":sha(candidate.encode()),"checkout":head,"newCronExpressions":0,"sameRunOnly":True,"workflowRunChain":False,"inputPreparationOnly":True,"firstScheduledExecutionPending":True,"fixture":q,"previousRealInputs":sorted(receipts),"productionImportOrRuntimeAdmission":False}
    write(out/"automatic-import-input-candidate.json",cap)
    pack=groups(out/"operator-files",rows["FR:canonical"]["scheduledBindingReview"]["paths"])
    write(out/"operator-packages.json",{"groups":pack,"requestedCountryCoverage":coverage,"supplierCalls":0,"publication":False,"runtimeAdmission":False,"noLastGoodOverwrite":True})
    write(out/"global-operational-ledger.json",residual)
    for sid,row in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),row)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":110,"rawEvidenceRoutesInstalled":5,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"],"importInputCandidate":cap})
    write(out/"summary.json",{"accounted":25,"active":17,"installed":110,"rawEvidenceRoutesInstalled":5,"sameRunCandidate":cap,"operatorPackages":{k:v["status"] for k,v in pack.items()},"supplierCalls":0,"publication":False})
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    need(os.environ.get("GITHUB_EVENT_NAME")=="schedule" and os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","scheduled_main_only")
    need(not a.out.exists() and not a.out.resolve().is_relative_to(ROOT),"isolated_output")
    rid=int(os.environ["GITHUB_RUN_ID"]);head=os.environ["GITHUB_SHA"]
    run=gh("actions/runs/"+str(rid));need(t.eligible_run(run) and run["id"]==rid and run["head_sha"]==head,"exact_current_run")
    t.prepare(rid,head,a.out)
if __name__=="__main__":main()

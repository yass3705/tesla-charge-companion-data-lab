#!/usr/bin/env python3
"""Qualify existing canonical export/import contracts from sealed Data Lab objects.
No new tariff semantics, no checkout fallback, no production mutation or admission.
A canonical candidate is not a ranking-ready runtime source.
"""
import argparse,base64,gzip,hashlib,importlib.util,json,os,subprocess,tempfile
from pathlib import Path
from unittest.mock import patch
import yaml
from scripts.v9_global_closure import gh,sha,write,REPO_ID,safe_path
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_g2_finish_chat import open_pin,prepared,stage_path
from scripts.v9_g2_recurring_derived import unpack_state,verify_state,get_raw,pin_for,STATE_ART,PREP_ART
from scripts.v9_global_import_transport import eligible_run
from scripts.v9_electroverse_cycle_history import all_items
from scripts.v9_global_next_residual import signed
from scripts.v9_global_parent_chains import err
from scripts import build_v9_canonical_batch as batch
from v9_rebuild.canonical_registry import BY_SOURCE
from v9_rebuild.canonical import validate
from v9_rebuild.snapshot import prepare,verify
from v9_rebuild.orchestrator import read_sources
ROOT=Path(__file__).resolve().parents[1]
PLAN=ROOT/"docs/v9-rebuild/evidence/renewal-20261128/global-electroverse-cycle-20261130.json"
PROD="9ac2f6b82398d04bf7bc82381064d46341664576"
PROD_BLOB="aea82e7b4029a112d4d3b784dec85478696c71b4"
JOB="import-canonical-candidates"
OWNERS={
 "FR:bump_direct_exact":"FR:bump_tariffs","DE:bnetza_afir_archive":None,
 "MA:evgo":"MA:evgo","ES:reve_static":"ES:reve_national",
 "GB:allego_pcpr_direct":"GB:allego_uk_pcpr","GB:blink_pcpr_direct":"GB:blink_pcpr",
 "GB:source_ev_pcpr_direct":"GB:source_ev_pcpr","GB:eco_movement_pcpr_raw":"GB:eco_movement_pcpr",
 "GB:gridserve_pcpr_direct":"GB:gridserve_pcpr","GB:ubitricity_pcpr_direct":"GB:ubitricity_pcpr",
 "BE:nap_static":"BE:nap","BE:powerdot_direct":"FR:powerdot_official",
 "CH:swiss_integration":"CH:swiss_integration","DE:ionity_direct":"FR:ionity_direct_family",
 "FR:belib_stations":"FR:belib","FR:atlante_direct":"FR:atlante_fr_it","FR:allego_direct":"FR:allego_stations",
 "FR:driveco_evse_tariffs":"FR:driveco_evse","FR:irve_static":"FR:irve_national",
 "FR:izivia_fast_map":"FR:izivia_fast","FR:ionity_direct":"FR:ionity_direct_family",
 "FR:ozecar_monta":"FR:ozecar","FR:powerdot_direct":"FR:powerdot_official",
 "FR:zephyre_epowerdirect_exact":"FR:zephyre","GB:connected_kerb_midhope_verified":"GB:midhope_verified",
 "GB:ionity_direct":"FR:ionity_direct_family","IT:atlante_direct":"FR:atlante_fr_it",
 "IT:ionity_direct":"FR:ionity_direct_family","NL:dotnl_static":"NL:dotnl"}
def git_blob(b):return hashlib.sha1(("blob "+str(len(b))+"\0").encode()+b).hexdigest()
def importer(folder):
    raw=subprocess.check_output(["gh","api","repos/yass3705/tesla-charge-companion-production/contents/scripts/import_v9_bundle.py?ref="+PROD],timeout=180)
    m=json.loads(raw);need(m["sha"]==PROD_BLOB and m["encoding"]=="base64","production_importer_pin")
    b=base64.b64decode(m["content"]);need(git_blob(b)==PROD_BLOB,"production_importer_blob")
    p=folder/"production_import.py";p.write_bytes(b)
    spec=importlib.util.spec_from_file_location("verified_production_import",p);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
def seed_state(pin,out):
    with open_pin(pin) as z:
        prefix="" if "state-manifest.json" in z.namelist() else "bootstrap/"
        m=unpack_state(z,out)
        q=json.loads(z.read(prefix+"result.json"));need(q["stateValid"] and q["publication"] is False and q["runtimeAdmission"] is False,"derived_candidate_result")
        for sid in ("FR:canonical","CH:swiss_bundle","CH:swiss_integration"):
            c=q["results"][sid]["candidate"];b=z.read(prefix+"candidates/"+c["file"])
            need(len(b)==c["bytes"] and sha(b)==c["sha256"] and sha(gzip.decompress(b))==c["uncompressedSha256"],"derived_candidate_hash")
            stage_path(out/"candidates",c["file"],b)
        need(q["results"]["CH:swiss_integration"]["bundleSha256"]==q["results"]["CH:swiss_bundle"]["candidate"]["uncompressedSha256"],"exact_bundle_lineage")
    return m,q
def required(route):
    return {p for p in (route.archive,route.manifest,route.tariff_archive,route.compiled_offers_archive) if p}
def exact_receipt_files(q,paths,root):
    f={v["path"]:v for v in q["files"]};need(paths<=set(f),"receipt_missing_exact_path")
    for p in sorted(paths):
        b,_=get_raw(p,q,f[p]);stage_path(root,p,b)
    return {"selection":"verified_scheduled_receipt","source":q["sourceId"],"runId":q["runId"],"artifactId":q["artifactId"],"artifactSetSha256":q["artifactSetSha256"],"freshnessNotAsserted":True}
def prior_irve(plan):
    p=ROOT/"docs/v9-rebuild/evidence/renewal-20261128/g2-scheduled-import-inputs-46725337992.json";doc=json.loads(p.read_bytes());q=doc["verifiedInputs"]["FR:irve_national"]
    r=gh("actions/runs/"+str(q["runId"]));j=gh("actions/jobs/"+str(q["jobId"]))
    need(r["head_sha"]==doc["headSha"] and r["event"]=="schedule" and j["run_id"]==r["id"] and j["head_sha"]==r["head_sha"] and j["conclusion"]=="success","irve_verified_job")
    with archive(r["id"],r["head_sha"],q["artifactId"],q["artifactZipSha256"],q["artifactZipBytes"]) as z:
        m=json.loads(z.read("manifest.json"));row,=m["sources"]
        need(m["status"]=="complete" and row["source"]=="FR:irve_national" and row["status"]=="ok" and row["artifact_set_sha256"]==q["artifactSetSha256"] and row["manifest_sha256"]==q["manifestSha256"],"irve_exact_manifest")
        f=row["files"];need(len(f)==q["fileCount"],"irve_scope")
    return dict(q,files=f,runHeadSha=r["head_sha"],publication=False,runtimeAdmission=False)
def make_input(sid,route,state,derived,receipts,root,archive_cache,allow_archive):
    root.mkdir();owner=OWNERS[sid];paths=required(route)
    if sid=="CH:swiss_integration":
        c=derived["results"][sid]["candidate"];b=gzip.decompress((state/"candidates"/c["file"]).read_bytes())
        need(sha(b)==c["uncompressedSha256"],"swiss_candidate_sha")
        stage_path(root,route.archive,b)
        return {"selection":"verified_derived_candidate","source":owner,"sha256":sha(b),"freshnessNotAsserted":True}
    if sid=="FR:driveco_evse_tariffs":
        p=route.archive;sel=json.loads((state/"state/fr-selection.json").read_bytes())[p];b=(state/"state/fr"/p).read_bytes()
        need(sel["source"]==owner and sha(b)==sel["sha256"],"driveco_direct_owner")
        stage_path(root,p,b);return {"selection":"verified_derived_input","source":owner,"proof":sel,"rankingAdmission":False}
    if owner is None:raise ValueError("no_registered_exact_producer")
    if owner=="FR:atlante_fr_it":raise ValueError("unified_operator_handoff_requires_cli_parity")
    if owner=="FR:ionity_direct_family":raise ValueError("existing_ionity_scheduled_import_not_duplicated")
    # Prefer the exact current receipt. No arbitrary filename or brand alias.
    q=receipts.get(owner)
    if q is not None and paths<={v["path"] for v in q["files"]} and not route.page_manifest:
        p=exact_receipt_files(q,paths,root)
    elif allow_archive and owner not in ("FR:irve_national","ES:reve_national","GB:ubitricity_pcpr"):
        if owner not in archive_cache:
            target=root.parent/"archives"/owner.replace(":","_")
            target.parent.mkdir(exist_ok=True)
            try:archive_cache[owner]=(target,signed(owner,target))
            except Exception as e:archive_cache[owner]=(None,err(e))
        target,r=archive_cache[owner];need(target is not None,"signed_archive_unavailable")
        need(paths<=set(x["path"] for x in r.get("files",r.get("sourceFiles",[]))),"archived_exact_paths")
        # A manifest-based route needs the complete verified archived page/tile set.
        if route.page_manifest or route.spain_reve_manifest:
            paths={x["path"] for x in r.get("files",r.get("sourceFiles",[]))}
        for pth in sorted(paths):
            b=(target/safe_path(pth)).read_bytes();stage_path(root,pth,b)
        p={"selection":"explicit_signed_archived_contract_only","source":owner,"artifactId":r["artifactId"],"runId":r["runId"],"freshnessNotAsserted":True}
    else:raise ValueError("exact_current_input_unavailable")
    if sid=="FR:irve_static":
        path="reports/france/irve-public-access-validation-ledger.json"
        sel=json.loads((state/"state/fr-selection.json").read_bytes())[path];b=(state/"state/fr"/path).read_bytes()
        need(sha(b)==sel["sha256"],"explicit_access_ledger")
        stage_path(root,path,b);p["accessLedgerProof"]=sel
    return p
def normalize(sid,route,root,out):
    with patch.object(batch,"ROOT",root):
        payload,archive_sha,manifest_sha=batch.read_route(route,sid)
    extra={}
    if sid=="FR:irve_static":
        raw=(root/"reports/france/irve-public-access-validation-ledger.json").read_bytes()
        extra={"access_ledger":json.loads(raw),"access_ledger_sha256":sha(raw),"source_manifest_bytes":(root/route.manifest).read_bytes()}
    v=route.normalizer(payload,artifact_sha256=archive_sha,**extra)
    validate(v);need(v["source"]["id"]==sid,"canonical_route_identity")
    b=(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    out.write_bytes(b)
    return {"canonicalSha256":sha(b),"sourceArtifactSha256":archive_sha,"sourceManifestSha256":manifest_sha,"counts":{k:len(v[k]) for k in ("stations","evses","connectors","offers")}}
def process(out,seed,derived,receipts,allow_archive):
    need(set(OWNERS)==set(BY_SOURCE),"all_existing_routes")
    q={};rows={};inputs={};out.mkdir(exist_ok=True)
    for r in sorted(receipts,key=lambda r:(r["runId"],r["artifactId"])):q[r["sourceId"]]=r
    specs=read_sources();need(len(specs)==135,"all_acquisition_instances")
    with tempfile.TemporaryDirectory() as t:
        temp=Path(t);imp=importer(temp);cache={};canonical=temp/"canonical";canonical.mkdir()
        for sid,route in sorted(BY_SOURCE.items()):
            row={"source":sid,"producer":OWNERS[sid],"path":route.archive,"publication":False,"runtimeAdmission":False}
            try:
                source=temp/sid.replace(":","_")
                row["input"]=make_input(sid,route,seed,derived,q,source,cache,allow_archive)
                target=canonical/(sid.replace(":","__")+".json")
                row.update(normalize(sid,route,source,target))
                # Test the actual Production receiver, not an imitation.
                one=prepare({sid:target},temp/"single-bundles");verify(one);imp.verify(one)
                imported=imp.import_source(one,sid,temp/"receiver-test")
                need(sha(imported.read_bytes())==row["canonicalSha256"],"isolated_import_sha")
                inputs[sid]=target;row["status"]="isolated_import_PASS"
            except Exception as e:row.update(status="not_admitted_preserve_last_good",**err(e))
            rows[sid]=row
        need(inputs,"at_least_one_verified_route")
        bundle=prepare(inputs,out/"bundles");m=verify(bundle);need(imp.verify(bundle)==m,"production_receiver_manifest")
        receiver=out/"isolated-production-import";receiver.mkdir()
        for sid in sorted(inputs):
            f=imp.import_source(bundle,sid,receiver);need(sha(f.read_bytes())==rows[sid]["canonicalSha256"],"receiver_exact_bytes")
        need(set(p.name for p in receiver.iterdir())=={v["path"] for v in m["sources"]},"isolated_receiver_file_set")
        # A modified canonical source must be rejected by the real receiver.
        first=next(iter(inputs));test=receiver/(first.replace(":","__")+".json")
        before=test.read_bytes();tampered=temp/"tampered"/bundle.name;tampered.mkdir(parents=True)
        for f in bundle.iterdir():
            if f.name==test.name:(tampered/f.name).write_bytes(before+b"\n")
            else:os.link(f,tampered/f.name)
        try:imp.verify(tampered,selected_source=first)
        except ValueError:pass
        else:raise ValueError("tampered_import_accepted")
    acquisitions={}
    for spec in specs:
        sid=spec["id"];routes=[r for r in rows.values() if r["producer"]==sid]
        acquisitions[sid]={"canonicalRoutes":[r["source"] for r in routes],"verifiedCandidates":[r["source"] for r in routes if r["status"]=="isolated_import_PASS"],"status":"existing_contract_reviewed" if routes else "retain_existing_handoff_or_specific_importer","runtimeAdmission":False}
    write(out/"route-results.json",{"rows":rows,"acquisitions":acquisitions,"preparedReceiptSources":sorted(q),"publication":False,"runtimeAdmission":False})
    summary={"status":"isolated_import_candidates_verified","registeredAcquisitions":len(acquisitions),"existingCanonicalRoutes":len(rows),"isolatedImportsPassed":len(inputs),"routesPreserveLastGood":len(rows)-len(inputs),"importedSources":sorted(inputs),"bundleId":bundle.name,"receiverPin":PROD,"receiverBlob":PROD_BLOB,"tamperedInputRejected":True,"supplierCalls":0,"publication":False,"runtimeAdmission":False,"incrementalCandidateOnly":True}
    write(out/"summary.json",summary);return summary
def current_artifact(run,name,job):
    jobs=all_items(gh,f"actions/runs/{run['id']}/jobs?per_page=100","jobs");j,=[x for x in jobs if x["name"]==job]
    need(j["conclusion"]=="success" and j["run_id"]==run["id"] and j["head_sha"]==run["head_sha"],"same_run_import_parent")
    a=all_items(gh,f"actions/runs/{run['id']}/artifacts?per_page=100","artifacts");a,=[x for x in a if x["name"]==name]
    need(a["workflow_run"]["id"]==run["id"] and a["workflow_run"]["head_sha"]==run["head_sha"],"same_run_import_artifact")
    return pin_for(a,j["id"])
def candidate_workflow(body,head):
    old=yaml.load(body,Loader=yaml.BaseLoader);need("derive-import-candidates" in old["jobs"] and JOB not in old["jobs"],"existing_derived_job")
    ex=lambda s:"$"+"{{ "+s+" }}"
    lines=["","  "+JOB+":","    needs: derive-import-candidates","    if: always() && !cancelled() && needs.derive-import-candidates.result == 'success' && github.repository == 'yass3705/tesla-charge-companion-data-lab' && github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.run_attempt == 1","    runs-on: ubuntu-24.04","    timeout-minutes: 90","    permissions:","      contents: read","      actions: read","    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false","      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'","      - run: python -m pip install --disable-pip-version-check -q PyYAML defusedxml==0.7.1","      - name: Validate exact canonical imports in isolated receiver","        env:","          GH_TOKEN: "+ex("github.token"),'        run: python scripts/v9_g2_general_import.py --out "$RUNNER_TEMP/canonical-imports"',"      - name: Verify safe output",'        run: python scripts/public_safety_check.py "$RUNNER_TEMP/canonical-imports"',"      - uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-isolated-canonical-imports","          path: "+ex("runner.temp")+"/canonical-imports","          if-no-files-found: error","          retention-days: 30"]
    candidate=body.rstrip()+"\n"+"\n".join(lines)+"\n";new=yaml.load(candidate,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in new.items() if k!="jobs"} and set(new["jobs"])==set(old["jobs"])|{JOB} and all(new["jobs"][k]==v for k,v in old["jobs"].items()),"no_existing_job_or_cron_change")
    return candidate
def audit(out,plan,git):
    a=plan["generalImport"];need(a["productionCommit"]==PROD and a["productionImporterBlob"]==PROD_BLOB,"production_contract_pin")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)/"seed";_,d=seed_state(a["seed"],root)
        receipts=[]
        for p in plan["chatFinalization"]["prepared"]:
            q,_=prepared(p);receipts.extend(q.values())
        receipts.append(prior_irve(plan))
        summary=process(out,root,d,receipts,True)
        need({"FR:irve_static","CH:swiss_integration","FR:driveco_evse_tariffs"}<=set(summary["importedSources"]),"core_actual_import_proofs")
    body=git("show",plan["base"]+":.github/workflows/v9-scheduled.yml")
    template=candidate_workflow(body,git("rev-parse","HEAD").strip());(out/"v9-scheduled-canonical-import-reviewed.yml").write_text(template)
    summary.update(workflowTemplateSha256=sha(template.encode()),newCronExpressions=0,firstActualSchedulePending=True)
    write(out/"summary.json",summary)
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    need(not a.out.exists() and not a.out.resolve().is_relative_to(ROOT),"isolated_output")
    r=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"]);need(eligible_run(r) and r["head_sha"]==os.environ["GITHUB_SHA"],"current_schedule")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)/"seed";_,d=seed_state(current_artifact(r,STATE_ART,"derive-import-candidates"),root)
        pin=current_artifact(r,PREP_ART,"prepare-import-inputs")
        with open_pin(pin) as z:
            p=json.loads(z.read("result.json"));need(p["runId"]==r["id"] and p["sourceHead"]==r["head_sha"] and p["publication"] is False and p["runtimeAdmission"] is False,"prepared_live_scope")
            receipts={}
            for sid,v in p["rows"].items():
                if v["status"]!="verified_import_input":continue
                q=v["receipt"];need(q==json.loads(z.read("receipts/"+sid.replace(":","_")+".json")) and q["runId"]==r["id"] and q["technicalValidation"]=="PASS","prepared_live_receipt")
                receipts[sid]=q
        process(a.out,root,d,list(receipts.values()),False)
if __name__=="__main__":main()

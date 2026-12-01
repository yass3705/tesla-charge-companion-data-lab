#!/usr/bin/env python3
"""Close steering dispositions and exercise explicit aggregate/package handoff candidates.
Network access is limited to immutable GitHub artifacts and metadata; no supplier acquisitions.
No candidate in this audit replaces last-good or is admitted to Production.
"""
import collections,copy,functools,gzip,json,shutil,tempfile
from pathlib import Path
from scripts.v9_global_closure import gh,sha,write,safe_path
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_next_residual import signed
from scripts.v9_global_parent_chains import err
from v9_rebuild import france_canonical as fc,swiss_bundle as sb,swiss_integration as si
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
POLICY=ROOT/"migration/v9/g2-finalization-dispositions-20261201.json"

def open_pin(p):
    return archive(p["runId"],p["headSha"],p["artifactId"],p["sha256"],p["bytes"])

@functools.lru_cache(maxsize=6)
def collection_zip(aid,run):
    a=gh("actions/artifacts/"+str(aid))
    o=a["workflow_run"];need(o["id"]==run and o["head_branch"]=="main","collection_run_identity")
    z=archive(run,o["head_sha"],aid,a["digest"].split(":",1)[1],a["size_in_bytes"])
    return z,a

def collect(path,b):
    sid=b.get("source",b.get("sourceId"));aid=b["artifactId"];run=b["runId"]
    z,a=collection_zip(aid,run);o=a["workflow_run"]
    need(a["name"]=="tcc-v9-collection-"+sid.replace(":","_"),"collection_artifact_name")
    if b.get("scheduledWorkflowHeadSha"):need(b["scheduledWorkflowHeadSha"]==o["head_sha"],"collection_head")
    if b.get("runHeadSha"):need(b["runHeadSha"]==o["head_sha"],"collection_head")
    if b.get("artifactZipSha256"):need(a["digest"]=="sha256:"+b["artifactZipSha256"],"collection_zip_digest")
    if b.get("jobId"):
        j=gh("actions/jobs/"+str(b["jobId"]))
        need(j["run_id"]==run and j["head_sha"]==o["head_sha"] and j["conclusion"]=="success","collection_job")
    m=json.loads(z.read("manifest.json"));row,=m["sources"]
    need(m["status"]=="complete" and row["source"]==sid and row["status"]=="ok" and row["artifact_set_sha256"]==b["artifactSetSha256"],"collection_set")
    fs=[f for f in row["files"] if f["path"]==path];need(len(fs)==1,"collection_path")
    f=fs[0];digest=b.get("fileSha256",b.get("sha256"))
    need(digest==f["sha256"],"selected_path_digest")
    raw=z.read("objects/"+sid.replace(":","_")+"/"+b["artifactSetSha256"]+"/"+path)
    need(len(raw)==f["bytes"] and sha(raw)==digest,"selected_path_bytes")
    return raw,{"source":sid,"runId":run,"artifactId":aid,"artifactSetSha256":b["artifactSetSha256"],"sha256":digest,"bytes":len(raw),"selection":"verified_scheduled_input_not_fresh_tariff_assertion"}

def prepared(p):
    j=gh("actions/jobs/"+str(p["jobId"]))
    need(j["run_id"]==p["runId"] and j["head_sha"]==p["headSha"] and j["conclusion"]=="success" and j["name"]=="prepare-import-inputs","prepared_job")
    with open_pin(p) as z:
        result=json.loads(z.read("result.json"))
        need(result["runId"]==p["runId"] and result["publication"] is False and result["runtimeAdmission"] is False and result["unmappedProducerDefinitions"]==[],"prepared_receipt_scope")
        receipts={}
        for sid,r in result["rows"].items():
            need(r["status"]=="verified_import_input","prepared_row")
            q=r["receipt"];need(q==json.loads(z.read("receipts/"+sid.replace(":","_")+".json")) and q["technicalValidation"]=="PASS","prepared_receipt")
            receipts[sid]=q
    return receipts,result["nonCollectionArtifacts"]

def operator_groups(out,prior,base):
    out.mkdir()
    with open_pin(base) as z,open_pin(prior) as q:
        old=json.loads(z.read("result.json"));new=json.loads(q.read("operator-packages.json"))
        need(old["publication"] is False and old["runtimeAdmission"] is False and len(old["rows"])==17,"original_full_inventory")
        updates={k.lower():v for k,v in new["groups"].items() if v["status"]=="partial_component_refresh_candidate"}
        need(set(updates)=={"allego","plenitude","lidl"},"exact_update_scope")
        result=[]
        for r in old["rows"]:
            op=r["operator"];file=r["file"];raw=z.read(file)
            need(len(raw)==r["bytes"] and sha(raw)==r["sha256"],"old_package_integrity")
            data=json.loads(gzip.decompress(raw));base_digest=sha(raw);changed=False
            if op in updates:
                u=updates[op];new_raw=q.read("operator-files/"+u["file"])
                need(len(new_raw)==u["bytes"] and sha(new_raw)==u["sha256"],"new_package_integrity")
                fresh=json.loads(gzip.decompress(new_raw));proof=u["updatedComponent"];role=proof["role"]
                matches=[c for c in data["components"] if role in c.get("payload",{}).get("countryComponents",{}).get("FR",{})]
                need(len(matches)==1,"one_base_component");c=matches[0];p=c["payload"]
                before=copy.deepcopy(data);old_p=copy.deepcopy(p)
                old_prov=p["provenanceByCountry"]["FR"][role]
                new_prov=fresh["provenanceByCountry"]["FR"][role]
                need(old_prov["sourceId"]==new_prov["sourceId"]==proof["sourceId"] and old_prov["originalPath"]==new_prov["originalPath"] and old_prov["sourceRun"]<new_prov["sourceRun"],"exact_country_source_lineage")
                p["countryComponents"]["FR"][role]=fresh["countryComponents"]["FR"][role]
                p["provenanceByCountry"]["FR"][role]=new_prov
                restored=copy.deepcopy(p);restored["countryComponents"]["FR"][role]=old_p["countryComponents"]["FR"][role];restored["provenanceByCountry"]["FR"][role]=old_prov
                need(restored==old_p,"country_components_unchanged")
                c["derivedComponentUpdate"]={"country":"FR","role":role,"baselinePayloadSemanticSha256":sha(json.dumps(old_p,sort_keys=True,ensure_ascii=False).encode()),"verifiedNewProvenance":new_prov,"outerOriginalArchiveProvenanceIsHistorical":True,"runtimeAdmission":False}
                reverted=copy.deepcopy(data)
                target=[x for x in reverted["components"] if "derivedComponentUpdate" in x];need(len(target)==1,"one_update")
                target[0]["payload"]=old_p;del target[0]["derivedComponentUpdate"];need(reverted==before,"no_other_component_changed")
                raw=gzip.compress((json.dumps(data,ensure_ascii=False,allow_nan=False,sort_keys=True)+"\n").encode(),mtime=0);changed=True
                need(json.loads(gzip.decompress(raw))==data,"group_roundtrip")
            (out/file).write_bytes(raw)
            result.append({"operator":op,"file":file,"sha256":sha(raw),"bytes":len(raw),"baselineSha256":base_digest,"changedOnlyExactFranceComponent":changed,"historicalCountryComponentsPreserved":True,"runtimeAdmission":False})
        need(len({r["operator"] for r in result})==17,"all_operator_packages")
        for file in ("powergo-exact-scope-review.json","chargepoint-exact-scope-review.json","renewal-source-map.json","receipt-bindings.json"):
            (out/file).write_bytes(z.read(file))
    return result

def stage_path(root,path,raw):
    f=root/safe_path(path);f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(raw)

def select_fr(root,row,receipts):
    root.mkdir();baseline=root/"baseline";r=signed("FR:canonical",baseline);historical=fc.validate_output(baseline)
    old=row["boundInputsReview"]["inputManifest"]["files"]
    need(set(old)=={x["sourcePath"] for k in ("regionalCoverageSources","operatorDirectSources","stationVerifications") for x in historical[k]}|{str(fc.LEDGER),historical["manualStatusOverrides"]["sourcePath"]},"archived_canonical_paths")
    selected={};stage=root/"inputs";stage.mkdir()
    for path,digest in sorted(old.items()):
        raw=(baseline/safe_path(path)).read_bytes();need(sha(raw)==digest,"archived_input_digest")
        stage_path(stage,path,raw);selected[path]={"selection":"explicit_signed_archived_baseline","artifactId":r["artifactId"],"sha256":digest,"currentTariffProved":False}
    v={p:q for p,q in row["scheduledBindingReview"]["paths"].items() if q["status"]=="verified_scheduled_binding"}
    v.update(row["globalOperationalBatch"]["newExactPathBindings"])
    drive=json.loads((D/"g2-fr-canonical-driveco-owner.json").read_bytes());p=drive["path"]
    one,=[x for x in drive["producers"] if x["source"]==drive["verifiedDirectOwnerCandidate"]]
    v[p]=one
    for sid,receipt in receipts.items():
        if sid not in ("FR:bfc_fixed_watch","FR:fixed_tariff_secondary"):continue
        for f in receipt["files"]:
            p=f["path"]
            if p not in old:continue
            prev=row["exactWaatReview"]["paths"].get(p,{})
            owners=prev.get("configured",[])
            if owners!=[sid]:continue
            v[p]=dict(receipt,fileSha256=f["sha256"])
    need(set(v)<=set(old),"fr_selected_paths")
    for p,b in sorted(v.items(),key=lambda item:(item[1]["artifactId"],item[0])):
        raw,q=collect(p,b);stage_path(stage,p,raw);selected[p]=q
    target=root/"candidate";fc.run_bound(target,stage,{p:q["sha256"] for p,q in selected.items()});fc.validate_output(target)
    return target,{"source":"FR:canonical","status":"explicit_mixed_generation_candidate_validated","paths":len(selected),"selectionCounts":dict(collections.Counter(q["selection"] for q in selected.values())),"selected":selected,"runtimeAdmission":False,"lastGoodReplaced":False,"completeFreshGeneration":False}

def select_ch(root):
    root.mkdir();baseline=root/"baseline";r=signed("CH:swiss_bundle",baseline);sb.validate_output(baseline)
    m=json.loads((baseline/"input-manifest.json").read_bytes());old=m["files"];need(set(old)==sb.allowed_inputs(),"archived_ch_paths")
    stage=root/"inputs";stage.mkdir();selected={}
    for path,digest in sorted(old.items()):
        f=baseline/safe_path(path)
        if path==str(sb.NATIONAL) and (baseline/"input_snapshot"/sb.NATIONAL).exists():f=baseline/"input_snapshot"/sb.NATIONAL
        raw=f.read_bytes();need(sha(raw)==digest,"ch_archived_digest")
        stage_path(stage,path,raw);selected[path]={"selection":"explicit_signed_archived_baseline","artifactId":r["artifactId"],"sha256":digest,"currentTariffProved":False}
    d=json.loads((D/"g2-scheduled-import-inputs-46725337992.json").read_bytes());proof=json.loads((D/"g2-swiss-input-paths-46725337992.json").read_bytes());n=proof["national"]
    with archive(d["runId"],d["headSha"],n["artifactId"],n["artifactZipSha256"]) as z:
        raw=z.read("national/national.json");m=json.loads(z.read("national/manifest.json"));gen=json.loads(z.read("projections/generation.json"))
        need(len(raw)==n["rawBytes"] and sha(raw)==n["rawNationalSha256"]==m["sha256"]==gen["nationalSha256"],"shared_national_integrity")
    comp=gzip.compress(raw,mtime=0);need(gzip.decompress(comp)==raw,"national_roundtrip")
    path=str(sb.NATIONAL);stage_path(stage,path,comp);selected[path]={"selection":"verified_same_run_national","runId":d["runId"],"artifactId":n["artifactId"],"rawSha256":sha(raw),"sha256":sha(comp),"currentTariffProved":False}
    bindings=d["aggregatePathDeltas"]["CH:swiss_bundle"]["newExactPathBindings"]
    need(set(bindings)<=set(old),"ch_selected_paths")
    for p,b in sorted(bindings.items()):
        q=gen["rows"][b["source"]];need(q["status"]=="ok" and q["nationalSha256"]==n["rawNationalSha256"] and q["artifactSetSha256"]==b["artifactSetSha256"],"same_national_generation")
        raw,rec=collect(p,b);stage_path(stage,p,raw);selected[p]=rec
    pw=proof["powerUp"];need(pw["verifiedSameNationalGeneration"] and pw["embeddedParentByteIdentical"] and pw["terminalValidatorPassed"],"powerup_terminal_proof")
    p=pw["path"];r=pw["terminalReceipt"];f,=[f for f in r["files"] if f["path"]==p]
    raw,rec=collect(p,dict(r,fileSha256=f["sha256"]));stage_path(stage,p,raw);selected[p]=rec
    write(stage/"input-manifest.json",{"schemaVersion":1,"source":"CH:swiss_bundle_inputs","branch":"rebuild/v9-20261020","origin":"explicit_signed_mixed_generation_candidate_no_admission","files":{p:q["sha256"] for p,q in selected.items()}})
    target=root/"bundle";sb.run(target,stage);sb.validate_output(target)
    integ=root/"integration";si.run(integ,target);si.validate_output(integ)
    return target,integ,{"source":"CH:swiss_bundle","status":"explicit_mixed_generation_candidate_validated","paths":len(selected),"selectionCounts":dict(collections.Counter(q["selection"] for q in selected.values())),"selected":selected,"sameRunFreshNationalTariffGeneration":False,"runtimeAdmission":False,"lastGoodReplaced":False}

def emit_candidate(out,name,path):
    b=path.read_bytes();dest=out/(name+".json.gz");dest.write_bytes(gzip.compress(b,mtime=0))
    return {"file":dest.name,"sha256":sha(dest.read_bytes()),"uncompressedSha256":sha(b),"bytes":dest.stat().st_size,"candidateOnly":True}

def audit(out,plan,git):
    a=plan["chatFinalization"];policy=json.loads(POLICY.read_bytes())
    with open_pin(a["prior"]) as z:
        old=json.loads(z.read("global-results.json"));ledger=json.loads(z.read("global-operational-ledger.json"))
        rows={r["source"]:r for r in old["rows"]};need(len(rows)==25 and all(json.loads(z.read("individual/"+s.replace(":","_")+".json"))==r for s,r in rows.items()),"all_prior_rows")
        need(set(ledger["rows"])==set(policy["dispositions"]) and len(ledger["rows"])==17,"all_17_dispositions")
    receipts={};prepared_runs=[]
    for p in a["prepared"]:
        rr,other=prepared(p);receipts.update(rr);prepared_runs.append({"runId":p["runId"],"jobId":p["jobId"],"artifactId":p["artifactId"],"verifiedSources":sorted(rr),"otherArtifacts":other})
    need(set(receipts)=={"FR:bfc_fixed_watch","FR:fixed_tariff_secondary","GB:ubitricity_pcpr","UK:validated_open_feeds"},"four_actual_inputs")
    write(out/"prepared-import-proof.json",{"runs":prepared_runs,"receipts":receipts,"liveSameRunTransportVerified":True,"publication":False,"runtimeAdmission":False})
    packages=operator_groups(out/"operator-files",a["prior"],a["groups"])
    write(out/"operator-handoff.json",{"files":packages,"countryScopePreserved":True,"priorFullInventoryArtifact":a["groups"]["artifactId"],"freshRenewalNotAsserted":True,"publication":False,"runtimeAdmission":False})
    reports={};outputs=out/"aggregate-candidates";outputs.mkdir()
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        try:
            target,q=select_fr(root/"fr",rows["FR:canonical"],receipts)
            q["candidate"]=emit_candidate(outputs,"france-canonical",target/fc.OUTPUT);reports["FR:canonical"]=q
        except Exception as e:reports["FR:canonical"]={"status":"candidate_blocked","lastGoodPreserved":True,**err(e)}
        try:
            bundle,integ,q=select_ch(root/"ch")
            q["candidate"]=emit_candidate(outputs,"swiss-bundle",bundle/sb.BUNDLE);reports["CH:swiss_bundle"]=q
            reports["CH:swiss_integration"]={"status":"derived_from_exact_candidate_validated","candidate":emit_candidate(outputs,"swiss-integration",integ/si.OUTPUT),"bundleSha256":q["candidate"]["uncompressedSha256"],"runtimeAdmission":False}
        except Exception as e:
            reports["CH:swiss_bundle"]={"status":"candidate_blocked","lastGoodPreserved":True,**err(e)}
            reports["CH:swiss_integration"]={"status":"parent_candidate_blocked","lastGoodPreserved":True}
    write(out/"aggregate-selection.json",reports)
    final=copy.deepcopy(policy["dispositions"])
    for sid,r in reports.items():final[sid]["candidateResult"]=r["status"]
    write(out/"disposition-register.json",{"rows":final,"strictG2Pass":False,"transferSteering":policy["steering"],"publication":False,"runtimeAdmission":False})
    write(out/"summary.json",{"operatorPackages":len(packages),"updatedComponents":sum(r["changedOnlyExactFranceComponent"] for r in packages),"actualPreparedInputs":len(receipts),"dispositionsAccounted":len(final),"aggregateResults":{k:v["status"] for k,v in reports.items()},"supplierCalls":0,"publication":False,"runtimeAdmission":False})
    need(all("blocked" not in q["status"] for q in reports.values()),"aggregate_candidate_validation_pending")

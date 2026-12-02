#!/usr/bin/env python3
"""Final AVIA France exact-pair qualification; no supplier or runtime writes."""
import copy,gzip,json,tempfile
from pathlib import Path
from scripts.v9_global_closure import gh,sha,write
from scripts.v9_g2_final_six_batch import need
from scripts.v9_g2_finish_chat import open_pin
from scripts.v9_global_next_residual import signed
from scripts.v9_g2_recurring_derived import (unpack_state,verify_state,read_json,digest_paths,derive,receipt_history,update_operators,
    avia_fr_layout,validate_avia_pair,apply_avia_pair,AVIA_FR_SOURCE,AVIA_FR_ROLES,AVIA_FR_PATHS)
from scripts.v9_g2_multicountry_final_audit import inventory,component_report,check_entrypoints
from scripts.v9_global_import_transport import eligible_run,routes
def expect_reject(fn,doc):
    before=copy.deepcopy(doc)
    try:fn()
    except (ValueError,KeyError,TypeError):pass
    else:raise ValueError("invalid_avia_pair_accepted")
    need(doc==before,"no_partial_avia_mutation")
def live_pin(p,jobname):
    r=gh("actions/runs/"+str(p["runId"]));j=gh("actions/jobs/"+str(p["jobId"]))
    need(eligible_run(r) and r["head_sha"]==p["headSha"] and j["run_id"]==r["id"] and j["head_sha"]==r["head_sha"] and j["name"]==jobname and j["conclusion"]=="success","live_job_pin")
    return r
def audit(out,plan,git):
    check_entrypoints()
    a=plan["multicountryCloseout"];previous=a["audit"]
    with open_pin(previous) as z:
        old=json.loads(z.read("summary.json"))
        need(old["candidateFamilies"]==17 and old["inventoryFamilies"]==32 and old["inventoryExcluded"]==15 and not old["operatorBlocked"],"previous_verified_scope")
    p=a["liveState"];r=live_pin(p,"derive-import-candidates")
    live_pin(a["liveImports"],"import-canonical-candidates")
    with open_pin(a["liveImports"]) as z:
        s=json.loads(z.read("summary.json"));need(s["isolatedImportsPassed"]>=1 and s["tamperedInputRejected"] and not s["publication"] and not s["runtimeAdmission"],"actual_import_verified")
        for path in z.namelist():
            if path.startswith("isolated-production-import/") and path.endswith(".json"):
                name=path.rsplit("/",1)[1]
                match=[n for n in z.namelist() if n.startswith("bundles/") and n.endswith("/"+name)]
                need(len(match)==1 and z.read(path)==z.read(match[0]),"actual_import_byte_parity")
    replay=out/"replay"
    with open_pin(p) as z:m=unpack_state(z,replay)
    state=replay/"state";ops=read_json(state/"operator-map.json");need(len(ops)==17,"all_17_preserved")
    original=json.loads(gzip.decompress((state/"operators"/ops["avia"]).read_bytes()))
    _,oldparts,oldproof=avia_fr_layout(original)
    with tempfile.TemporaryDirectory() as t:
        stage=Path(t)/"avia";q=signed(AVIA_FR_SOURCE,stage)
        need(q["artifactId"]==15268251271 and q["runId"]==46157399273 and q["technicalValidation"]=="PASS","historical_avia_pin")
        q.update(publication=False,runtimeAdmission=False)
        files={f["path"]:f for f in q["files"]}
        def reader(path,receipt,f):
            raw=(stage/path).read_bytes()
            need(f==files[path] and sha(raw)==f["sha256"] and len(raw)==f["bytes"],"historical_exact_bytes")
            return raw,{"source":AVIA_FR_SOURCE,"runId":q["runId"],"artifactId":q["artifactId"],"sha256":f["sha256"],"bytes":len(raw),"artifactSetSha256":q["artifactSetSha256"],"jobCompletedAt":q["jobCompletedAt"],"currentTariffProved":False}
        counts=validate_avia_pair(oldparts)
        need(all(json.loads((stage/path).read_bytes())==oldparts[role] for role,path in AVIA_FR_PATHS.items()),"historical_avia_exact_semantic_parity")
        test=copy.deepcopy(original);updates=apply_avia_pair(test,q,reader)
        parent,parts,proof=avia_fr_layout(test)
        need(len(updates)==2 and parts==oldparts and proof["renewalReceipt"]["sameGeneration"],"historical_pair_replay")
        restored=copy.deepcopy(test);avia_fr_layout(restored)[0]["provenanceByCountry"]["FR"]=oldproof
        need(restored==original,"only_fr_provenance_changed")
        partial=dict(q,files=[f for f in q["files"] if f["path"]!=AVIA_FR_PATHS[AVIA_FR_ROLES[1]]])
        expect_reject(lambda:apply_avia_pair(test,partial,reader),test)
        def mismatched(path,receipt,f):
            raw,pr=reader(path,receipt,f)
            if path==AVIA_FR_PATHS[AVIA_FR_ROLES[1]]:
                d=json.loads(raw);d["generatedAt"]="different-generation";raw=json.dumps(d).encode();pr=dict(pr,sha256=sha(raw),bytes=len(raw))
            return raw,pr
        expect_reject(lambda:apply_avia_pair(test,q,mismatched),test)
        other=copy.deepcopy(test);b=copy.deepcopy(parts);b[AVIA_FR_ROLES[1]]["generatedAt"]="different-generation"
        expect_reject(lambda:validate_avia_pair(b),other)
    # Reuse actual scheduled receipts since the last live state. Any successful
    # AVIA receipt is applied atomically; otherwise the signed baseline stays.
    inv,groups,excluded,absent,extra=inventory(plan["multicountryFinalAudit"])
    route_map,unknown=routes(git("show",plan["base"]+":.github/workflows/v9-scheduled.yml"))
    active={v["source"] for v in route_map.values()};need(not unknown and AVIA_FR_SOURCE in active,"avia_active_producer")
    history=receipt_history(r,m["meta"])
    before=component_report(state,groups,active)
    result=derive(replay,history,dict(m["meta"],appliedReceipts=sorted({q["artifactId"] for q in history})))
    verify_state(replay)
    current=json.loads(gzip.decompress((state/"operators"/ops["avia"]).read_bytes()))
    _,parts,proof=avia_fr_layout(current);current_counts=validate_avia_pair(parts)
    need(not any(x["operator"]=="avia" for x in result["operators"]["blocked"]),"avia_no_blocked_actual_receipt")
    # Keep historical/reference components distinct: an exact active source
    # does not authorize replacing an archived closeout with narrower data.
    after=component_report(state,groups,active)
    row=after["avia"]
    row["otherComponents"]=[x for x in row["otherComponents"] if not (x.get("country")=="FR" and x.get("role") in AVIA_FR_ROLES)]
    row["atomicBinding"]={"source":AVIA_FR_SOURCE,"paths":AVIA_FR_PATHS,"active":True,"lastVerifiedSourceRun":proof["sourceRun"],"actualScheduledRenewalObserved":bool(proof.get("renewalReceipt")),"candidateCounts":current_counts,"historicalArchiveExact":True,"swissScopePreserved":True}
    need(current["components"][1:]==original["components"][1:] and avia_fr_layout(current)[0]["countryComponents"]["CH"]==avia_fr_layout(original)[0]["countryComponents"]["CH"] and avia_fr_layout(current)[0]["provenanceByCountry"]["CH"]==avia_fr_layout(original)[0]["provenanceByCountry"]["CH"],"avia_ch_scope_unchanged")
    snapshot=digest_paths(state);again=update_operators(state,history)
    need(not again["changed"] and snapshot==digest_paths(state),"operator_replay_idempotence")
    write(out/"multicountry-final-dispositions.json",{"all32Families":sorted(set(groups)|set(excluded)),"consolidated":after,"excluded":excluded,"knownAbsent":absent,"compositeDispositions":extra,"nonRenewablePolicy":"Historical, inventory-only, narrower replacement, distinct identity, or no exact active producer. Preserve explicit provenance; no new provider calls or ranking admission.","publication":False,"runtimeAdmission":False})
    write(out/"summary.json",{"status":"all_multicountry_existing_scope_and_avia_atomic_pair_qualified","inventoryFamilies":32,"consolidatedFamilies":17,"excludedFamilies":15,"actualLiveStateRun":r["id"],"actualLiveImports":s["isolatedImportsPassed"],"aviaFrenchPair":row["atomicBinding"],"aviaHistoricalCounts":counts,"historicalPairExact":"PASS","partialPairRejected":True,"mixedGenerationRejected":True,"swissScopePreserved":True,"operatorBlocked":result["operators"]["blocked"],"actualReceiptCount":len(history),"statePaths":len(verify_state(replay)["files"]),"idempotentReplay":True,"supplierCalls":0,"publication":False,"runtimeAdmission":False})

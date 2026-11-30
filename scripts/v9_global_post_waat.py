#!/usr/bin/env python3
"""Verify retained shared WAAT payload and exact missing aggregate inputs; no supplier IO."""
import collections,json,tempfile
from pathlib import Path
from scripts.v9_global_closure import write,sha,safe_path
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_next_residual import signed
from scripts.v9_global_parent_chains import err
from scripts.v9_waat_shared_map import export_map
from v9_rebuild import waat_monta_sharded as ws,waat_monta_public as wp

def waat(root,a):
    root.mkdir()
    with archive(a["runId"],a["headSha"],a["waatProof"]["artifactId"],a["waatProof"]["sha256"],a["waatProof"]["bytes"]) as z:
        proof=json.loads(z.read("proof.json"))
    need(proof["status"]=="live_shared_map_pass_scope_review_pending" and proof["publication"] is False and proof["admitted"] is False,"waat_proof_scope")
    live=root/"live"
    required={"map.json","shared-map-proof.json"}|{"shards/"+str(p) for p in (ws.INPUT,ws.OUTPUT,ws.REPORT,ws.PROVENANCE,*[ws.shard_path(i) for i in range(ws.SHARD_COUNT)])}|{"detail/"+str(p) for p in (wp.INPUT,wp.OUTPUT,wp.REPORT,wp.PROVENANCE)}
    with archive(a["runId"],a["headSha"],a["waatPayload"]["artifactId"],a["waatPayload"]["sha256"],a["waatPayload"]["bytes"]) as z:
        need(set(z.namelist())==required,"waat_exact_entries")
        for n in required:
            p=live/safe_path(n);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(n))
    q=json.loads((live/"shared-map-proof.json").read_bytes())
    need(all(proof[k]==v for k,v in q.items()),"waat_proof_payload_mismatch")
    new=ws.validate_output(live/"shards");detail=wp.validate_output(live/"detail")
    before=sha((live/"map.json").read_bytes())
    need(export_map(live/"shards",root/"reconstructed.json")==before==q["mapSha256"] and (root/"reconstructed.json").read_bytes()==(live/"map.json").read_bytes(),"map_export_parity")
    need(sha((live/"detail"/wp.INPUT).read_bytes())==sha((live/"shards"/ws.INPUT).read_bytes())==q["inventorySha256"],"shared_inventory")
    need(detail["scope"]["sharedMapSha256"]==before and detail["scope"]["additionalStationMapCalls"]==0 and q["additionalStationMapCalls"]==0,"map_no_duplicate_calls")
    prev=root/"historical";r=signed("FR:waat_monta_sharded",prev);old=ws.validate_output(prev)
    need(r["artifactId"]==proof["previousMapArtifactId"] and sha((prev/ws.INPUT).read_bytes())==q["inventorySha256"],"historical_same_inventory")
    x={s["stationIdNormalized"]:s for s in old["stations"]};y={s["stationIdNormalized"]:s for s in new["stations"]}
    need(set(x)==set(y) and len(x)==q["stations"],"station_identity")
    def groups(s):return {g["montaGroupId"] for g in s["montaGroups"]}
    def configs(s):return {(c["kind"],c["powerKw"]):c for c in s["integrationConfigs"]}
    def comparable(c):return (c["rankable"],c.get("directEurPerKwh"),tuple(sorted(c["groupIds"])))
    changes=[];group_changes=[]
    for sid in sorted(x):
        a0,a1=groups(x[sid]),groups(y[sid]);c0,c1=configs(x[sid]),configs(y[sid])
        need(set(c0)==set(c1),"physical_config_scope")
        if a0!=a1:group_changes.append({"stationId":sid,"missing":sorted(a0-a1),"new":sorted(a1-a0)})
        for k in sorted(c0):
            p0,p1=c0[k],c1[k]
            if comparable(p0)!=comparable(p1):
                changes.append({"stationId":sid,"kind":k[0],"powerKw":k[1],"previous":p0,"candidate":p1})
    need(len(group_changes)==proof["changedHistoricalMatches"] and sum(len(r["missing"]) for r in group_changes)==proof["missingHistoricalGroups"] and sum(len(r["new"]) for r in group_changes)==proof["newHistoricalGroups"],"historical_delta")
    details=collections.defaultdict(list)
    for g in detail["directGroups"]:
        need(g["directWaatEvidence"] is True,"direct_detail_scope")
        details[g["group"]["id"]].append(g)
    def fee_summary(g):
        rows=[]
        for path,v in sorted(g.get("pricingFields",{}).items()):
            if path.endswith(".pricings") and isinstance(v,dict):
                p=v.get("public")
                if not isinstance(p,dict):continue
                entries=p.get("pricing_entries") or []
                rows.append({"path":path,"types":sorted({e.get("type","unknown") for e in entries}),"hasEnergy":any(e.get("type")=="fixed_kwh" for e in entries),"hasMinute":any(e.get("type")=="fixed_min" for e in entries),"hasFee":any(e.get("type")=="fee" for e in entries),"timingFieldsPresent":any(e.get("start_min_after_charging") is not None or e.get("start_min_after_fully_charged") is not None for e in entries),"reservationAmountPresent":p.get("reservation_per_min") not in (None,0)})
        return rows
    fees={gid:{"matches":len(gs),"pricing":fee_summary(gs[0]) if len(gs)==1 else []} for gid,gs in details.items()}
    ranked=[];counts=collections.Counter()
    for sid in sorted(y):
        for k,c in configs(y[sid]).items():
            if not c["rankable"]:continue
            ids=c["groupIds"];matched=[fees.get(gid) for gid in ids]
            if not matched or any(m is None or m["matches"]!=1 or not m["pricing"] for m in matched):
                state="missing_or_ambiguous_detail"
            elif any(p["hasFee"] or p["hasMinute"] for m in matched for p in m["pricing"]):
                state="additional_component_review"
            elif all(p["hasEnergy"] and p["types"]==["fixed_kwh"] for m in matched for p in m["pricing"]):
                state="energy_type_only_not_full_tariff_validation"
            else:state="unresolved_component_scope"
            counts[state]+=1
            ranked.append({"stationId":sid,"kind":k[0],"powerKw":k[1],"groupIds":ids,"detailState":state})
    need(len(ranked)==new["counts"]["rankablePhysicalConfigs"],"rankable_scope")
    return {"status":"shared_map_integrity_pass_tariff_scope_review","artifactId":a["waatPayload"]["artifactId"],"historicalArtifact":r["artifactId"],"sameInventory":True,"mapExportByteIdentical":True,"stations":len(y),"mapCalls":q["inheritedMapCalls"],"additionalStationMapCalls":0,"detailGroups":len(detail["directGroups"]),"oldCounts":old["counts"],"newCounts":new["counts"],"configurationChanges":changes,"groupChanges":group_changes,"detailScopeCounts":dict(counts),"rankedConfigDetailLedger":ranked,"sameLiveMapTimeNotProven":True,"fullTariffAdmission":0,"installedNarrowRouteUnchanged":True}

def audit(out,plan,git):
    a=plan["postWaatAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json")); prior=old["rows"]
        need(old["installed"]==107 and old["publication"] is False,"prior_scope")
        need(len(prior)==len({r["source"] for r in prior})==28,"prior_count")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in prior),"prior_rows")
    rows={r["source"]:dict(r,newExecution=False) for r in prior}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(active)==20 and active==set(a["sources"]),"all20_scope")
    with tempfile.TemporaryDirectory() as t:
        try:q=waat(Path(t)/"waat",a)
        except Exception as e:q={"status":"blocked",**err(e)}
    rows["FR:waat_monta_public"].update(newExecution=True,postWaatReview=q)
    main=set(git("ls-tree","-r","--name-only",plan["base"]).splitlines());head=set(git("ls-tree","-r","--name-only","HEAD").splitlines())
    for sid in ("CH:swiss_bundle","FR:canonical","FR:treated_reliability"):
        r=rows[sid];c=r["postEbsReview"]["bindingCoverage"];ledger={}
        for path,v in c["paths"].items():
            safe_path(path)
            configured=v["configuredCandidates"];historical=v["allCandidates"]
            if len(configured)>1:state="ambiguous_configured_owners"
            elif configured:state="single_configured_candidate_not_fresh"
            elif historical:state="historical_owner_not_configured"
            elif path in main or path in head:state="checkout_only_not_approved_parent"
            else:state="no_exact_owner_or_checkout_path"
            ledger[path]={"state":state,"configured":configured,"historical":historical,"mainPath":path in main,"rebuildPath":path in head}
        need(len(ledger)==c["required"],"aggregate_path_scope")
        r.update(newExecution=True,postWaatReview={"status":"exact_path_owner_ledger","counts":dict(collections.Counter(v["state"] for v in ledger.values())),"paths":ledger,"freshBindingsVerified":False})
    for sid,r in sorted(rows.items()):
        r.setdefault("postWaatReview",{"status":"prior_gate_preserved"})
        write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":107,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":28,"activeRemaining":20,"installed":107,"newExecutions":4,"waatStatus":q["status"],"outcomes":{s:rows[s]["postWaatReview"]["status"] for s in sorted(active)},"publication":False})

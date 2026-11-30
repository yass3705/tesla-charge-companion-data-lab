#!/usr/bin/env python3
"""Exercise explicit signed canonical inputs and extract actual WAAT cost components."""
import collections,gzip,json,math,re,tempfile
from pathlib import Path
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_next_residual import signed
from scripts.v9_global_parent_chains import err
from v9_rebuild import france_canonical as fc

def canonical(root,prior):
    root.mkdir();source=root/"signed"
    receipt=signed("FR:canonical",source);historical=fc.validate_output(source)
    manual=historical["manualStatusOverrides"]["sourcePath"]
    keys={r["sourcePath"] for k in ("regionalCoverageSources","operatorDirectSources","stationVerifications") for r in historical[k]}|{str(fc.LEDGER),manual}
    old=prior["postEbsReview"]["bindingCoverage"]["paths"]
    need(keys==set(old)|{manual},"canonical_exact_inputs_plus_manual")
    manifest={f["path"]:f["sha256"] for f in receipt.get("files",receipt.get("sourceFiles",[]))}
    need(keys<=set(manifest) and all(sha((source/p).read_bytes())==manifest[p] for p in keys),"canonical_signed_files")
    expected={p:manifest[p] for p in sorted(keys)}
    target=root/"bound";fc.run_bound(target,source,expected)
    result=fc.validate_output(target)
    need(result==historical,"canonical_semantic_parity")
    need((target/fc.OUTPUT).read_bytes()==(source/fc.OUTPUT).read_bytes(),"canonical_byte_parity")
    good=json.loads((target/"bound-input-manifest.json").read_bytes())
    need(good["files"]==expected and good["outputSha256"]==sha((target/fc.OUTPUT).read_bytes()),"canonical_manifest")
    for mode,bad in (("missing",{p:h for p,h in expected.items() if p!=manual}),("tampered",dict(expected,**{manual:"0"*64})),("unexpected",dict(expected,**{"docs/unexpected.json":"0"*64}))):
        dest=root/mode
        try:fc.run_bound(dest,source,bad)
        except ValueError:need(not dest.exists(),"canonical_failed_preflight_created_output")
        else:raise ValueError("canonical_"+mode+"_admitted")
    return {"status":"explicit_signed_input_build_pass","receiptArtifactId":receipt["artifactId"],"paths":len(keys),"manualOverrideSeparatelyRequired":manual,"byteParity":True,"semanticParity":True,"missingTamperedUnexpectedRejected":True,"inputManifest":good,"freshBindingsVerified":False,"recurringInstalled":False}

def amount(v):
    return type(v) in (int,float) and math.isfinite(v) and v>=0

def project_child(row):
    public=(row.get("pricings") or {}).get("public")
    need(isinstance(public,dict),"missing_public_pricing")
    entries=public.get("pricing_entries");need(isinstance(entries,list) and entries,"missing_pricing_entries")
    currency=(public.get("currency") or {}).get("identifier")
    fields=("type","amount","description","label","start_min_after_charging","start_min_after_fully_charged","end_at_fully_charged","vat","percentage","amount_min","amount_max","from","to","interval","tariff_id","grace_periods")
    components=[dict({k:e.get(k) for k in fields},additionalPayloadPresent=bool((e.get("payload") or {}).get("additional")) if isinstance(e.get("payload"),dict) else bool(e.get("payload"))) for e in entries]
    known=currency=="eur" and public.get("dynamic") is False and all(e["type"] in ("fixed_kwh","fixed_min","fee") and amount(e["amount"]) for e in components)
    energy=[e["amount"] for e in components if e["type"]=="fixed_kwh"]
    return {"montaPointId":row.get("id"),"kind":row.get("type_label"),"powerKw":row.get("max_kw"),"currency":currency,"components":components,"energyValues":energy,"reservationPerMinuteSeparate":public.get("reservation_per_min"),"knownComponentTypes":known,"dynamic":public.get("dynamic"),"publicLabel":public.get("label")}

def waat(a,prior):
    ar=a["waatArtifact"]
    with archive(a["waatRunId"],a["waatHeadSha"],ar["artifactId"],ar["sha256"],ar["bytes"]) as z:
        q=json.loads(z.read("shared-map-proof.json"))
        direct=json.loads(gzip.decompress(z.read("shards/data/national/waat_monta_direct_tariffs_france.json.gz")))
        public=json.loads(gzip.decompress(z.read("detail/data/national/waat_monta_public_tariffs_france.json.gz")))
        need(sha(z.read("map.json"))==q["mapSha256"] and public["scope"]["sharedMapSha256"]==q["mapSha256"] and public["scope"]["additionalStationMapCalls"]==0,"waat_binding")
    by={};children=[];stats=collections.Counter()
    for g in public["directGroups"]:
        gid=g["group"]["id"]
        need(gid not in by and g["directWaatEvidence"] is True and g["detailStatus"]==g["childrenStatus"]==200,"waat_group")
        rows=(g.get("children") or {}).get("data")
        need(isinstance(rows,list) and rows,"waat_children")
        pp=[]
        for row in rows:
            try:p=project_child(row)
            except Exception as e:p={"montaPointId":row.get("id"),"blocked":err(e)}
            pp.append(p)
            if "blocked" in p:stats["missing_or_invalid_pricing"]+=1
            else:
                stats["public_pricing_rows"]+=1
                for e in p["components"]:stats["entry_"+e["type"]]+=1
                if p["reservationPerMinuteSeparate"] not in (None,0):stats["reservation_rate_present"]+=1
        need(len({p["montaPointId"] for p in pp})==len(pp),"waat_child_identity")
        by[gid]={"groupId":gid,"evseIds":g.get("evseIds",[]),"children":pp}
        children.append(by[gid])
    ledger=[];outcomes=collections.Counter()
    for s in direct["stations"]:
        for c in s["integrationConfigs"]:
            if not c["rankable"]:continue
            groups=[by.get(gid) for gid in c["groupIds"]]
            missing=any(g is None for g in groups)
            selected=[] if missing else [p for g in groups for p in g["children"] if p.get("kind")==c["kind"] and p.get("powerKw")==c["powerKw"]]
            values=sorted({v for p in selected for v in p.get("energyValues",[]) if amount(v)})
            exact=bool(selected) and all(p.get("knownComponentTypes") is True and p["energyValues"]==[c["directEurPerKwh"]] for p in selected)
            state="same_map_energy_and_detail" if exact else "missing_or_different_detail_scope"
            outcomes[state]+=1
            ledger.append({"stationId":s["stationIdNormalized"],"kind":c["kind"],"powerKw":c["powerKw"],"groupIds":c["groupIds"],"mapEurPerKwh":c["directEurPerKwh"],"detailEnergyValues":values,"sameEnergy":exact,"matchedMontaPointIds":[p["montaPointId"] for p in selected],"directEvseIdentityPresent":bool(groups) and not missing and all(g["evseIds"] for g in groups),"rankable":False,"reason":"exact_evse_identity_and_complete_cost_runtime_gate","state":state})
    need(len(ledger)==prior["postWaatReview"]["newCounts"]["rankablePhysicalConfigs"] and len(children)==prior["postWaatReview"]["detailGroups"],"waat_prior_scope")
    return {"status":"public_tariff_component_evidence_candidate","artifactId":ar["artifactId"],"detailGroups":len(children),"componentCounts":dict(stats),"configurationCounts":dict(outcomes),"groupsWithEvseIds":sum(bool(g["evseIds"]) for g in children),"fullTariffAdmission":0,"sameTimeNarrowParity":False,"reservationSeparate":True,"configurationLedger":ledger,"groups":children,"publication":False}

def audit(out,plan,git):
    a=plan["boundInputsAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json")); prior=old["rows"]
        need(old["installed"]==107 and old["publication"] is False,"prior_scope")
        need(len(prior)==len({r["source"] for r in prior})==28 and all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in prior),"prior_rows")
    rows={r["source"]:dict(r,newExecution=False) for r in prior}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(active)==20 and active==set(a["sources"]),"scope")
    with tempfile.TemporaryDirectory() as t:
        for sid,fn in (("FR:canonical",lambda:canonical(Path(t)/"canonical",rows["FR:canonical"])),("FR:waat_monta_public",lambda:waat(a,rows["FR:waat_monta_public"]))):
            try:q=fn()
            except Exception as e:q={"status":"blocked",**err(e)}
            rows[sid].update(newExecution=True,boundInputsReview=q)
    for sid,r in sorted(rows.items()):
        r.setdefault("boundInputsReview",{"status":"prior_gate_preserved"})
        write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":107,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":28,"activeRemaining":20,"installed":107,"newExecutions":2,"outcomes":{s:rows[s]["boundInputsReview"]["status"] for s in sorted(active)},"publication":False})

#!/usr/bin/env python3
"""Corroborated WAAT point/group identity, retaining public tariff evidence without admission."""
import collections,gzip,json,math,re
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_bound_inputs import project_child

def pairs(public):
    by=collections.defaultdict(list)
    for g in public["directGroups"]:
        need(g["directWaatEvidence"] is True and g["detailStatus"]==g["childrenStatus"]==200,"public_group")
        for c in g["children"]["data"]:
            by[str(c["id"])].append((g,c))
    return by

def identity(s,e,by):
    sid=s.get("stationName") or ""
    station=re.search(r"/s(\d+)$",sid)
    evse=re.fullmatch(r"FRWA2E(\d+)",e.get("evseIdNormalized") or "")
    if s.get("operatorPrefix")!="FR*WA2" or not station or not evse:return "invalid_irve_identity",None,None
    m=by.get(evse.group(1),[])
    if len(m)!=1:return "missing_or_duplicate",None,None
    g,c=m[0]
    gid=int(station.group(1))
    if g["group"]["id"]!=gid or c.get("charge_point_group_id")!=gid:return "group_mismatch",g,c
    if c.get("visibility")!="public" or c.get("operator_is_roaming") is not False or c.get("deleted") is not False or c.get("active") is not True or c.get("placeholder") is not False:return "inactive_or_nonpublic",g,c
    if not re.match(r"^WAAT(?:\b|\s|[-_])",c.get("operator_name") or "",re.I):return "operator_mismatch",g,c
    try:
        lat,lon=map(float,c["location"].split(","));la,lo=s["coordinates"]
        dist=math.hypot((lat-la)*111195,(lon-lo)*111195*math.cos(math.radians(la)))
        if not math.isfinite(dist) or dist>35:return "coordinate_mismatch",g,c
    except (ValueError,TypeError,KeyError):return "coordinate_unverified",g,c
    if e.get("powerKw")!=c.get("max_kw"):return "power_mismatch",g,c
    a={k for k,flag in (("type2","type2"),("ccs","comboCcs"),("chademo","chademo")) if e.get(flag)=="True"}
    b={v["identifier"] for v in c.get("connectors") or []}
    if not a&b:return "connector_unverified",g,c
    return "exact_candidate",g,c

def check_tariff(c):
    p=project_child(c);components=p["components"]
    # Preserve all conditions, without inventing their billing interpretation.
    # A reservation rate is not a mandatory charging component.
    kinds=collections.Counter(e["type"] for e in components)
    energy=[e for e in components if e["type"]=="fixed_kwh"]
    simple=p["knownComponentTypes"] and len(energy)==1 and not any(energy[0].get(k) not in (None,False,[],0) for k in ("start_min_after_charging","start_min_after_fully_charged","end_at_fully_charged","amount_min","amount_max","from","to","interval","tariff_id","grace_periods","additionalPayloadPresent"))
    return {"projection":p,"componentTypes":dict(kinds),"energyRuleSimple":bool(simple),"classification":"additional_components" if kinds.get("fixed_min") or kinds.get("fee") else "energy_only_candidate","runtimeCostVerified":False}

def waat(a,prior):
    ar=a["waatArtifact"]
    with archive(a["waatRunId"],a["waatHeadSha"],ar["artifactId"],ar["sha256"],ar["bytes"]) as z:
        q=json.loads(z.read("shared-map-proof.json"))
        irve=z.read("shards/data/national/waat_direct_stations_france.json.gz")
        need(sha(irve)==q["inventorySha256"] and irve==z.read("detail/data/national/waat_direct_stations_france.json.gz"),"same_inventory")
        inv=json.loads(gzip.decompress(irve))
        public=json.loads(gzip.decompress(z.read("detail/data/national/waat_monta_public_tariffs_france.json.gz")))
        need(sha(z.read("map.json"))==q["mapSha256"] and public["scope"]["sharedMapSha256"]==q["mapSha256"] and public["scope"]["additionalStationMapCalls"]==0,"map_origin")
    by=pairs(public);ledger=[];seen=set();counts=collections.Counter();costs=collections.Counter()
    for s in inv["stations"]:
        for e in s["evses"]:
            eid=e["evseIdNormalized"];need(eid not in seen,"duplicate_irve_evse");seen.add(eid)
            state,g,c=identity(s,e,by)
            r={"stationId":s["stationIdNormalized"],"evseId":eid,"identityStatus":state,"rankable":False,"irvePowerKw":e.get("powerKw")}
            if c is not None:
                r.update(montaPointId=c["id"],montaGroupId=g["group"]["id"],montaPowerKw=c.get("max_kw"),montaConnectors=[v["identifier"] for v in c.get("connectors") or []])
            if state=="exact_candidate":
                r["costEvidence"]=check_tariff(c)
                costs[r["costEvidence"]["classification"]]+=1
                # Negative controls ensure an incorrect group, power or connector cannot pass.
                need(identity(dict(s,stationName="WAAT/s0"),e,by)[0]=="group_mismatch","wrong_group_accepted")
                need(identity(s,dict(e,powerKw=-1),by)[0]=="power_mismatch","wrong_power_accepted")
                need(identity(s,dict(e,type2="False",comboCcs="False",chademo="False"),by)[0]=="connector_unverified","wrong_connector_accepted")
            counts[state]+=1;ledger.append(r)
    need(len(ledger)==len(seen)==1565 and counts=={"exact_candidate":1224,"missing_or_duplicate":174,"connector_unverified":147,"power_mismatch":8,"inactive_or_nonpublic":8,"coordinate_mismatch":4},"exact_identity_expected_scope")
    need(prior["boundInputsReview"]["artifactId"]==ar["artifactId"] and len(public["directGroups"])==397,"prior_scope")
    return {"status":"corroborated_evse_identity_candidate","artifactId":ar["artifactId"],"totalEvse":len(ledger),"identityCounts":dict(counts),"costCandidateCounts":dict(costs),"negativeControlsPassed":True,"coordinateLimitM":35,"powerExact":True,"genericOtherConnectorNotAssumed":True,"evseLedger":ledger,"fullTariffAdmission":0,"publication":False,"supplierCalls":0}

def audit(out,plan,git):
    a=plan["exactWaatAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json")); prior=old["rows"]
        need(old["installed"]==107 and old["publication"] is False,"prior_scope")
        need(len(prior)==len({r["source"] for r in prior})==28 and all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in prior),"prior_rows")
    rows={r["source"]:dict(r,newExecution=False) for r in prior}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(active)==20 and active==set(a["sources"]),"scope")
    r=rows["FR:waat_monta_public"];r.update(newExecution=True,exactWaatReview=waat(a,r))
    r=rows["FR:canonical"];b=r["boundInputsReview"];need(b["status"]=="explicit_signed_input_build_pass" and b["paths"]==240,"canonical_binding_pass")
    prev=r["postWaatReview"]["paths"];manifest=b["inputManifest"]["files"];manual=b["manualOverrideSeparatelyRequired"]
    need(set(manifest)==set(prev)|{manual},"manual_complete_scope")
    ledger={path:dict(prev[path],sha256=manifest[path]) if path in prev else {"state":"explicit_manual_override_review","sha256":manifest[path]} for path in sorted(manifest)}
    r.update(newExecution=True,exactWaatReview={"status":"explicit_canonical_input_policy_proposal","counts":dict(collections.Counter(v["state"] for v in ledger.values())),"paths":ledger,"automaticArchivedFallbackApproved":False,"freshBindingsVerified":False,"policyApprovalRequired":True})
    for sid,r in sorted(rows.items()):
        r.setdefault("exactWaatReview",{"status":"prior_gate_preserved"})
        write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":107,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":28,"activeRemaining":20,"installed":107,"newExecutions":2,"outcomes":{s:rows[s]["exactWaatReview"]["status"] for s in sorted(active)},"publication":False})

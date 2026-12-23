#!/usr/bin/env python3
"""Offline review of one actual Electra partial checkpoint against a pinned live TCC revision.

No provider request, no runtime offer emission, no replacement of previous data.
"""
import collections, gzip, hashlib, json, math, re, unicodedata, zipfile
from pathlib import Path

PARTIAL_ZIP_SHA="77cd881c2465a4504a2decc58954338166be5109c07a4e2d6f7c44c5645ac5f6"
PARTIAL_GZIP_SHA="b92e3ebf606623bd2d0655ba9354811fe856c92ce1edd81369c5502b449a084b"
HISTORICAL_ZIP_SHA="828aaa617c7d773f38d321a3d89dbc9691a2968fabd0197ee57fe1aef0d5b833"
LIVE_REV="3ab921184ec745d6fe757ebd435cd24146127a5b"
LIVE_MANIFEST_SHA="64dace9a5b7c729f3bc409c7af1d05d6ea9a6cde7f95205310b64676687bb690"
ACTIVE={"AVAILABLE","OCCUPIED","CHARGING","BUSY","RESERVED"}

def sha(raw): return hashlib.sha256(raw).hexdigest()
def norm(value):
    v=unicodedata.normalize("NFKC", value or "").upper() if isinstance(value,str) else ""
    return re.sub(r"[ *-]", "", v) if re.fullmatch(r"[A-Z0-9 *-]+",v) else ""
def label(value):
    return "".join(x.lower() for x in unicodedata.normalize("NFKD",str(value or "")) if x.isascii() and x.isalnum())
def canonical(value): return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def zip_member(path,expected,suffix):
    assert sha(path.read_bytes())==expected
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        members=[n for n in archive.namelist() if n==suffix or n.endswith("/"+suffix)]
        assert len(members)==1
        return archive.read(members[0])
def operator_proof(row,source,pdc):
    names={label((source.get(k) or {}).get("name")) for k in ("cpo","operator")}
    if label(row[5]) and label(row[5]) in names:return "exact_normalized_name"
    # Verified legal French entity and network brand. Exact FRPD1 identity,
    # location/address/profile checks are independently required downstream.
    if label(row[5])=="powerdotfrance" and "powerdot" in names and norm(row[0]).startswith("FRPD1") and pdc.startswith("FRPD1"):
        return "powerdot_france_verified_legal_brand"
    return None
def source_status_policy(evse):
    raw=evse.get("status")
    status=re.sub("[ _-]","",str(raw or "").upper())
    if status in {"INOPERATIVE","OUTOFORDER","OUTOFSERVICE","OFFLINE","REMOVED","PLANNED"}:return "confirmed_nonactive"
    if status in ACTIVE:return "observed_active"
    return "unknown_no_availability_inference"
def distance(s,row):
    g=s.get("coordinates") or {}
    vals=[g.get("latitude"),g.get("longitude"),row[3],row[4]]
    if any(type(x) not in (int,float) or not math.isfinite(x) for x in vals):return float("inf")
    return 111320*math.hypot(vals[0]-vals[2],(vals[1]-vals[3])*math.cos(math.radians(vals[2])))
def normalized_restrictions(value):
    if not isinstance(value,dict):return {} if value is None else value
    out={k:v for k,v in value.items() if v not in (None,"",[])}
    if isinstance(out.get("dayOfWeek"),list) and set(out["dayOfWeek"])=={"MONDAY","TUESDAY","WEDNESDAY","THURSDAY","FRIDAY","SATURDAY","SUNDAY"}:
        out.pop("dayOfWeek")
    return out
def tariff_policy(t):
    # currentPricePerKwh is instantaneous display metadata. Preserve all policy
    # components, meaningful restrictions, ordering and other top-level fields.
    result={k:v for k,v in t.items() if k not in ("currentPricePerKwh","elements")}
    result["elements"]=[{**e,"restrictions":normalized_restrictions(e.get("restrictions"))} for e in t.get("elements") or []]
    return result
def site_grid_state(old,current):
    a=old.get("chargeTariffs") or [];b=current.get("chargeTariffs") or []
    ids=lambda rows:[t.get("chargeTariffId") for t in rows]
    if not a or not b or not all(ids(a)+ids(b)) or len(set(ids(a)))!=len(a) or len(set(ids(b)))!=len(b):
        return "grid_missing_or_ambiguous"
    sa=sorted(a,key=lambda t:t["chargeTariffId"]);sb=sorted(b,key=lambda t:t["chargeTariffId"])
    if canonical(sa)==canonical(sb):return "raw_identical"
    if canonical([tariff_policy(t) for t in sa])==canonical([tariff_policy(t) for t in sb]):return "policy_identical_metadata_or_null_shape"
    return "policy_changed"
def grid_valid(t,proof):
    if t.get("currency")!="EUR" or t.get("chargeTariffId")!=proof["chargeTariffId"]:return False
    elements=t.get("elements") or []
    if not elements:return False
    components=[p for e in elements for p in (e.get("priceComponents") or [])]
    # The five actual user evidences are pure-energy tariffs only. No extra
    # time windows or fees may be silently dropped from the complete policy.
    if any(normalized_restrictions(e.get("restrictions")) for e in elements):return False
    if len(components)!=1 or components[0].get("type")!="ENERGY":return False
    if sorted(proof.get("components",[]))!=["ENERGY"]:return False
    p=components[0].get("price")
    display=t.get("currentPricePerKwh")
    return (type(p) in (float,int) and math.isfinite(p) and abs(p-proof["rateEurPerKwh"])<1e-8
            and (display is None or (type(display) in (int,float) and math.isfinite(display) and abs(display-p)<1e-8)))
def uniquely(items,key,value): return [x for x in items if x.get(key)==value]
def tariff_scope(old,current,proof):
    a=uniquely(old.get("chargeTariffs") or [],"chargeTariffId",proof["chargeTariffId"])
    b=uniquely(current.get("chargeTariffs") or [],"chargeTariffId",proof["chargeTariffId"])
    return len(a)==len(b)==1 and grid_valid(a[0],proof) and grid_valid(b[0],proof) and canonical(tariff_policy(a[0]))==canonical(tariff_policy(b[0]))
def grid_summary(t):
    if not t:return None
    elements=t.get("elements") or []
    restrictions=[e.get("restrictions") for e in elements]
    return {"chargeTariffId":t.get("chargeTariffId"),"currency":t.get("currency"),"currentPricePerKwh":t.get("currentPricePerKwh"),
            "components":[p for e in elements for p in (e.get("priceComponents") or [])],
            "restrictions":restrictions,"policySha":sha(canonical(t).encode()),
            "tariffKeys":sorted(t)}
def grid_difference(old,current,proof):
    a=uniquely(old.get("chargeTariffs") or [],"chargeTariffId",proof["chargeTariffId"])
    b=uniquely(current.get("chargeTariffs") or [],"chargeTariffId",proof["chargeTariffId"])
    return {"oldMatches":len(a),"currentMatches":len(b),
            "oldLocationGrids":[grid_summary(t) for t in old.get("chargeTariffs") or []],
            "currentLocationGrids":[grid_summary(t) for t in current.get("chargeTariffs") or []],
            "old":grid_summary(a[0]) if len(a)==1 else None,
            "current":grid_summary(b[0]) if len(b)==1 else None,
            "oldPureEnergyScope":len(a)==1 and grid_valid(a[0],proof),
            "currentPureEnergyScope":len(b)==1 and grid_valid(b[0],proof),
            "policyIdentical":len(a)==len(b)==1 and canonical(tariff_policy(a[0]))==canonical(tariff_policy(b[0]))}
def economic_policy(t):
    return {k:v for k,v in tariff_policy(t).items() if k!="chargeTariffId"}
def matches_app_economics(t,proof):
    candidate_id=t.get("chargeTariffId")
    return bool(candidate_id) and grid_valid(t,{**proof,"chargeTariffId":candidate_id})
def rekey_equivalence(old,current,entry,proof,row,irve,raw_codes,station_keys):
    # Re-key only an exact user-evidenced homogeneous connector group, and
    # compare the whole economic policy. Unrelated power classes may evolve.
    old_grid=old.get("chargeTariffs") or [];new_grid=current.get("chargeTariffs") or []
    if not old_grid or not new_grid:return None,"no_grid"
    ids=lambda items:[t.get("chargeTariffId") for t in items]
    if not all(ids(old_grid)+ids(new_grid)) or len(set(ids(old_grid)))!=len(old_grid) or len(set(ids(new_grid)))!=len(new_grid):return None,"grid_ids_missing_or_duplicate"
    # The latest two actual site observations agree economically; no
    # unknown source-grid change is introduced by this review.
    old_policies={canonical(economic_policy(t)) for t in old_grid}
    new_policies={canonical(economic_policy(t)) for t in new_grid}
    if old_policies!=new_policies:return None,"latest_site_policy_changed"
    matches=[t for t in new_grid if matches_app_economics(t,proof)]
    old_matches=[t for t in old_grid if matches_app_economics(t,proof)]
    if not matches or not old_matches:return None,"proved_group_rate_no_longer_in_source"
    if len({canonical(economic_policy(t)) for t in matches+old_matches})!=1:return None,"same_rate_policy_conflict"
    # Reject another tariff with the same energy rate but different
    # components/restrictions; price alone cannot resolve such ambiguity.
    def advertises_rate(t):
        return t.get("currentPricePerKwh")==proof["rateEurPerKwh"] or any(
            x.get("type")=="ENERGY" and x.get("price")==proof["rateEurPerKwh"]
            for e in t.get("elements") or [] for x in e.get("priceComponents") or [])
    if any(advertises_rate(t) and not matches_app_economics(t,proof) for t in old_grid+new_grid):
        return None,"competing_same_rate_policy"
    raw_keys=[norm(e.get("evseId")) for e in current.get("evses") or []]
    if not raw_keys or not all(raw_keys) or len(raw_keys)!=len(set(raw_keys)) or set(raw_keys)!=station_keys[row[0]]:return None,"source_and_irve_inventory_not_bijective"
    if any(len(raw_codes[k])!=1 or len(irve[k])!=1 or irve[k][0][0][0]!=row[0] for k in raw_keys):return None,"source_or_irve_identity_collision"
    profiles={k:profile(irve[k][0][1]) for k in raw_keys}
    if not all(profiles.values()):return None,"incompatible_irve_profile"
    if set(current.get("connectorTypes") or [])!={p[0] for p in profiles.values()}:return None,"site_type_conflict"
    if current.get("maxPower")!=1000*max(p[1] for p in profiles.values()):return None,"site_power_conflict"
    k=norm(proof["evseId"]);p=profiles.get(k)
    if not p or abs(p[1]-proof["powerKw"])>1e-8:return None,"app_group_power_conflict"
    group={code for code,prof in profiles.items() if prof==p}
    mapped={norm(x["evseId"]) for x in entry["mappings"] if x["powerKw"]==proof["powerKw"] and x["rateEurPerKwh"]==proof["rateEurPerKwh"]}
    if not group<=mapped:return None,"group_not_fully_evidenced"
    return {"currentTariffIds":sorted(t["chargeTariffId"] for t in matches),
            "previousTariffIds":sorted(t["chargeTariffId"] for t in old_matches),
            "economicPolicySha":sha(canonical(economic_policy(matches[0])).encode()),
            "profile":p,"groupCount":len(group),
            "scope":"exact_app_same_complete_group_policy_rekey_review"},"economic_group_equivalent"
def active_irve(row,key):
    # When the live IRVE record explicitly identifies active PDCs, respect it.
    fields=[x for x in row[9:] if isinstance(x,dict) and isinstance(x.get("enServicePdcIds"),list)]
    return not fields or all(key in {norm(v) for v in x["enServicePdcIds"]} for x in fields)
def profile(group):
    if len(group)<=6:return None
    kind,power,desc=group[2],group[3],str(group[1])
    if type(power) not in (int,float) or not math.isfinite(power) or power<=0:return None
    if kind=="AC" and "Type 2" in desc:return "type2",power
    if kind=="DC" and "CCS" in desc:return "combo-ccs-eu",power
    return None

def main():
    raw=zip_member(Path("partial.zip"),PARTIAL_ZIP_SHA,"partial-source-locations.json.gz")
    assert sha(raw)==PARTIAL_GZIP_SHA
    source=json.loads(gzip.decompress(raw))
    coverage=source["coverage"]
    assert source["country"]=="FR" and source["mode"]=="partial_non_publishable" and source["checkpointReason"]=="coverage_incomplete"
    assert coverage["pagesRead"]==coverage["pagesExpected"]==3499
    assert coverage["completedOffsets"]==list(range(0,349900,100))
    assert coverage["duplicates"]==21 and coverage["terminalTotal"]-coverage["uniqueLocations"]==21
    locations=source["locations"]
    assert len(locations)==43192 and len({s["id"] for s in locations})==len(locations) and all(s["country"]=="FR" for s in locations)
    old=json.loads(gzip.decompress(zip_member(Path("previous.zip"),HISTORICAL_ZIP_SHA,"source-locations.json.gz")))
    assert old["country"]=="FR"
    manifest_bytes=Path("live/data-manifest.json").read_bytes()
    assert sha(manifest_bytes)==LIVE_MANIFEST_SHA
    manifest=json.loads(manifest_bytes)
    def read(rel):
        raw=Path("live",rel).read_bytes()
        assert sha(raw)==manifest["files"][rel],rel
        return json.loads(gzip.decompress(raw) if rel.endswith(".gz") else raw)
    national=read("runtime/data/v9/france-static/all.json.gz")
    review=read("snapshot-inputs/FR/irve-source-review.json.gz")
    held={r["offerId"] for r in review["platforms"]["electra"]["review"]}
    prefix="snapshot-inputs/FR/platforms/electra/"
    served_manifest=read(prefix+"manifest.json")
    offers=collections.defaultdict(list);offer_keys=collections.Counter();metadata_keys=collections.Counter();scope_metadata=collections.Counter()
    for tile in served_manifest["tiles"]:
        for o in read(prefix+tile["file"])["emspOffers"]:
            offer_keys.update(o.keys());metadata_keys.update((o.get("metadata") or {}).keys())
            if (o.get("metadata") or {}).get("verifiedScope"):scope_metadata[str((o.get("metadata") or {}).get("verifiedScope"))]+=1
            for code in o["evseIds"]:
                if key:=norm(code):offers[key].append((o["id"],o["id"] in held,(o.get("metadata") or {}).get("tariffAttributionEvidence"),(o.get("metadata") or {}).get("electraLocationId"),o.get("pricing")))
    irve=collections.defaultdict(list);station_keys=collections.defaultdict(set)
    for row in national:
        for group in row[8] or []:
            if len(group)<=6 or not isinstance(group[6],list):continue
            for code in group[6]:
                if key:=norm(code):
                    irve[key].append((row,group));station_keys[row[0]].add(key)
    raw_codes=collections.defaultdict(list);by_loc={s["id"]:s for s in locations}
    previous_locs=collections.defaultdict(list)
    for s in old["locations"]:previous_locs[s["id"]].append(s)
    for s in locations:
        for evse in s.get("evses") or []:
            if key:=norm(evse.get("evseId")):raw_codes[key].append((s,evse))
    counts=collections.Counter();group_counts=collections.Counter();admitted_grid=collections.Counter();admitted_scope=collections.Counter();positive=[];proof_report=[];group_candidates=[];changed_scope_rows=[];independent_anchor_rows=[]
    for key,rows in raw_codes.items():
        if len(rows)!=1:counts["source_code_collision"]+=1;continue
        if key not in irve:counts["no_exact_irve"]+=1;continue
        if len(irve[key])!=1:counts["irve_code_collision"]+=1;continue
        s,evse=rows[0];row,group=irve[key][0];p=profile(group)
        if not p:counts["incompatible_irve_profile"]+=1;continue
        operator_receipt=operator_proof(row,s,key)
        if not operator_receipt:counts["operator_conflict"]+=1;continue
        if distance(s,row)>10:counts["coordinate_conflict"]+=1;continue
        if not active_irve(row,key):counts["irve_not_active"]+=1;continue
        if p[0] not in (s.get("connectorTypes") or []):counts["location_profile_conflict"]+=1;continue
        if not isinstance(s.get("maxPower"),(int,float)) or s["maxPower"]<p[1]*1000:counts["location_power_conflict"]+=1;continue
        state_policy=source_status_policy(evse)
        if state_policy=="confirmed_nonactive":counts["source_status_confirmed_nonactive"]+=1;continue
        if state_policy=="unknown_no_availability_inference":counts["source_status_unknown_price_only"]+=1
        if operator_receipt!="exact_normalized_name":counts["operator_alias_identity_pass"]+=1
        counts["strict_identity_current"]+=1
        state="admitted" if any(not x[1] for x in offers[key]) else "held" if offers[key] else "missing"
        counts["strict_identity_"+state]+=1
        if state=="admitted":
            admitted=[x for x in offers[key] if not x[1]]
            prev=previous_locs.get(s["id"],[])
            scope=admitted[0][2] if len(admitted)==1 else "multiple_existing"
            scope=scope if scope in ("user_electra_app_verified_per_power","powerdot_verified_acdc_family_exact_evse_connector_kind") else ("multiple_existing" if scope=="multiple_existing" else "no_independent_scope_metadata")
            if len(admitted)!=1 or admitted[0][3]!=s["id"]:grid_state="published_location_changed_or_ambiguous"
            elif len(prev)!=1 or len([e for e in prev[0].get("evses") or [] if norm(e.get("evseId"))==key])!=1:grid_state="previous_source_identity_unproven"
            else:grid_state=site_grid_state(prev[0],s)
            admitted_grid[grid_state]+=1;admitted_scope[scope+":"+grid_state]+=1
            if scope in ('user_electra_app_verified_per_power','powerdot_verified_acdc_family_exact_evse_connector_kind') and len(admitted)==1 and admitted[0][3]==s['id']:
                independent_anchor_rows.append({'location':s['id'],'profile':p,'operator':(s.get('operator') or s.get('cpo') or {}).get('name'),'pdc':key,'grids':s.get('chargeTariffs') or [],'scope':scope})
            if scope in ("powerdot_verified_acdc_family_exact_evse_connector_kind","user_electra_app_verified_per_power") and grid_state=="policy_changed":
                changed_scope_rows.append({"pdc":key,"station":row[0],"name":s.get("name"),"location":s["id"],"profile":p,"sourceStatus":evse.get("status"),"scope":scope,"servedOfferId":admitted[0][0],"servedPricing":admitted[0][4],"oldGrids":[grid_summary(t) for t in prev[0].get("chargeTariffs") or []],"currentGrids":[grid_summary(t) for t in s.get("chargeTariffs") or []]})
            continue
        raw_keys=[norm(e.get("evseId")) for e in s.get("evses") or []]
        same_profiles={profile(g) for g in row[8] if len(g)>6 and any(norm(v) in station_keys[row[0]] for v in g[6] or [])}
        if (raw_keys and all(raw_keys) and len(raw_keys)==len(set(raw_keys)) and set(raw_keys)==station_keys[row[0]]
                and all(len(irve[k])==len(raw_codes[k])==1 for k in raw_keys)
                and len(same_profiles)==1 and p in same_profiles
                and s.get("connectorTypes")==[p[0]] and s.get("maxPower")==1000*p[1]
                and all(norm(e.get("physicalReference"))==norm(e.get("evseId")) for e in s.get("evses") or [])
                and s.get("chargeTariffs") and len({canonical({k:v for k,v in t.items() if k!="chargeTariffId"}) for t in s["chargeTariffs"]})==1):
            # Strong whole-group identity does not independently establish
            # the applicability of the provider's location-level tariff.
            group_counts["whole_group_identity_proven_scope_missing"]+=1
            group_candidates.append({"pdc":key,"station":row[0],"location":s["id"],"name":s.get("name"),"city":s.get("city"),"operator":(s.get("operator") or s.get("cpo") or {}).get("name"),"profile":p,"groupCount":len(raw_keys),"currentState":state,"grid":grid_summary(s["chargeTariffs"][0])})
        else:group_counts["group_identity_or_policy_not_proven"]+=1
    ledger=json.loads(Path("data/platforms/electra/verified-app-evse-tariff-map.json").read_bytes())
    for entry in ledger["verifiedLinks"]:
        for proof in entry["mappings"]:
            k=norm(proof["evseId"]);s=by_loc.get(entry["locationId"])
            old_rows=previous_locs.get(entry["locationId"],[])
            result="candidate"; difference=None; rekey=None;rekey_reason=None;sitechecks=None
            if not entry.get("verifiedForPublishedSource") or entry.get("requiresSourceTariffUnchanged") is not True or not re.fullmatch("[a-f0-9]{64}",entry.get("screenshotSha256") or ""):result="app_proof_not_valid"
            elif not s or len(old_rows)!=1:result="location_missing_or_ambiguous"
            elif len(raw_codes[k])!=1 or raw_codes[k][0][0]["id"]!=entry["locationId"] or len(irve[k])!=1:result="exact_identity_not_unique"
            elif not tariff_scope(old_rows[0],s,proof):
                difference=grid_difference(old_rows[0],s,proof)
                row,group=irve[k][0]
                rekey,rekey_reason=rekey_equivalence(old_rows[0],s,entry,proof,row,irve,raw_codes,station_keys)
                if rekey is None:result="complete_grid_changed_or_unproven"
            if result=="candidate":
                row,group=irve[k][0];p=profile(group);evse=raw_codes[k][0][1]
                sitechecks={"nameNormalized":label(s.get("name"))==label(entry["locationName"]),
                            "sourceCpo":label((s.get("cpo") or {}).get("name"))==label(entry["cpo"]),
                            "irveOperator":bool(operator_proof(row,s,k)),
                            "gps10m":distance(s,row)<=10,"profilePower":bool(p and abs(p[1]-proof["powerKw"])<=1e-8),
                            "profileType":bool(p and p[0] in (s.get("connectorTypes") or [])),
                            "irveActive":active_irve(row,k),"sourceNotConfirmedNonactive":source_status_policy(evse)!="confirmed_nonactive"}
                identity_details={"sourceName":s.get("name"),"appName":entry["locationName"],"sourceCpo":(s.get("cpo") or {}).get("name"),
                                  "sourceOperator":(s.get("operator") or {}).get("name"),"irveOperator":row[5],
                                  "distanceMeters":round(distance(s,row),2),"evseStatus":evse.get("status"),"availabilityDisposition":source_status_policy(evse),"operatorProof":operator_proof(row,s,k),"profile":p,
                                  "sourceAddress":s.get("address"),"sourcePostcode":s.get("postalCode"),"sourceCity":s.get("city"),
                                  "irveStationFields":row[:8]}
                if not all(sitechecks.values()):result="current_station_profile_not_proven"
                elif len(offers[k])>1:result="existing_offer_collision"
                elif any(not x[1] for x in offers[k]):result="already_admitted_preserve"
                else:
                    positive.append({"pdc":k,"station":row[0],"location":s["id"],"rateEurPerKwh":proof["rateEurPerKwh"],"screenshotSha256":entry["screenshotSha256"],"sourceStatus":evse.get("status"),"availabilityDisposition":source_status_policy(evse),"operatorProof":operator_proof(row,s,k),"currentState":"held" if offers[k] else "missing",
                                     **(rekey if rekey else {"tariffId":proof["chargeTariffId"],"completePolicySha":sha(canonical(uniquely(s["chargeTariffs"],"chargeTariffId",proof["chargeTariffId"])[0]).encode()),"scope":"exact_app_proof_same_complete_grid"})})
            proof_report.append({"pdc":k,"disposition":result,**({"economicEquivalence":rekey} if rekey else {}),**({"economicRekeyReason":rekey_reason} if rekey_reason else {}),**({"siteChecks":sitechecks,"identityDetails":identity_details} if sitechecks else {}),**({"gridDifference":difference} if difference else {})})
    anchor_index=collections.defaultdict(list)
    for a in independent_anchor_rows:
        for g in a["grids"]:
            if g.get("chargeTariffId"):anchor_index[g["chargeTariffId"]].append((a,g))
    reuse_counts=collections.Counter(); examples={}; same_id_operators=collections.Counter()
    for c in group_candidates:
        g=by_loc[c["location"]]["chargeTariffs"][0];matches=anchor_index.get(g["chargeTariffId"],[])
        exact=[(a,h) for a,h in matches if canonical(economic_policy(g))==canonical(economic_policy(h))]
        same_operator=[(a,h) for a,h in exact if label(c["operator"])==label(a["operator"])]
        same_profile=[(a,h) for a,h in same_operator if c["profile"]==a["profile"]]
        same_loc=[(a,h) for a,h in same_profile if c["location"]==a["location"]]
        reuse_counts.update({"same_id":bool(matches),"same_id_economic_profile":bool(exact),"same_id_economic_same_operator":bool(same_operator),"same_id_economic_same_operator_profile":bool(same_profile),"same_location":bool(same_loc)})
        if matches:same_id_operators[c["operator"]]+=1
        sig=(c["operator"],tuple(c["profile"]),g["chargeTariffId"]);ex=examples.setdefault(sig,{"candidateRows":0,"locations":set(),"example":c})
        ex["candidateRows"]+=1;ex["locations"].add(c["location"])
    example_summary=[{**x,"locations":len(x["locations"])} for x in examples.values()]
    example_summary.sort(key=lambda x:(-x["candidateRows"],x["example"]["operator"]))
    # One current owner-observed app tariff for this exact station, all 8 connectors. No other location inherits it.
    loc="26ce6e96-0f3c-44a6-9f5f-62bcc9906452"; sid="FRATLPFR00252"; t_id="c003335b-cca3-4803-aafa-d8d77dadce29"
    expected={f"FRATLE1061{i}{j}" for i in range(1,5) for j in (1,2)}
    gifi=by_loc[loc]; members=[x for x in group_candidates if x["location"]==loc]
    assert gifi["name"]=="Arbent - GIFI Oyonnax" and label(gifi["address"])=="ruedetruchebanatte01100" and gifi["postalCode"]=="01100" and label(gifi["city"])=="arbent"
    assert label(gifi["operator"]["name"])=="atlantefrance" and label(gifi["cpo"]["name"])=="atlante"
    assert len(gifi["evses"])==8 and {norm(x["evseId"]) for x in gifi["evses"]}==expected
    assert len(gifi["chargeTariffs"])==1 and matches_app_economics(gifi["chargeTariffs"][0],{"rateEurPerKwh":0.54,"components":["ENERGY"]}) and gifi["chargeTariffs"][0]["chargeTariffId"]==t_id
    assert gifi["connectorTypes"]==["combo-ccs-eu"] and gifi["maxPower"]==600000 and station_keys[sid]==expected
    all_members=[]
    for key in sorted(expected):
        assert len(irve[key])==len(raw_codes[key])==1 and irve[key][0][0][0]==sid and raw_codes[key][0][0]["id"]==loc
        row,group=irve[key][0]; evse=raw_codes[key][0][1]
        assert profile(group)==("combo-ccs-eu",600) and operator_proof(row,gifi,key)=="exact_normalized_name" and distance(gifi,row)<=10 and active_irve(row,key)
        assert norm(evse["physicalReference"])==key and source_status_policy(evse)!="confirmed_nonactive"
        existing=offers[key]; assert len(existing)<=1
        status="held" if existing and existing[0][1] else "already_admitted" if existing else "missing"
        if status=="already_admitted":assert existing[0][3]==loc and all(r.get("pricePerKwh")==0.54 for r in existing[0][4]["rules"])
        all_members.append({"pdc":key,"status":status,"irveStation":row[0],"irveName":row[1],"irveAddress":row[2],"irveOperator":row[5],"irveCoordinates":row[3:5],"sourceEvseId":evse["evseId"],"distanceM":round(distance(gifi,row),3),"connector":"combo-ccs-eu","powerKw":600,"availabilityNotPublished":True})
    gifi_receipt={"schemaVersion":1,"scope":"owner_app_verified_whole_station_homogeneous_ccs600","evidenceSha256":["df7a683c3c3be88291644c3f37ea26f5250e73e02e5505bb0058ef9a222d2cd5","5edce84605ddc6309686a500a0c834fd16a45202239d998fe2698fe86311e02f"],"sourceArtifactId":17670985073,"sourceRunId":51341324432,"sourceGzipSha256":PARTIAL_GZIP_SHA,"sourceGeneratedAt":source["generatedAt"],"liveRevision":LIVE_REV,"liveManifestSha":LIVE_MANIFEST_SHA,"locationId":loc,"stationId":sid,"sourceName":gifi["name"],"address":"Rue de Truchebanatte 01100 Arbent","operator":"Atlante France","connector":"combo-ccs-eu","powerKw":600,"groupCount":8,"tariffId":t_id,"tariff":gifi["chargeTariffs"][0],"memberProofs":all_members,"publicationScope":"only exact independently verified 8 IRVE connector prices; no availability, no other site; never wholesale partial replacement"}
    loc2="152e77f3-cd54-4a95-b1fa-010838332bfd"; sid2="FRALLPGO000602"; t_id2="1d305b8c-e8e7-427b-ae48-45be1243d9d3"
    expected2={f"FRALLEGO60017{i}{j}" for i in (3,4) for j in (1,2)}
    albi=by_loc[loc2]
    assert albi["name"]=="Allego - Burger King Albi Le Séquestre" and label(albi["address"])=="2ruedebourdes" and albi["postalCode"]=="81000" and label(albi["city"])=="albi"
    assert label(albi["operator"]["name"])==label(albi["cpo"]["name"])=="allego"
    assert len(albi["evses"])==4 and {norm(x["evseId"]) for x in albi["evses"]}==expected2
    assert len(albi["chargeTariffs"])==1 and matches_app_economics(albi["chargeTariffs"][0],{"rateEurPerKwh":0.45,"components":["ENERGY"]}) and albi["chargeTariffs"][0]["chargeTariffId"]==t_id2
    assert albi["connectorTypes"]==["combo-ccs-eu"] and albi["maxPower"]==200000 and station_keys[sid2]==expected2
    albi_members=[]
    for key in sorted(expected2):
        assert len(irve[key])==len(raw_codes[key])==1 and irve[key][0][0][0]==sid2 and raw_codes[key][0][0]["id"]==loc2
        row,group=irve[key][0]; evse=raw_codes[key][0][1]
        assert profile(group)==("combo-ccs-eu",200) and operator_proof(row,albi,key)=="exact_normalized_name" and distance(albi,row)<=10 and active_irve(row,key)
        assert norm(evse["physicalReference"])==key and source_status_policy(evse)!="confirmed_nonactive"
        existing=offers[key]; assert len(existing)<=1
        status="held" if existing and existing[0][1] else "already_admitted" if existing else "missing"
        if status=="already_admitted":assert existing[0][3]==loc2 and all(r.get("pricePerKwh")==0.45 for r in existing[0][4]["rules"])
        albi_members.append({"pdc":key,"status":status,"irveStation":row[0],"irveName":row[1],"irveAddress":row[2],"irveOperator":row[5],"irveCoordinates":row[3:5],"sourceEvseId":evse["evseId"],"distanceM":round(distance(albi,row),3),"connector":"combo-ccs-eu","powerKw":200,"availabilityNotPublished":True})
    albi_receipt={**gifi_receipt,"scope":"owner_app_reported_exact_station_homogeneous_ccs200_with_complete_raw_tariff","evidenceSha256":[],"locationId":loc2,"stationId":sid2,"sourceName":albi["name"],"address":"2 Rue de Bourdes 81000 Albi","operator":"Allego","powerKw":200,"groupCount":4,"tariffId":t_id2,"tariff":albi["chargeTariffs"][0],"memberProofs":albi_members,"publicationScope":"only exact independently verified 4 IRVE connector prices; no availability, no other site; never wholesale partial replacement"}
    Path("electra-albi-scoped-receipt.json").write_text(json.dumps(albi_receipt,ensure_ascii=False,sort_keys=True)+"\n")
    Path("electra-gifi-scoped-receipt.json").write_text(json.dumps(gifi_receipt,ensure_ascii=False,sort_keys=True)+"\n")
    # Approved tariff-equivalence for a fully homogeneous whole station with one complete pure-energy grid.
    # Source location has exactly the same inventory and one kind/power; we do NOT infer availability or other locations.
    grouped_receipts=[];grouped_held=[]
    for loc,group_rows in sorted(collections.defaultdict(list, {k:[v for v in group_candidates if v["location"]==k] for k in {v["location"] for v in group_candidates}}).items()):
        x=by_loc[loc]; sid=group_rows[0]["station"]; p=group_rows[0]["profile"]; grids=x.get("chargeTariffs") or []
        if len(grids)!=1 or not matches_app_economics(grids[0],{"rateEurPerKwh":grids[0].get("currentPricePerKwh"),"components":["ENERGY"]}):
            grouped_held.append({"location":loc,"name":x["name"],"reason":"complete_pure_energy_policy_not_proven","candidateCount":len(group_rows)});continue
        rate=grids[0]["currentPricePerKwh"]
        raw_keys=[norm(e.get("evseId")) for e in x["evses"]]
        if not raw_keys or not all(raw_keys) or len(raw_keys)!=len(set(raw_keys)) or set(raw_keys)!=station_keys[sid] or x["connectorTypes"]!=[p[0]] or x["maxPower"]!=1000*p[1]:
            grouped_held.append({"location":loc,"name":x["name"],"reason":"group_inventory_profile_conflict","candidateCount":len(group_rows)});continue
        proofs=[];conflict=False;eligible=[];all_site_members=[]
        for key in sorted(raw_keys):
            if len(irve[key])!=1 or len(raw_codes[key])!=1 or irve[key][0][0][0]!=sid or raw_codes[key][0][0]["id"]!=loc:
                conflict=True;break
            row,g=irve[key][0];e=raw_codes[key][0][1]
            if profile(g)!=p or not operator_proof(row,x,key) or distance(x,row)>10 or norm(e["physicalReference"])!=key:
                conflict=True;break
            st=source_status_policy(e);active=active_irve(row,key)
            if len(offers[key])>1:
                conflict=True;break
            incumbent=offers[key][0] if offers[key] else None
            status="held" if incumbent and incumbent[1] else "already_admitted" if incumbent else "missing"
            if incumbent and (incumbent[3]!=loc or not incumbent[4] or not all(r.get("pricePerKwh")==rate and not any(r.get(k,0) for k in ("chargePerMinute","connectionFee","idlePerMinute","afterMinutesRate","congestionTimePerMinute")) and not r.get("ocpiDurationBands") and not r.get("ocpiCongestionDurationBands") for r in incumbent[4].get("rules",[]))):
                conflict=True;break
            proof={"pdc":key,"status":status,"irveStation":row[0],"irveName":row[1],"irveAddress":row[2],"irveOperator":row[5],"irveCoordinates":row[3:5],"sourceEvseId":e["evseId"],"distanceM":round(distance(x,row),3),"connector":p[0],"powerKw":p[1],"availabilityNotPublished":True,"confirmedNonActive":st=="confirmed_nonactive","irveActive":active}
            all_site_members.append(proof)
            if st!="confirmed_nonactive" and active and status=="missing": eligible.append(proof)
        if conflict:
            grouped_held.append({"location":loc,"name":x["name"],"reason":"member_identity_or_existing_policy_conflict","candidateCount":len(group_rows)});continue
        if not eligible:
            grouped_held.append({"location":loc,"name":x["name"],"reason":"no_new_eligible_member","candidateCount":len(group_rows)});continue
        user_hashes=gifi_receipt["evidenceSha256"] if loc==gifi_receipt["locationId"] else []
        grouped_receipts.append({"schemaVersion":1,"scope":"owner_approved_homogeneous_single_complete_tariff_group","evidenceSha256":user_hashes,"sourceArtifactId":17670985073,"sourceRunId":51341324432,"sourceGzipSha256":PARTIAL_GZIP_SHA,"sourceGeneratedAt":source["generatedAt"],"liveRevision":LIVE_REV,"liveManifestSha":LIVE_MANIFEST_SHA,"locationId":loc,"stationId":sid,"sourceName":x["name"],"address":x["address"],"operator":(x.get("operator") or x.get("cpo"))["name"],"cpo":x["cpo"]["name"],"sourceCoordinates":[x["coordinates"]["latitude"],x["coordinates"]["longitude"]],"connector":p[0],"powerKw":p[1],"groupCount":len(raw_keys),"tariffId":grids[0]["chargeTariffId"],"tariff":grids[0],"memberProofs":all_site_members,"eligibleMembers":[z["pdc"] for z in eligible],"publicationScope":"homogeneous complete single-grid exact source/IRVE group; no individual status inference, no other location"})
    for group in grouped_receipts:print("homogeneousGroup",json.dumps(group,ensure_ascii=False,sort_keys=True))
    print("homogeneousSummary",json.dumps({"held":grouped_held,"groups":len(grouped_receipts),"eligible":sum(len(x["eligibleMembers"]) for x in grouped_receipts)},ensure_ascii=False,sort_keys=True))
    Path("electra-homogeneous-scoped-receipt.json").write_text(json.dumps({"groups":grouped_receipts,"held":grouped_held,"eligible":sum(len(x["eligibleMembers"]) for x in grouped_receipts)},ensure_ascii=False,sort_keys=True)+"\n")
    report={"schemaVersion":1,"mode":"read_only_additive_review","publicationAllowed":False,"operatorAliasEvidence":{"powerdot_france_verified_legal_brand":["https://www.powerdot.eu/fr/confidentialite","https://annuaire-entreprises.data.gouv.fr/entreprise/891118473"]},"sourceRunId":51341324432,"partialArtifactId":17670985073,"partialSha256":PARTIAL_GZIP_SHA,"sourceGeneratedAt":source["generatedAt"],"liveRevision":LIVE_REV,"liveManifestSha":LIVE_MANIFEST_SHA,"coverage":{k:v for k,v in coverage.items() if k!="completedOffsets"},"sourceLocationCount":len(locations),"sourceEvseCount":sum(len(s.get("evses") or []) for s in locations),"strictIdentityCounts":dict(counts),"groupReviewCounts":dict(group_counts),"groupReviewCandidates":group_candidates,"gifiReceipt":gifi_receipt,"albiReceipt":albi_receipt,"scopeAnchorReuse":dict(reuse_counts),"scopeAnchorReuseOperators":dict(same_id_operators),"representativeExamples":example_summary,"groupReviewOperators":dict(collections.Counter(x["operator"] for x in group_candidates)),"servedOfferKeys":dict(offer_keys),"servedMetadataKeys":dict(metadata_keys),"servedVerifiedScope":dict(scope_metadata),"admittedGridComparison":dict(admitted_grid),"admittedScopeAndGridComparison":dict(admitted_scope),"changedPriorIndependentScopeRows":changed_scope_rows,"appProofReview":proof_report,"additiveCandidates":positive}
    Path("electra-partial-review.json").write_text(json.dumps(report,ensure_ascii=False,sort_keys=True)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("additiveCandidates","groupReviewCandidates")},ensure_ascii=False,sort_keys=True))
    print("additiveCandidates",len(positive))

if __name__=="__main__":main()

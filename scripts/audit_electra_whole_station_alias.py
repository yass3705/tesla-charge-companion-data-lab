#!/usr/bin/env python3
"""Offline exact whole-station matching of homogeneous pricing groups where codes differ.
No remote provider requests, no assumed individual code mapping, no group availability inference.
"""
import collections,gzip,json,math,re,sys,unicodedata
from pathlib import Path
import audit_electra_latest_partial as a
LIVE="e7fbb141a3b6d3c5dc239aed57183367051da9f8"
MANIFEST="3fe44060c7ba9a0218f69bae180a26cb6760411bf6668746661b2bb5fc610245"
def tokens(x):
    return re.findall(r"[a-z0-9]+",unicodedata.normalize("NFKD",str(x or "").casefold()).encode("ascii","ignore").decode())
def names(x,ops):
    v=tokens(x); variants={tuple(v)}
    for o in ops:
        if o and v[:len(o)]==o and len(v)>len(o):variants.add(tuple(v[len(o):]))
    return {x for x in variants if len(x)>=2 and len("".join(x))>=8}
def addresses(x,city):
    v=tokens(x); c=tokens(city)
    vals={tuple(v)}
    while v:
        if v[-1]=="france" or re.fullmatch(r"[0-9]{5}",v[-1]):v=v[:-1]
        elif c and v[-len(c):]==c:v=v[:-len(c)]
        else:break
        vals.add(tuple(v))
    return {p for p in vals if len(p)>=3 and len("".join(p))>=10}
def compact(x):
    if not isinstance(x,str):return ""
    q=unicodedata.normalize("NFKC",x).upper()
    if not re.fullmatch(r"[A-Z0-9 .*/:_-]+",q):return ""
    y=re.sub(r"[ .*/:_-]","",q)
    return y if re.fullmatch(r"FR[A-Z0-9]{6,}",y) else ""
def country_prefix_zunder(x):
    if not isinstance(x,str):return ''
    q=unicodedata.normalize('NFKC',x).upper()
    if not re.fullmatch(r'[A-Z0-9 .*/:_-]+',q):return ''
    key=re.sub(r'[ .*/:_-]','',q)
    return 'FR'+key[2:] if re.fullmatch(r'ESZUNEFR[0-9]{4}ER[0-9]{2}',key) else ''
def spatial(lat,lon):return int(math.floor(lat*1000)),int(math.floor(lon*1000))
def coordinate(s):
    c=s.get("coordinates") or {};lat=c.get("latitude");lon=c.get("longitude")
    return (lat,lon) if all(type(v) in (float,int) and math.isfinite(v) for v in (lat,lon)) else None
def candidate_identity(source,row):
    sops=[tokens((source.get(k) or {}).get("name")) for k in ("operator","cpo")]
    ops=sops+[tokens(row[5])]
    # exact CPO/operator label or the independently verified FRPD1 legal alias.
    if not a.operator_proof(row,source,str(row[0])):return False
    if a.distance(source,row)>10:return False
    if not names(source.get("name"),ops)&names(row[1],ops):return False
    if not addresses(source.get("address"),source.get("city"))&addresses(row[2],source.get("city")):return False
    return True
def main():
    raw=a.zip_member(Path("partial.zip"),a.PARTIAL_ZIP_SHA,"partial-source-locations.json.gz")
    assert a.sha(raw)==a.PARTIAL_GZIP_SHA
    source=json.loads(gzip.decompress(raw));assert source["country"]=="FR" and source["mode"]=="partial_non_publishable"
    locs=source["locations"];assert len(locs)==43192 and len({l["id"] for l in locs})==len(locs)
    old=json.loads(gzip.decompress(a.zip_member(Path("previous.zip"),a.HISTORICAL_ZIP_SHA,"source-locations.json.gz")))
    old_locs=collections.defaultdict(list)
    for l in old["locations"]:old_locs[l["id"]].append(l)
    mfraw=Path("live/data-manifest.json").read_bytes();assert a.sha(mfraw)==MANIFEST
    mf=json.loads(mfraw)
    def read(rel):
        raw=Path("live",rel).read_bytes();assert a.sha(raw)==mf["files"][rel],rel
        return json.loads(gzip.decompress(raw) if rel.endswith(".gz") else raw)
    national=read("runtime/data/v9/france-static/all.json.gz");review=read("snapshot-inputs/FR/irve-source-review.json.gz");held={r["offerId"] for r in review["platforms"]["electra"]["review"]}
    prefix="snapshot-inputs/FR/platforms/electra/";idx=read(prefix+"manifest.json");offers=collections.defaultdict(list)
    for t in idx["tiles"]:
        for o in read(prefix+t["file"])["emspOffers"]:
            for c in o["evseIds"]:
                if key:=compact(c):offers[key].append((o["id"],o["id"] in held,o.get("metadata",{}).get("electraLocationId"),o.get("pricing")))
    code_to_rows=collections.defaultdict(list);stations=collections.defaultdict(list);grid=collections.defaultdict(list);national_codes=collections.defaultdict(list)
    for row in national:
        stations[row[0]].append(row)
        if all(type(v) in (int,float) and math.isfinite(v) for v in row[3:5]):grid[spatial(*row[3:5])].append(row)
        for g in row[8] or []:
            if len(g)<7:continue
            for raw in g[6] or []:
                if k:=compact(raw):code_to_rows[k].append((row,g,raw));national_codes[row[0]].append(k)
    historical=collections.defaultdict(set)
    for p in [Path("data/platforms/electra/irve-associations-batch-01.json")]+list(Path("data/platforms/electra/irve-association-batches").glob("*.json")):
        d=json.loads(p.read_bytes()); cols=d.get("evidenceColumns"); i=cols.index("electraLocationId") if cols else 0;j=cols.index("nationalEvseIds") if cols else 2
        for r in d["associations"]:
            historical[r[i]].update(x for z in r[j] if (x:=compact(z)))
    source_codes=collections.defaultdict(set);prefix_codes=collections.defaultdict(set);pairs={};reverse=collections.defaultdict(set);counts=collections.Counter();reason=collections.Counter();examples=collections.defaultdict(list)
    for s in locs:
        for evse in s.get("evses") or []:
            for v in (evse.get("evseId"),evse.get("physicalReference")):
                if k:=compact(v):source_codes[k].add(s["id"])
                if k:=country_prefix_zunder(v):prefix_codes[k].add(s["id"])
        c=coordinate(s)
        if c is None:continue
        lat,lon=spatial(*c);matches=[]
        for i in range(-1,2):
            for j in range(-1,2):
                for row in grid[lat+i,lon+j]:
                    if candidate_identity(s,row):matches.append(row)
        if len(matches)==1:
            pairs[s["id"]]=matches[0]
            reverse[matches[0][0]].add(s["id"])
        else:counts["no_exact_site" if not matches else "ambiguous_exact_site"]+=1
    qualified=[]
    for s in locs:
        if s["id"] not in pairs:continue
        row=pairs[s["id"]];sid=row[0]
        if len(stations[sid])!=1 or len(reverse[sid])!=1:counts["competing_source_or_national_site"]+=1;continue
        codes=national_codes[sid];members=s.get("evses") or [];src_id_codes=[compact(e.get("evseId")) for e in members]
        if not codes or not members or len(codes)!=len(set(codes)) or len(codes)!=len(members) or not all(len(code_to_rows[k])==1 for k in codes):counts["group_inventory_conflict"]+=1;continue
        if all(src_id_codes) and len(set(src_id_codes))==len(src_id_codes) and set(src_id_codes)==set(codes):counts["already_exact_codes"]+=1;continue
        profiles={a.profile(code_to_rows[k][0][1]) for k in codes}
        if len(profiles)!=1 or None in profiles:counts["mixed_or_unsupported_national_profile"]+=1;continue
        p=next(iter(profiles))
        if s.get("connectorTypes")!=[p[0]] or s.get("maxPower")!=p[1]*1000:counts["source_profile_conflict"]+=1;continue
        grids=s.get("chargeTariffs") or []
        if len(grids)!=1 or type(grids[0].get("currentPricePerKwh")) not in (int,float) or not a.matches_app_economics(grids[0],{"rateEurPerKwh":grids[0].get("currentPricePerKwh"),"components":["ENERGY"]}):counts["mixed_or_nonpure_grid"]+=1;continue
        rate=grids[0]["currentPricePerKwh"]
        competing=False;known=set();physical_exact=set()
        for e in members:
            for field in ("evseId","physicalReference"):
                k=compact(e.get(field))
                if not k:continue
                if len(source_codes[k])>1 or (k in code_to_rows and (len(code_to_rows[k])!=1 or code_to_rows[k][0][0][0]!=sid)):
                    competing=True
                if k in codes:
                    known.add(k)
                    if field=="physicalReference":physical_exact.add(k)
        historical_codes=historical[s["id"]]
        old_rows=old_locs[s["id"]]
        old_codes={compact(e.get("evseId")) for prev in old_rows for e in prev.get("evses") or []}
        if any(len(code_to_rows[k])!=1 or code_to_rows[k][0][0][0]!=sid for k in historical_codes|old_codes if k in code_to_rows):
            competing=True
        if competing:counts["conflicting_exact_source_or_historical_identity"]+=1;continue
        transformed=[country_prefix_zunder(e.get('evseId')) for e in members]
        prefix_exact=bool(all(transformed) and len(set(transformed))==len(members) and set(transformed)==set(codes) and all(prefix_codes[k]=={s['id']} and len(code_to_rows[k])==1 for k in transformed) and a.label((s.get('operator') or s.get('cpo'))['name'])=='zunder' and a.label(row[5])=='zunder')
        if any(transformed) and not prefix_exact:counts['zunder_prefix_set_disagreement']+=1;continue
        # A known nonoperational source unit cannot be assigned to an anonymous target subset.
        # Hold the whole unresolved group instead of inferring which PDC is broken.
        if any(a.source_status_policy(e)=="confirmed_nonactive" for e in members):counts["nonactive_unresolved_group"]+=1;continue
        if any(not a.active_irve(row,a.norm(code_to_rows[k][0][2])) for k in codes):counts["national_nonactive_group"]+=1;continue
        pending=[];conflict=False;all_members=[]
        for k in sorted(codes):
            rows=offers[k]
            if len(rows)>1:conflict=True;break
            incumbent=rows[0] if rows else None
            if incumbent and (incumbent[2]!=s["id"] or not incumbent[3] or not incumbent[3].get("rules") or not all(z.get("pricePerKwh")==rate and not any(z.get(q,0) for q in ("chargePerMinute","connectionFee","idlePerMinute","afterMinutesRate","congestionTimePerMinute")) and not z.get("ocpiDurationBands") and not z.get("ocpiCongestionDurationBands") for z in incumbent[3]["rules"])):
                conflict=True;break
            status="held" if incumbent and incumbent[1] else "already_admitted" if incumbent else "missing"
            member={"pdc":k,"irveRawCode":code_to_rows[k][0][2],"status":status,"connector":p[0],"powerKw":p[1],"irveActive":True,"availabilityNotPublished":True}
            all_members.append(member)
            if status=="missing":pending.append(k)
        if conflict:counts["existing_offer_conflict"]+=1;continue
        if not pending:counts["all_existing_or_held"]+=1;continue
        # Count only as a site tariff, not per-source-PDC identity mapping.
        classification="country_prefix_only_exact_full_set_not_physical_claim" if prefix_exact else "all_physical_refs_exact" if physical_exact==set(codes) else "some_exact_code_or_physical_ref" if known else "historical_site_association" if historical_codes and set(codes)==historical_codes else "old_source_code_overlap" if set(codes)&old_codes else "no_exact_current_code"
        counts["qualified_groups"]+=1;counts["qualified_missing_pdcs"]+=len(pending);reason[classification]+=len(pending)
        receipt={"scope":"owner_approved_homogeneous_no_physical_mapping","sourceRunId":51341324432,"sourceArtifactId":17670985073,"sourceGzipSha256":a.PARTIAL_GZIP_SHA,"sourceGeneratedAt":source["generatedAt"],"liveRevision":LIVE,"liveManifestSha":MANIFEST,"locationId":s["id"],"stationId":sid,"sourceName":s["name"],"sourceAddress":s["address"],"sourceOperator":(s.get("operator") or s.get("cpo"))["name"],"cpo":s["cpo"]["name"],"sourceCoordinates":list(coordinate(s)),"irveName":row[1],"irveAddress":row[2],"irveOperator":row[5],"irveCoordinates":row[3:5],"distanceM":round(a.distance(s,row),3),"sourceGroupCount":len(members),"connector":p[0],"powerKw":p[1],"tariff":grids[0],"memberProofs":all_members,"eligibleMembers":pending,"codeEvidenceClass":classification,"countryPrefixNormalizedSet":sorted(transformed) if prefix_exact else [],"exactCurrentOverlap":sorted(known),"historicSiteMapOverlap":sorted(historical_codes&set(codes)),"priorSourceCodeOverlap":sorted(old_codes&set(codes)),"sourceUnits":[{"id":e.get("id"),"evseId":e.get("evseId"),"physicalReference":e.get("physicalReference")} for e in members],"physicalCorrespondenceInferred":False,"availabilityInferred":False}
        qualified.append(receipt)
        if len(examples[classification])<2:examples[classification].append({"station":sid,"name":s["name"],"power":p[1],"rate":rate,"count":len(pending),"sourceCount":len(members)})
    report={"scope":"offline_review_no_publication","counts":dict(counts),"codeClasses":dict(reason),"examples":dict(examples),"groups":qualified}
    Path("electra-generalized-station-review.json").write_text(json.dumps(report,ensure_ascii=False,sort_keys=True)+"\n")
    print("generalizedSummary",json.dumps({k:v for k,v in report.items() if k!="groups"},ensure_ascii=False,sort_keys=True))
    for g in qualified[:12]:print("generalizedGroup",json.dumps(g,ensure_ascii=False,sort_keys=True))
if __name__=="__main__":main()

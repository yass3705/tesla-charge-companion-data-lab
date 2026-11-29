#!/usr/bin/env python3
"""Read-only multicountry discovery across tracked source and runtime data."""
import argparse, gzip, hashlib, json, re, subprocess, sys
from pathlib import Path
from collections import defaultdict, Counter
ROOT=Path(__file__).resolve().parents[1]
PLAN=ROOT/"migration/v9/g2-multicountry-inventory-request.json"
def dump(path,d):path.write_text(json.dumps(d,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
COUNTRIES={"france":"FR","fr":"FR","italy":"IT","italia":"IT","it":"IT","switzerland":"CH","swiss":"CH","ch":"CH","germany":"DE","de":"DE","spain":"ES","es":"ES","netherlands":"NL","nl":"NL","uk":"GB","gb":"GB","morocco":"MA","ma":"MA","belgium":"BE","be":"BE","luxembourg":"LU","lu":"LU"}
def country(v):
    return COUNTRIES.get(v.strip().lower()) if isinstance(v,str) else None
def identity(v):
    if not isinstance(v,str) or not re.fullmatch(r"[A-Za-z0-9À-ž][A-Za-z0-9À-ž .&'()+_/-]{1,79}",v):return None
    if "/" in v or re.search(r"(?i)token|secret|password|bearer|https?|@|[0-9a-f]{24}",v):return None
    return v
def families(path,names):
    normalized=re.sub(r"[^a-z0-9]+","_",path.lower())
    return [x for x in names if re.search(r"(?<![a-z0-9])"+re.escape(x)+r"(?![a-z0-9])",normalized)]
def path_country(path):
    return sorted({COUNTRIES[x] for x in re.split(r"[^a-z0-9]+",path.lower()) if x in COUNTRIES})
def inspect(doc):
    # Only explicit operator fields; generic names allowed in source-list context.
    seen=defaultdict(set); rootcountries=set(); roles=set()
    def walk(v, inherited=(), source=False):
        if isinstance(v,list):
            for x in v:walk(x,inherited,source)
        elif isinstance(v,dict):
            cs=set()
            for k in ("country","countryCode","country_code","countries"):
                x=v.get(k);xs=x if isinstance(x,list) else [x]
                cs.update(c for c in map(country,xs) if c)
            if cs:rootcountries.update(cs)
            scope=cs or set(inherited)
            for k in ("operator","operatorName","operator_name","cpo","cpoName","provider","operatorIds","party_id","partyId")+(("name",) if source else ()):
                x=v.get(k);xs=x if isinstance(x,list) else [x]
                for n in map(identity,xs):
                    if n:seen[n].update(scope)
            for k in ("pricingScope","channel","offerType"):
                n=identity(v.get(k))
                if n:roles.add(n)
            for k,x in v.items():
                if isinstance(x,(dict,list)):
                    if k in ("countryPayloads","provenanceByCountry") and isinstance(x,dict):
                        for c,y in x.items():walk(y,(country(c),) if country(c) else scope)
                    else:walk(x,scope,k=="sources")
    walk(doc)
    return {k:sorted(v) for k,v in sorted(seen.items())},sorted(rootcountries),sorted(roles)
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    plan=json.loads(PLAN.read_text());registry=json.loads((ROOT/"v9_rebuild/sources.json").read_text())["sources"]
    rows=[];by_family=defaultdict(list);by_identity=defaultdict(set)
    tracked=subprocess.check_output(["git","ls-files","-z"],cwd=ROOT).decode().split("\0")
    for p in sorted(x for x in tracked if x.startswith(("data/","v9-production-runtime/data/v9/")) and x.endswith((".json",".json.gz"))):
        f=ROOT/p; fam=families(p,plan["knownFamilies"]);cs=path_country(p);row={"path":p,"bytes":f.stat().st_size,"pathCountryHints":cs,"familyHints":fam}
        # Preserve visibility of every candidate, but avoid duplicated tiled, shard and bulk national/eMSP payloads.
        composite=any(x in p for x in ("validated_runtime/italy-offers","germany_non_tesla_catalog_staging_direct_cpo","netherlands_dotnl/normalized","uk_validated_open_feeds","switzerland_public_charging_v9","belgium/additional/canonical"))
        skip=bool(re.search(r"/(tiles|pages|shards|checkpoints|history|runtime)/|/tile_|/t_[0-9]|electroverse|electra/france|irve",p,re.I)) and not composite
        if skip:row["status"]="indexed_bulk_or_duplicate_not_parsed"
        elif f.stat().st_size>60_000_000:row["status"]="indexed_size_limit"
        else:
            try:
                if p.endswith(".gz"):
                    with gzip.open(f,"rb") as stream:raw=stream.read(100_000_001)
                else:raw=f.read_bytes()
                if len(raw)>100_000_000:row["status"]="indexed_expansion_limit"
                else:
                    d=json.loads(raw);ids,explicit,roles=inspect(d);row.update(status="parsed",explicitCountries=explicit,identities=ids,scopeLabels=roles)
                    for n,c in ids.items():by_identity[n].update(c)
            except Exception as e:row.update(status="parse_failed",exceptionType=type(e).__name__)
        for name in fam:by_family[name].append({"path":p,"countryHints":cs,"explicitCountries":row.get("explicitCountries",[]),"status":row["status"]})
        rows.append(row)
    reg=[{"id":x["id"],"module":x["module"],"familyHints":families(x["id"],plan["knownFamilies"]),"handoff":x.get("github_handoff"),"unification":x.get("unification")} for x in registry]
    # Explicit identity matches are candidates, not evidence that operator/channel is the same.
    identities=[{"identity":n,"explicitCountries":sorted(c)} for n,c in sorted(by_identity.items()) if len(c)>1]
    result={"registryCount":len(reg),"fileCount":len(rows),"fileStatusCounts":dict(Counter(x["status"] for x in rows)),"familyCandidates":dict(by_family),"multiCountryIdentityCandidates":identities,"supplierCalls":0,"publication":False,"runtimeAdmission":False}
    dump(out/"inventory.json",{"registry":reg,"files":rows});dump(out/"summary.json",result)
    print(json.dumps({"registryCount":len(reg),"fileCount":len(rows),"fileStatusCounts":result["fileStatusCounts"],"familyCount":len(by_family),"multiCountryIdentityCount":len(identities),"supplierCalls":0}))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)

#!/usr/bin/env python3
"""Read-only composite identity, tariff-scope and renewal audit."""
import argparse, gzip, hashlib, json, os, re, subprocess, sys
from pathlib import Path
from collections import defaultdict, Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_g2_final_six_batch import archive,need,read,write,sha
from scripts.v9_g2_multicountry_inventory import identity,country,families
PLAN=ROOT/"migration/v9/g2-multicountry-composite-review.json"
LIMIT=500_000_000
IDENTITY_FIELDS=("operator","operatorName","operator_name","cpo","cpoName","provider","operatorIds","party_id","partyId")
TARIFF_FIELDS=("tariff","tariffs","tariffIds","tariff_ids","price","pricePerKwh","pricePerKwhInclVat","pricing","directOffers","validatedDirectPricing","validatedV9Offer","emspOffers","subscriptionOffers")
SCOPE_FIELDS=("channel","pricingScope","offerType","verifiedScope","sourceType")
def scan(doc, country_hint):
    stats=defaultdict(Counter)
    scopes=defaultdict(set)
    keys=Counter()
    def walk(v, inherited=(), source=False, lineage=()):
        if isinstance(v,list):
            for x in v:walk(x,inherited,source,lineage)
        elif isinstance(v,dict):
            keys.update(v.keys())
            cs=set()
            for k in ("country","countryCode","country_code","countries"):
                x=v.get(k);xs=x if isinstance(x,list) else [x]
                cs.update(c for c in map(country,xs) if c)
            explicit=cs or set(inherited)
            labels=set()
            for k in IDENTITY_FIELDS+(("name",) if source else ()):
                x=v.get(k);xs=x if isinstance(x,list) else [x]
                labels.update(n for n in map(identity,xs) if n)
            local_scopes={n for n in (identity(v.get(k)) for k in SCOPE_FIELDS) if n}
            tariffs={k for k in TARIFF_FIELDS if k in v and v[k] not in (None,[],{}, "")}
            for label in labels:
                for c in explicit or {country_hint}:
                    k=(label,c)
                    stats[k]["identityNodes"]+=1
                    stats[k]["explicitCountryNodes" if explicit else "pathCountryOnlyNodes"]+=1
                    if tariffs:stats[k]["identityAndTariffSameNode"]+=1
                    if v.get("directOperatorOnly") is True:stats[k]["directOperatorOnlyNodes"]+=1
                    if v.get("directOperatorOnly") is False:stats[k]["directOperatorOnlyFalseNodes"]+=1
                    if tariffs and (v.get("directOperatorOnly") is True or any("direct" in s.lower() for s in local_scopes)):stats[k]["directLabelAndTariffSameNode"]+=1
                    scopes[k].update(local_scopes)
            for k,x in v.items():
                if isinstance(x,(dict,list)):walk(x,explicit,k=="sources",lineage)
    walk(doc)
    return [{"identity":k[0],"country":k[1],"counts":dict(v),"explicitScopeLabels":sorted(scopes[k])} for k,v in sorted(stats.items())], sorted(k for k in keys if k in IDENTITY_FIELDS+TARIFF_FIELDS+SCOPE_FIELDS)
def main(out):
    out.mkdir(parents=True,exist_ok=True);p=read(PLAN);a=p["artifact"]
    with archive(a["run"],a["head"],a["id"],a["sha"],a["bytes"]) as z:
        old=json.loads(z.read("result.json"))
        need(set(r["operator"] for r in old["rows"])==set(p["existingFamilies"]),"previous_family_scope")
        for r in old["rows"]:
            b=z.read(r["file"]);need(len(b)==r["bytes"] and sha(b)==r["sha256"],"previous_file_hash")
    rows=[];aggregate=defaultdict(Counter);proofs=defaultdict(set);all_scopes=defaultdict(set)
    for x in p["inputs"]:
        path=x["path"];r={"path":path,"countryHint":x["country"],"blob":x["blob"],"bytes":x["bytes"]}
        try:
            actual=subprocess.check_output(["git","rev-parse","HEAD:"+path],cwd=ROOT,text=True).strip()
            need(actual==x["blob"],"blob_identity")
            f=ROOT/path;need(f.stat().st_size==x["bytes"],"file_size")
            if x["bytes"]==0:r.update(status="empty_tracked_placeholder")
            else:
                if path.endswith(".gz"):
                    with gzip.open(f,"rb") as stream:raw=stream.read(LIMIT+1)
                else:raw=f.read_bytes()
                if len(raw)>LIMIT:r.update(status="expansion_limit",limit=LIMIT)
                else:
                    doc=json.loads(raw);identities,keys=scan(doc,x["country"]);del doc,raw
                    r.update(status="parsed",identityCount=len(identities),schemaFields=keys,identities=identities)
                    for i in identities:
                        k=(i["identity"],i["country"]);aggregate[k].update(i["counts"]);proofs[k].add(path);all_scopes[k].update(i["explicitScopeLabels"])
        except Exception as e:
            r.update(status="blocked",exceptionType=type(e).__name__)
            if isinstance(e,ValueError) and str(e) in ("blob_identity","file_size"):r["rule"]=str(e)
        rows.append(r);print(json.dumps({k:v for k,v in r.items() if k!="identities"},ensure_ascii=False))
    registry=read(ROOT/"v9_rebuild/sources.json")["sources"]
    renewals={g:[{"id":x["id"],"module":x["module"],"legacyWorkflows":x.get("legacy_workflows",[]),"handoff":x.get("github_handoff"),"unification":x.get("unification")} for x in registry if g in families(x["id"],p["existingFamilies"])] for g in p["existingFamilies"]}
    identities=[{"identity":n,"country":c,"counts":dict(v),"paths":sorted(proofs[(n,c)]),"scopeLabels":sorted(all_scopes[(n,c)])} for (n,c),v in sorted(aggregate.items())]
    countries=defaultdict(set)
    for x in identities:
        if x["counts"].get("explicitCountryNodes"):countries[x["identity"]].add(x["country"])
    multi=[{"identity":n,"countries":sorted(c),"familyHints":families(n.lower(),p["existingFamilies"])} for n,c in sorted(countries.items()) if len(c)>1]
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"sourceRun":a["run"],"priorCandidatesVerified":len(old["rows"]),"statusCounts":dict(Counter(r["status"] for r in rows)),"compositeIdentityCandidates":multi,"supplierCalls":0,"publication":False,"runtimeAdmission":False}
    write(out/"result.json",result);write(out/"composite-evidence.json",{"files":rows,"identityCountryEvidence":identities,"note":"Counts are record occurrences, not unique EVSE or qualified tariffs. Path country hints never certify country. National masters remain untouched."});write(out/"renewal-source-map.json",{"registryCount":len(registry),"byFamily":renewals,"note":"Registry name matching only; current cadence and composite source dependencies need review before changes."})
    print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)

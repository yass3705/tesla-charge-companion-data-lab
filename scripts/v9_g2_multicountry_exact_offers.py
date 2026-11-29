#!/usr/bin/env python3
"""Extract exact operator offers from preserved country bundles, never from inventory names."""
import argparse,gzip,json,os,sys,hashlib
from pathlib import Path
from collections import defaultdict,Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_g2_final_six_batch import archive,need,read,write,sha
PLAN=ROOT/"migration/v9/g2-multicountry-exact-offers-request.json"
def decode(b):return json.loads(gzip.decompress(b))
def select(row,cc,aliases,allowed):
    if not isinstance(row,dict):return None
    ids=row.get("operatorIds",[])
    if not isinstance(ids,list):return None
    # Require explicit operator scope, one unambiguous exact alias and exact EVSE.
    labels=set(x for x in ids if isinstance(x,str))
    provider=row.get("provider")
    if isinstance(provider,str):labels.add(provider)
    mapped={aliases[x] for x in labels if x in aliases}
    if not mapped:return None
    if len(mapped)!=1:return None
    op=next(iter(mapped))
    if op not in allowed:return None
    if row.get("countries")!=[cc] and row.get("country")!=cc:return None
    if row.get("directOperatorOnly") is not True or row.get("verifiedScope")!="exact_evse" or not row.get("evseIds") or not row.get("pricing"):return None
    # Reject a conflicting explicit operator identity rather than infer an alias.
    if ids and any(x not in aliases or aliases[x]!=op for x in ids):return None
    return op
def main(out):
    out.mkdir(parents=True,exist_ok=True);p=read(PLAN);base=p["prior"];review=p["review"]
    with archive(review["run"],review["head"],review["id"],review["sha"],review["bytes"]) as z:
        res=json.loads(z.read("result.json"));need(res["priorCandidatesVerified"]==17 and res["statusCounts"]=={"parsed":91,"empty_tracked_placeholder":3},"composite_review")
    selected=defaultdict(list);counts=defaultdict(Counter);provenance=defaultdict(list)
    es=ROOT/"data/reve_v2/validated_runtime/spain-reve-offers";m=read(es/"manifest.json");need(m["country"]=="ES","ES_manifest")
    total=0
    for tile in m["tiles"]:
        b=(es/tile["file"]).read_bytes();need(sha(b)==tile["sha256"],"ES_tile_hash")
        d=decode(b);rows=d["directOffers"];need(len(rows)==tile["count"],"ES_tile_count");total+=len(rows)
        local=Counter()
        for row in rows:
            op=select(row,"ES",p["aliases"],p["countries"]["ES"])
            if op:selected[op].append(row);local[op]+=1;counts[op]["ES"]+=1
        for op,n in local.items():provenance[op].append({"country":"ES","path":str((es/tile["file"]).relative_to(ROOT)),"sha256":tile["sha256"],"count":n,"generatedAt":m["generatedAt"]})
    need(total==m["offerCount"],"ES_manifest_total")
    it=ROOT/"data/italy/validated_runtime";im=read(it/"bundle.json");b=(it/"italy-offers.json.gz").read_bytes()
    need(sha(b)==im["compressedOffersSha256"],"IT_hash");raw=gzip.decompress(b);need(sha(raw)==im["sourceOffersSha256"],"IT_raw_hash");d=json.loads(raw)
    need(d["country"]=="IT" and all(len(d[k])==im[k] for k in ("directOffers","subscriptionOffers","emspOffers")),"IT_counts")
    for row in d["directOffers"]:
        op=select(row,"IT",p["aliases"],p["countries"]["IT"])
        if op:selected[op].append(row);counts[op]["IT"]+=1
    for op in p["countries"]["IT"]:
        if counts[op]["IT"]:provenance[op].append({"country":"IT","path":"data/italy/validated_runtime/italy-offers.json.gz","sha256":im["compressedOffersSha256"],"count":counts[op]["IT"]})
    results=[]
    with archive(base["run"],base["head"],base["id"],base["sha"],base["bytes"]) as z:
        prior=json.loads(z.read("result.json"));need(len(prior["rows"])==17,"prior_count")
        for r in prior["rows"]:
            op=r["operator"];b=z.read(r["file"]);need(len(b)==r["bytes"] and sha(b)==r["sha256"],"prior_hash")
            data=decode(b);new=selected.get(op,[])
            if new:
                # The historical runtime data is a separate component; precedence and matching are untouched.
                component={"role":"historical_exact_direct_offer_reference","countryCounts":dict(counts[op]),"provenance":provenance[op],"directOffers":new,"runtimeAdmission":False}
                if isinstance(data,dict) and isinstance(data.get("components"),list):
                    data["components"].append(component)
                else:data={"schemaVersion":1,"operatorFamily":op,"components":[{"role":"preserved_prior_candidate","payload":data,"sourceArtifact":base["id"],"originalFileSha256":r["sha256"]},component],"publication":False,"runtimeAdmission":False}
                packed=gzip.compress(json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode(),mtime=0)
                need(decode(packed)==data,"roundtrip")
            else:packed=b
            (out/r["file"]).write_bytes(packed);results.append({"operator":op,"file":r["file"],"sha256":sha(packed),"bytes":len(packed),"exactHistoricalCounts":dict(counts[op]),"priorFileSha256":r["sha256"],"unchanged":not bool(new)})
    # New identities are not promoted to multipountry operator families absent second-country tariff proof.
    for op in ("powergo","chargepoint"):
        write(out/(op+"-exact-scope-review.json"),{"operator":op,"countryCounts":dict(counts[op]),"provenance":provenance[op],"directOffers":selected.get(op,[]),"runtimeAdmission":False,"publication":False})
    expected={cc:dict(p[k]) for cc,k in [("ES","expectedESOccurrences"),("IT","expectedITOccurrences")]}
    discrepancies=[{"operator":op,"country":cc,"priorIdentityOccurrences":n,"selectedExactOffers":counts[op][cc]} for cc,ops in expected.items() for op,n in ops.items() if counts[op][cc]!=n]
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"priorRun":base["run"],"compositeRun":review["run"],"operators":results,"sourceManifestTotalES":total,"exactCounts":{op:dict(v) for op,v in counts.items()},"occurrenceDiscrepancies":discrepancies,"additionalDispositions":p["additionalDispositions"],"supplierCalls":0,"publication":False,"runtimeAdmission":False}
    write(out/"result.json",result);print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)

#!/usr/bin/env python3
"""Lossless packaging of distinct operator components. No new collection or tariff admission."""
import argparse,gzip,json,os,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import sha,safe_path,write
from scripts.v9_g2_operator_unification import restore_receipt,need,read
PLAN=ROOT/"migration/v9/g2-operator-unification-second-request.json"
def package(out,group):
    payloads={};provenance={};expected=set()
    # Restore a receipt only once, even when it supplies two logical components.
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp);restored={}
        for i,e in enumerate(group["components"]):
            country=e["country"];role=e["role"];key=(country,role)
            need(key not in expected,"duplicate_component");expected.add(key)
            if e["receipt"] not in restored:
                stage=base/str(i);stage.mkdir()
                r=restore_receipt(e["receipt"],stage);restored[e["receipt"]]=(stage,r)
            stage,r=restored[e["receipt"]]
            need(r["sourceId"]==e["sourceId"],"source_identity")
            b=(stage/safe_path(e["path"])).read_bytes()
            doc=json.loads(gzip.decompress(b) if e["path"].endswith(".gz") else b)
            need(isinstance(doc,dict),"component_document")
            if isinstance(doc.get("country"),str):need(doc["country"]==country,"country_identity")
            if isinstance(doc.get("countryCode"),str):need(doc["countryCode"]==country,"country_identity")
            payloads.setdefault(country,{})[role]=doc
            provenance.setdefault(country,{})[role]={"sourceId":r["sourceId"],"sourceRun":r["runId"],"sourceArtifact":r["artifactId"],"originalFileSha256":sha(b),"originalPath":e["path"]}
    need({(c,k) for c,v in payloads.items() for k in v}==expected,"component_scope")
    data={"schemaVersion":1,"dataset":group["operator"].lower()+"-multicountry-components","operator":group["operator"],"countryComponents":payloads,"provenanceByCountry":provenance,"interpretation":"native distinct components; not additive offers; existing runtime channel and precedence rules unchanged","publication":False}
    b=gzip.compress((json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode(),mtime=0)
    need(json.loads(gzip.decompress(b))==data,"lossless_roundtrip")
    f=out/(group["operator"].lower()+"_multicountry.json.gz");f.write_bytes(b)
    return {"operator":group["operator"],"status":"unified_candidate_pass","countries":sorted(payloads),"components":{k:sorted(v) for k,v in payloads.items()},"file":f.name,"sha256":sha(b),"bytes":len(b),"freshAcquisition":False}
def main(out):
    p=read(PLAN);rows=[]
    for group in p["groups"]:
        try:rows.append(package(out,group))
        except Exception as e:
            r={"operator":group["operator"],"status":"blocked","exceptionType":type(e).__name__}
            if isinstance(e,ValueError) and str(e).replace("_","").isalpha():r["rule"]=str(e)
            rows.append(r)
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"status":"candidate_review_complete","publication":False,"supplierCalls":0,"rows":rows,"deferred":p["deferred"]}
    write(out/"result.json",result);print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);main(a.out)

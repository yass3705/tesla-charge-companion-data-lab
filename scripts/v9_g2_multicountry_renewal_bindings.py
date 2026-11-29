#!/usr/bin/env python3
"""Consolidated offline receipt binding; preserve all native country data."""
import argparse,gzip,json,os,sys,tempfile
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_g2_final_six_batch import archive,need,read,write,sha
from scripts.v9_g2_operator_unification import restore_receipt
PLAN=ROOT/"migration/v9/g2-multicountry-renewal-bindings.json"
def decode(raw,path):
    return json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)
def same_payload(data,doc):
    # Compare only top-level component payloads or native country payloads, not arbitrary nested records.
    for c in data.get("components",[]):
        q=c.get("payload")
        if q==doc:return True
        if not isinstance(q,dict):continue
        for k in ("countryPayloads","countryComponents"):
            for v in q.get(k,{}).values():
                if v==doc:return True
                if isinstance(v,dict) and any(x==doc for x in v.values()):return True
    return False
def merge(data,c):
    need(data.get("runtimeAdmission") is False and isinstance(data.get("components"),list),"candidate_envelope")
    key=(c["sourceId"],c["path"])
    items=data["components"];indices=[i for i,v in enumerate(items) if v.get("role")=="verified_receipt_renewal_projection" and (v.get("sourceId"),v.get("path"))==key]
    need(len(indices)<=1,"duplicate_projection")
    if indices:
        if items[indices[0]]["sourceSha256"]==c["sourceSha256"]:return "already_bound"
        # This batch retains all previous records; do not silently replace an existing same-key generation.
        return "prior_generation_conflict"
    if same_payload(data,c["payload"]):return "already_present_native"
    items.append(c);return "projected_reference"
def main(out):
    out.mkdir(parents=True,exist_ok=True);p=read(PLAN);base=p["prior"];updates={};statuses=[];bindings=[]
    reg=read(ROOT/"v9_rebuild/sources.json")["sources"];ids={x["id"] for x in reg}
    need(len(ids)==len(reg) and all(g["source"] in ids for g in p["groups"]),"registry")
    for group in p["groups"]:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                stage=Path(tmp);r=restore_receipt(group["receipt"],stage)
                need(r["sourceId"]==group["source"] and r["technicalValidation"]=="PASS","source_receipt")
                pending=[]
                for f in group["files"]:
                    raw=(stage/f["path"]).read_bytes();doc=decode(raw,f["path"])
                    need(isinstance(doc,dict) and all(doc.get(k)==v for k,v in f["identity"].items()),"explicit_identity")
                    meta={"family":f["family"],"sourceId":r["sourceId"],"path":f["path"],"identity":f["identity"],"sourceRun":r["runId"],"sourceArtifact":r["artifactId"],"sourceSha256":sha(raw),"sourceBytes":len(raw),"receipt":group["receipt"],"kind":f["kind"],"runtimeAdmission":False}
                    pending.append((meta,doc))
                for meta,doc in pending:
                    if meta["kind"]=="candidate_only":
                        need(bool(meta["identity"]),"missing_identity")
                        updates.setdefault(meta["family"],[]).append((meta,doc))
                    else:bindings.append({**meta,"status":meta["kind"]+"_receipt_verified"})
                statuses.append({"source":group["source"],"status":"receipt_verified","artifactId":r["artifactId"],"files":len(pending)})
        except Exception as e:
            item={"source":group["source"],"status":"blocked_last_good_preserved","exceptionType":type(e).__name__}
            if isinstance(e,ValueError) and str(e) in ("receipt_origin","receipt_size","receipt_files","receipt_path","receipt_file_hash","receipt_set_hash","source_receipt","explicit_identity","missing_identity"):item["rule"]=str(e)
            statuses.append(item)
    rows=[]
    with archive(base["run"],base["head"],base["id"],base["sha"],base["bytes"]) as z:
        old=json.loads(z.read("result.json"))
        need(set(z.namelist())=={"result.json","renewal-source-map.json",*p["scopeDiagnostics"],*(r["file"] for r in old["rows"])} and len(old["rows"])==len(p["map"]),"candidate_set")
        for r in old["rows"]:
            b=z.read(r["file"]);need(sha(b)==r["sha256"] and len(b)==r["bytes"],"candidate_hash")
            data=decode(b,r["file"]);before=json.loads(json.dumps(data));results=[]
            for meta,doc in updates.get(r["operator"],[]):
                c={"role":"verified_receipt_renewal_projection",**{k:v for k,v in meta.items() if k not in ("family","kind")},"country":meta["identity"].get("country"),"operator":meta["identity"].get("operator",meta["identity"].get("cpo",meta["identity"].get("partyId"))),"payload":doc}
                status=merge(data,c);bindings.append({**meta,"status":status});results.append(status)
            changed=data!=before
            if changed:
                need(data["components"][:len(before["components"])]==before["components"],"prior_components")
                packed=gzip.compress(json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode(),mtime=0)
                need(decode(packed,r["file"])==data,"roundtrip")
            else:packed=b
            (out/r["file"]).write_bytes(packed);rows.append({"operator":r["operator"],"file":r["file"],"sha256":sha(packed),"bytes":len(packed),"priorSha256":r["sha256"],"unchanged":packed==b,"bindingCounts":dict(Counter(results))})
        for n in p["scopeDiagnostics"]:(out/n).write_bytes(z.read(n))
        (out/"renewal-source-map.json").write_bytes(z.read("renewal-source-map.json"))
    write(out/"receipt-bindings.json",{"bindings":bindings,"note":"Native payload equality avoids duplication. Separate contract, inventory and native-scope receipts do not certify new prices. No schedule changed."})
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"parentRun":base["run"],"rows":rows,"sources":statuses,"bindingCounts":dict(Counter(b["status"] for b in bindings)),"supplierCalls":0,"publication":False,"runtimeAdmission":False}
    write(out/"result.json",result);print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)

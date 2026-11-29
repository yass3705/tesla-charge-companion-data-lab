#!/usr/bin/env python3
"""Offline candidate renewal projection from exact, signed existing receipts."""
import argparse, gzip, json, os, sys, tempfile
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_g2_final_six_batch import archive,need,read,write,sha
from scripts.v9_g2_operator_unification import restore_receipt
PLAN=ROOT/"migration/v9/g2-multicountry-renewal-projection.json"

def project(data, component):
    # Candidate-only, one projection per exact source/path; no tariff precedence or legacy removal.
    key=(component["sourceId"],component["path"])
    items=data.setdefault("components",[])
    matches=[i for i,c in enumerate(items) if c.get("role")=="verified_receipt_renewal_projection" and (c.get("sourceId"),c.get("path"))==key]
    need(len(matches)<=1,"duplicate_projection")
    if matches: items[matches[0]]=component
    else: items.append(component)
    return data

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    p=read(PLAN);base=p["prior"];registry=read(ROOT/"v9_rebuild/sources.json")["sources"];ids={x["id"] for x in registry}
    need(len(ids)==len(registry) and all(d["id"] in ids for row in p["map"] for d in row["dependencies"]),"registry_dependencies")
    updates={};statuses=[]
    for group in p["groups"]:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                stage=Path(tmp);r=restore_receipt(group["receipt"],stage)
                need(r["sourceId"]==group["source"] and r["artifactId"]==group["artifactId"] and r["runId"]==group["sourceRun"] and r["technicalValidation"]=="PASS","source_receipt")
                pending=[]
                for f in group["files"]:
                    raw=(stage/f["path"]).read_bytes();doc=json.loads(raw)
                    need(doc.get("country")==f["country"] and doc.get("operator")==f["operator"],"explicit_identity_country")
                    pending.append((f["family"],{"role":"verified_receipt_renewal_projection","sourceId":r["sourceId"],"path":f["path"],"country":f["country"],"operator":f["operator"],"sourceRun":r["runId"],"sourceArtifact":r["artifactId"],"sourceSha256":sha(raw),"sourceBytes":len(raw),"receipt":group["receipt"],"payload":doc,"runtimeAdmission":False}))
                for family,c in pending: updates.setdefault(family,[]).append(c)
                statuses.append({"source":group["source"],"status":"verified_receipt_projection","files":len(pending),"artifactId":r["artifactId"]})
        except Exception as e:
            item={"source":group["source"],"status":"blocked_last_good_preserved","exceptionType":type(e).__name__}
            if isinstance(e,ValueError) and str(e) in ("receipt_origin","receipt_size","receipt_files","receipt_path","receipt_file_hash","receipt_set_hash","source_receipt","explicit_identity_country"):item["rule"]=str(e)
            statuses.append(item)
    rows=[]
    with archive(base["run"],base["head"],base["id"],base["sha"],base["bytes"]) as z:
        old=json.loads(z.read("result.json"))
        need(set(z.namelist())=={"result.json",*p["scopeDiagnostics"],*(r["file"] for r in old["operators"])} and len(old["operators"])==len(p["map"]),"candidate_set")
        for r in old["operators"]:
            b=z.read(r["file"]);need(sha(b)==r["sha256"] and len(b)==r["bytes"],"candidate_hash")
            data=json.loads(gzip.decompress(b));changes=updates.get(r["operator"],[])
            if changes:
                need(isinstance(data.get("components"),list) and data.get("runtimeAdmission") is False,"candidate_envelope")
                original=json.loads(json.dumps(data))
                for c in changes:project(data,c)
                # Prove same receipt replay changes no bytes, and all prior components remain unchanged.
                once=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
                for c in changes:project(data,c)
                twice=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
                need(once==twice and data["components"][:len(original["components"])]==original["components"],"projection_parity")
                packed=gzip.compress(once,mtime=0);need(json.loads(gzip.decompress(packed))==data,"roundtrip")
            else:packed=b
            (out/r["file"]).write_bytes(packed)
            rows.append({"operator":r["operator"],"file":r["file"],"sha256":sha(packed),"bytes":len(packed),"priorSha256":r["sha256"],"projectionCount":len(changes),"unchanged":packed==b})
        for n in p["scopeDiagnostics"]:(out/n).write_bytes(z.read(n))
    need(len(rows)==len(p["map"]),"coverage")
    write(out/"renewal-source-map.json",{"mainScheduleSha":p["mainScheduleSha"],"registryCount":len(ids),"families":p["map"],"note":"Declared source schedules do not establish successful first scheduled renewal, unified file publication or runtime admission. No new schedule installed."})
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"parentRun":base["run"],"rows":rows,"sources":statuses,"projectedFiles":sum(r["projectionCount"] for r in rows),"supplierCalls":0,"publication":False,"runtimeAdmission":False}
    write(out/"result.json",result);print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)

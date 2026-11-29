#!/usr/bin/env python3
"""Archive-only lossless operator packaging; exact receipt-bound sources."""
import argparse,gzip,json,os,sys,math,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,check_zip,sha,safe_path,write,REPO_ID
from scripts.atlante.extract_atlante import make_unified,validate_unified,country_view,write_unified
from v9_rebuild.atlante_fr_it import validate_output,OUTPUTS
from v9_rebuild.orchestrator import artifact_digest
PLAN=ROOT/"migration/v9/g2-operator-unification-request.json"
def need(ok,reason):
    if not ok:raise ValueError(reason)
def read(p):return json.loads(p.read_bytes())
def restore_receipt(path,stage):
    r=read(ROOT/path);a=gh("actions/artifacts/"+str(r["artifactId"]));origin=a["workflow_run"]
    need(not a["expired"] and a["digest"]=="sha256:"+r["artifactZipSha256"] and origin["id"]==r["runId"] and origin["head_sha"]==r["runHeadSha"] and origin["repository_id"]==REPO_ID,"receipt_origin")
    raw=gh("actions/artifacts/"+str(r["artifactId"])+"/zip",binary=True);need(len(raw)==a["size_in_bytes"],"receipt_size")
    fs=r.get("files",r.get("sourceFiles"));need(isinstance(fs,list) and fs,"receipt_files")
    with check_zip(raw,r["artifactZipSha256"]) as z:
        for f in fs:
            rel=safe_path(f["path"]);matches=[n for n in z.namelist() if n==f["path"] or n.endswith("/"+f["path"])]
            need(len(matches)==1,"receipt_path")
            b=z.read(matches[0]);need(len(b)==f["bytes"] and sha(b)==f["sha256"],"receipt_file_hash")
            p=stage/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    d,actual=artifact_digest(stage)
    need(actual==sorted(fs,key=lambda x:x["path"]) and d==r["artifactSetSha256"],"receipt_set_hash")
    return r
def avia(out,plan):
    r=plan["avia"];a=gh("actions/artifacts/"+str(r["artifactId"]));o=a["workflow_run"]
    need(not a["expired"] and a["digest"]=="sha256:"+r["zipSha256"] and o["id"]==r["runId"] and o["head_sha"]==r["headSha"] and o["repository_id"]==REPO_ID,"avia_origin")
    b=gh("actions/artifacts/"+str(r["artifactId"])+"/zip",binary=True)
    need(len(b)==a["size_in_bytes"],"avia_size")
    with check_zip(b,r["zipSha256"]) as z:
        need(set(z.namelist())=={"result.json","national-avia-identity.json","scoped-candidate.json"},"avia_entries")
        result=json.loads(z.read("result.json"));n=json.loads(z.read("national-avia-identity.json"));c=json.loads(z.read("scoped-candidate.json"))
        from scripts.v9_g2_atlante_avia_scope import norm
        national={norm(x["id"]) for x in n["evse"]};guest={norm(x["evseId"]) for x in c["connectors"]}
        need(result["status"]=="national_exact_scope_candidate_validated" and result["publication"] is False and result["national"]["sameAsCollection"] and n["sourceSha256"]==c["nationalSha256"]==result["national"]["sha256"] and len(national)==len(n["evse"])==len(guest)==len(c["connectors"])==result["coverage"]["nationalEvse"] and national==guest,"avia_identity")
        need(all(type(x["price"]["pricePerKwhInclVat"]) in (int,float) and math.isfinite(x["price"]["pricePerKwhInclVat"]) and x["price"]["pricePerKwhInclVat"]>=0 and x["price"]["currency"]=="CHF" for x in c["connectors"]),"avia_price")
        write(out/"avia-scope-proof.json",{"status":"validated_national_scope","sourceCollectionAt":c["sourceGeneratedAt"],"evse":len(national),"candidateSha256":sha(z.read("scoped-candidate.json")),"nationalIdentitySha256":sha(z.read("national-avia-identity.json")),"nationalSourceSha256":n["sourceSha256"],"failureClasses":c["unresolvedFailureClasses"],"strictRenewalQualified":False,"publication":False})
    return {"source":"CH:avia_guest","status":"exact_scope_independent_pass","evse":len(national),"strictRenewalQualified":False}
def atlante(out,plan):
    with tempfile.TemporaryDirectory() as tmp:
        stage=Path(tmp);r=restore_receipt(plan["atlante"],stage)
        validate_output(stage)
        docs={k:json.loads(gzip.decompress((stage/p).read_bytes())) for k,p in OUTPUTS.items()}
        data=make_unified(docs);validate_unified(data)
        need(all(country_view(data,k)==v for k,v in docs.items()),"atlante_lossless")
        f=out/"atlante_direct_fr_it.json.gz";write_unified(f,data)
        return {"source":"FR:atlante_fr_it","status":"unified_candidate_pass","sourceRun":r["runId"],"sourceArtifact":r["artifactId"],"countries":{k:{"stations":len(v["locations"]),"connectors":v["metadata"]["connectorCount"],"priced":v["metadata"]["pricedConnectors"],"unpriced":v["metadata"]["unpricedConnectors"],"collectedAt":v["metadata"]["completedAt"]} for k,v in docs.items()},"file":f.name,"sha256":sha(f.read_bytes()),"lossless":True,"freshAcquisition":False}
def operator_bundle(out,group):
    # Native country schemas inside one file; no reinterpretation or extrapolation.
    country_payloads={};provenance={}
    for entry in group["inputs"]:
        with tempfile.TemporaryDirectory() as tmp:
            stage=Path(tmp);r=restore_receipt(entry["receipt"],stage)
            for k,path in entry["countries"].items():
                need(k not in country_payloads,"duplicate_country_scope")
                b=(stage/safe_path(path)).read_bytes();doc=json.loads(gzip.decompress(b) if path.endswith(".gz") else b)
                need(isinstance(doc,dict),"country_document")
                if isinstance(doc.get("country"),str):need(doc["country"]==k,"country_identity")
                country_payloads[k]=doc
                provenance[k]={"sourceId":r["sourceId"],"sourceRun":r["runId"],"sourceArtifact":r["artifactId"],"originalFileSha256":sha(b),"originalPath":path}
    need(set(country_payloads)==set(group["countries"]),"country_scope")
    data={"schemaVersion":1,"dataset":group["operator"].lower()+"-direct-multicountry","operator":group["operator"],"countryPayloads":country_payloads,"provenanceByCountry":provenance,"publication":False}
    raw=(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()
    packed=gzip.compress(raw,mtime=0);need(json.loads(gzip.decompress(packed))==data,"lossless_roundtrip")
    f=out/(group["operator"].lower()+"_direct_multicountry.json.gz");f.write_bytes(packed)
    return {"source":group["operator"],"status":"unified_candidate_pass","countries":sorted(country_payloads),"file":f.name,"sha256":sha(packed),"lossless":True,"freshAcquisition":False}
def main(out):
    plan=read(PLAN);rows=[]
    for name,fn in [("Atlante",lambda:atlante(out,plan)),("AVIA",lambda:avia(out,plan))]+[(g["operator"],lambda g=g:operator_bundle(out,g)) for g in plan["groups"]]:
        try:rows.append(fn())
        except Exception as e:
            row={"source":name,"status":"blocked","exceptionType":type(e).__name__}
            if isinstance(e,ValueError) and str(e).replace("_","").isalpha():row["rule"]=str(e)
            rows.append(row)
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"status":"candidate_review_complete","supplierCalls":0,"publication":False,"rows":rows}
    write(out/"result.json",result);print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True);a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True);main(a.out)

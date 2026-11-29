#!/usr/bin/env python3
"""Verify immutable UK component archives, then pace Fuuse recovery."""
import argparse,gzip,json,os,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,check_zip,sha,write,REPO_ID
from scripts.v9_g2_operator_unification import need,read
from scripts.v9_g2_uk_independent_closeout import main as collect
PLAN=ROOT/"migration/v9/g2-uk-fuuse-followup-request.json"
def archive(e):
    results=[]
    for rec in e["records"]:
        a=gh("actions/artifacts/"+str(rec["artifactId"]));o=a["workflow_run"]
        need(not a["expired"] and a["digest"]=="sha256:"+rec["zipSha256"] and o["id"]==e["runId"] and o["head_sha"]==e["headSha"] and o["repository_id"]==REPO_ID,"archive_origin")
        raw=gh("actions/artifacts/"+str(rec["artifactId"])+"/zip",binary=True)
        need(len(raw)==rec["zipBytes"]==a["size_in_bytes"],"archive_size")
        with check_zip(raw,rec["zipSha256"]) as z:
            expected={"result.json","candidate.json.gz"} if rec["status"]=="component_candidate" else {"result.json"}
            need(set(z.namelist())==expected,"archive_entries")
            row=json.loads(z.read("result.json"))
            for k in ("source","index","status","locations","connectors","missingTariffIds","sha256","httpStatus","requests"):
                if k in rec:need(row[k]==rec[k],"result_mismatch")
            if "candidate.json.gz" in expected:
                b=z.read("candidate.json.gz");need(len(b)==row["bytes"] and sha(b)==row["sha256"],"candidate_hash")
                d=json.loads(gzip.decompress(b));need(d["country"]=="GB" and d["failures"]==[] and len(d["sources"])==1,"scope")
                x=d["sources"][0];s=x["summary"]
                need(x["name"]==row["source"] and len(x["locations"])==s["locations"]==row["locations"] and len(x["tariffs"])==s["tariffs"]==row["tariffs"] and len(s["missingTariffIds"])==row["missingTariffIds"],"counts")
                keys=[(l.get("id"),v.get("evse_id") or v.get("uid") or v.get("id"),c.get("id")) for l in x["locations"] for v in l.get("evses") or [] for c in v.get("connectors") or []]
                need(all(all(k) for k in keys) and len(keys)==len(set(keys))==s["connectors"]==row["connectors"],"connector_identity")
                if row["source"]=="PoGo Charge":need((x["sourceAudit"] or {}).get("coverageComplete") is True,"pogo_coverage")
        results.append({"index":rec["index"],"source":rec["source"],"artifactId":rec["artifactId"],"verified":True,"status":rec["status"]})
    need(len(results)==12 and sum(x["status"]=="component_candidate" for x in results)==9,"accounting")
    return results
def main(out):
    p=read(PLAN);e=read(ROOT/p["evidence"]);out.mkdir(parents=True,exist_ok=True)
    verified=archive(e)
    rows=[];last=[time.monotonic()];gap=p["minimumHostGapSeconds"]
    def gate():
        wait=gap-(time.monotonic()-last[0])
        if wait>0:time.sleep(wait)
        last[0]=time.monotonic()
    stop=False
    for i in p["attemptIndices"]:
        name=e["records"][i]["source"]
        if stop:
            rows.append({"index":i,"source":name,"status":"held_shared_host","requests":0});continue
        row=collect(i,out/("feed-"+str(i)),request_gate=gate)
        rows.append(row)
        if row.get("httpStatus") in p["stopHostOn"]:stop=True
    rows.append({"index":1,"source":"char.gy","status":"held_access_403","requests":0})
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"verifiedPrior":verified,"rows":rows,"publication":False,"registryIncrement":0,"strictCompositeReady":False}
    write(out/"result.json",result);print(json.dumps(result))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)

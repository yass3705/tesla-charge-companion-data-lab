#!/usr/bin/env python3
"""Lossless archive/commit-pinned candidate consolidation; no supplier calls."""
import argparse,gzip,json,os,sys,subprocess,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_g2_final_six_batch import archive,need,read,write,sha
PLAN=ROOT/"migration/v9/g2-multicountry-batch-repair.json"
def decode(b,p):
    return json.loads(gzip.decompress(b) if p.endswith(".gz") else b)
def main(out):
    out.mkdir(parents=True,exist_ok=True);p=read(PLAN);cache={};rows=[]
    def get_archive(k):
        if k not in cache:
            a=p["archives"][k];cache[k]=archive(a["run"],a["head"],a["id"],a["sha"],a["bytes"])
        return cache[k]
    inv=get_archive("inventory")
    summary=json.loads(inv.read("summary.json"));inventory=json.loads(inv.read("inventory.json"))
    need(summary["registryCount"]==len(inventory["registry"]) and summary["fileCount"]==len(inventory["files"]),"inventory_identity")
    known={x["path"]:x for x in inventory["files"]}
    need(set(summary["familyCandidates"])=={g["name"] for g in p["groups"]}|set(p["dispositions"]),"family_partition")
    prior=get_archive("previousBatch")
    prior_result=json.loads(prior.read("result.json"))
    need(prior_result["runId"]==p["previousBatch"]["run"],"prior_run")
    prior_rows={r["operator"]:r for r in prior_result["rows"]}
    need(set(prior_rows)=={g["name"] for g in p["groups"]},"prior_scope")
    need({k for k,v in prior_rows.items() if v["status"]!="blocked"}==set(p["preservePrior"]),"prior_success_scope")
    for g in p["groups"]:
        row={"operator":g["name"],"unresolved":g.get("unresolved",[]),"runtimeAdmission":False,"freshAcquisition":False}
        try:
            if g["name"] in p["preservePrior"]:
                prev=prior_rows[g["name"]];packed=prior.read(prev["file"])
                need(len(packed)==prev["bytes"] and sha(packed)==prev["sha256"],"prior_file_hash")
                decode(packed,prev["file"])
                (out/prev["file"]).write_bytes(packed)
                row.update(prev);row["preservedFromRun"]=p["previousBatch"]["run"]
                rows.append(row);print(json.dumps(row,ensure_ascii=False));continue
            components=[];expected={}
            for x in g["parts"]:
                path=x["path"]
                if "archive" in x:
                    z=get_archive(x["archive"]);b=z.read(path);need(sha(b)==x["sha"],"archive_file_hash")
                    a=p["archives"][x["archive"]];provenance={"sourceRun":a["run"],"sourceArtifact":a["id"],"originalFileSha256":sha(b),"originalPath":path}
                else:
                    need(path in known and known[path]["status"]=="parsed","inventory_path")
                    current=subprocess.check_output(["git","rev-parse","HEAD:"+path],cwd=ROOT,text=True).strip()
                    need(current==x["gitBlobSha"],"tracked_blob_identity")
                    b=subprocess.check_output(["git","cat-file","blob",x["gitBlobSha"]],cwd=ROOT)
                    need(len(b)==known[path]["bytes"],"tracked_file_size")
                    provenance={"sourceCommit":p["parent"],"originalFileSha256":sha(b),"originalPath":path}
                d=decode(b,path);need(isinstance(d,(dict,list)),"document_type")
                role=x["role"];need(role not in expected,"duplicate_role");expected[role]=d
                components.append({"role":role,"candidateCountries":x["countries"],"qualification":x["qualification"],"provenance":provenance,"payload":d})
            if g.get("preserve"):
                need(len(components)==1 and "archive" in g["parts"][0],"preserve_contract")
                x=g["parts"][0];packed=get_archive(x["archive"]).read(x["path"]);file=x["path"]
            else:
                file=g["name"]+"_multicountry.json.gz"
                doc={"schemaVersion":1,"operatorFamily":g["name"],"components":components,"interpretation":p["interpretation"],"publication":False,"runtimeAdmission":False}
                packed=gzip.compress(json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode(),mtime=0)
                recovered=decode(packed,file);need({c["role"]:c["payload"] for c in recovered["components"]}==expected,"lossless_roundtrip")
            (out/file).write_bytes(packed)
            row.update(status="candidate_preserved" if g.get("preserve") else "lossless_candidate_packaged",file=file,sha256=sha(packed),bytes=len(packed),candidateCountries=sorted({c for x in g["parts"] for c in x["countries"]}),componentCount=len(components))
        except Exception as e:
            row.update(status="blocked",exceptionType=type(e).__name__,failedComponent=locals().get("path","unknown"))
            if isinstance(e,subprocess.CalledProcessError):row["gitReturnCode"]=e.returncode
            if isinstance(e,ValueError) and str(e) in ("archive_file_hash","inventory_path","tracked_file_size","document_type","duplicate_role","preserve_contract","lossless_roundtrip","tracked_blob_identity","prior_file_hash"):row["rule"]=str(e)
        rows.append(row);print(json.dumps(row,ensure_ascii=False))
    for z in cache.values():z.close()
    write(out/"result.json",{"runId":int(os.environ["GITHUB_RUN_ID"]),"inventoryRun":p["inventoryRun"],"rows":rows,"notPackaged":p["dispositions"],"compositeReviewPending":[r["path"] for r in inventory["files"] if r["status"] in ("indexed_size_limit","indexed_expansion_limit","parse_failed")],"supplierCalls":0,"publication":False,"runtimeAdmission":False})
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)

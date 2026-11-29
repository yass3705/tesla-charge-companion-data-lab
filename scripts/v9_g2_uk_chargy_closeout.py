#!/usr/bin/env python3
"""Final UK feed: exact public endpoints, slow single-page acquisition, no retries."""
import argparse,gzip,json,os,sys,time,urllib.request,urllib.error
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,check_zip,sha,write,REPO_ID
from scripts.v9_g2_operator_unification import need,read
from scripts.v9_g2_uk_fuuse_followup import archive
from scripts.collect_uk_validated_open_feeds import SOURCES,UA,add_query,summarize
from v9_rebuild.uk_open_feeds import validate_output,RAW,OUTPUT,REPORT
PLAN=ROOT/"migration/v9/g2-uk-chargy-closeout-request.json"
def download(e):
    a=gh("actions/artifacts/"+str(e["artifactId"]));o=a["workflow_run"]
    need(not a["expired"] and a["digest"]=="sha256:"+e["zipSha256"] and o["id"]==e["runId"] and o["head_sha"]==e["headSha"] and o["repository_id"]==REPO_ID,"origin")
    raw=gh("actions/artifacts/"+str(e["artifactId"])+"/zip",binary=True)
    need(len(raw)==e["zipBytes"]==a["size_in_bytes"],"size")
    return raw
def validate_component(d,row):
    need(d["country"]=="GB" and d["failures"]==[] and len(d["sources"])==1,"scope")
    x=d["sources"][0];s=x["summary"]
    need(x["name"]==row["source"] and len(x["locations"])==s["locations"]==row["locations"] and len(x["tariffs"])==s["tariffs"] and len(s["missingTariffIds"])==row["missingTariffIds"],"counts")
    keys=[(l.get("id"),v.get("evse_id") or v.get("uid") or v.get("id"),c.get("id")) for l in x["locations"] for v in l.get("evses") or [] for c in v.get("connectors") or []]
    need(all(all(k) for k in keys) and len(keys)==len(set(keys))==s["connectors"]==row["connectors"],"connector_identity")
    if row["source"]=="PoGo Charge":need((x["sourceAudit"] or {}).get("coverageComplete") is True,"pogo_coverage")
    return x,d["retrievedAt"]
def prior(p):
    old=read(ROOT/p["priorEvidence"]);new=read(ROOT/p["fuuseEvidence"])
    # The previous run verified all 12 archives. Re-read only exact successful
    # bytes needed for assembly, never issue provider requests for them.
    docs={}
    for rec in old["records"]:
        if rec["status"]!="component_candidate":continue
        with check_zip(download({**rec,"runId":old["runId"],"headSha":old["headSha"]}),rec["zipSha256"]) as z:
            need(set(z.namelist())=={"result.json","candidate.json.gz"},"entries")
            row=json.loads(z.read("result.json"))
            for k in ("source","index","status","locations","connectors","missingTariffIds","sha256"):need(row[k]==rec[k],"receipt")
            b=z.read("candidate.json.gz");need(len(b)==row["bytes"] and sha(b)==row["sha256"],"hash")
            docs[rec["index"]]=validate_component(json.loads(gzip.decompress(b)),row)
    with check_zip(download(new),new["zipSha256"]) as z:
        need(set(z.namelist())=={"result.json","feed-5/result.json","feed-5/candidate.json.gz","feed-6/result.json","feed-6/candidate.json.gz"},"fuuse_entries")
        rr=json.loads(z.read("result.json"));need(rr["runId"]==new["runId"] and len(rr["verifiedPrior"])==12 and all(x["verified"] for x in rr["verifiedPrior"]),"fuuse_prior")
        for rec in new["rows"][:2]:
            i=rec["index"];prefix=f"feed-{i}/";row=json.loads(z.read(prefix+"result.json"))
            for k,v in rec.items():need(row[k]==v,"fuuse_receipt")
            need(row in rr["rows"],"fuuse_summary")
            b=z.read(prefix+"candidate.json.gz");need(len(b)==row["bytes"] and sha(b)==row["sha256"],"fuuse_hash")
            docs[i]=validate_component(json.loads(gzip.decompress(b)),row)
    need(set(docs)==set(range(12))-{1},"prior_scope")
    return docs
def now():return datetime.now(timezone.utc).isoformat()
def acquire(p,out):
    need(SOURCES[1]["name"]=="char.gy" and SOURCES[1]["locations"]==p["locations"] and SOURCES[1]["tariffs"]==p["tariffs"],"published_scope")
    state={"requests":0,"httpStatus":None,"pages":[],"status":"blocked"}
    last=time.monotonic();parts={}
    for kind in ("locations","tariffs"):
        parts[kind]=[];offset=0;total=None;ids=set()
        try:
            while total is None or offset<total:
                need(state["requests"]<p["maximumRequests"],"request_budget")
                wait=p["minimumGapSeconds"]-(time.monotonic()-last)
                if wait>0:time.sleep(wait)
                last=time.monotonic();limit=p["pageSize"] if total is None else min(p["pageSize"],total-offset)
                url=add_query(p[kind],limit=limit,offset=offset);state["requests"]+=1
                req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"application/json"})
                with urllib.request.urlopen(req,timeout=60) as resp:
                    need(resp.geturl()==url and resp.status==200,"transport")
                    raw=resp.read(20_000_001);need(len(raw)<=20_000_000,"size")
                    d=json.loads(raw);observed=int(resp.headers.get("X-Total-Count",""))
                    returned_offset=resp.headers.get("X-Offset")
                    if returned_offset is not None:need(int(returned_offset)==offset,"offset")
                need(isinstance(d,dict) and d.get("status_code")==1000 and isinstance(d.get("data"),list),"ocpi")
                batch=d["data"];need(observed>=0 and (total is None or total==observed),"total_changed")
                total=observed;need(len(batch)==min(limit,total-offset),"page_count")
                keys=[x.get("id") for x in batch]
                need(all(isinstance(x,str) and x for x in keys) and len(keys)==len(set(keys)) and not ids.intersection(keys),"duplicate_id")
                need(all(x.get("country_code")=="GB" and x.get("party_id")=="CGY" for x in batch),"operator_identity")
                ids.update(keys);parts[kind].extend(batch)
                state["pages"].append({"kind":kind,"offset":offset,"count":len(batch),"total":total,"sha256":sha(json.dumps(batch,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()),"observedAt":now()})
                offset+=len(batch)
                if offset==total:break
            need(total is not None and len(parts[kind])==total and total>0,"complete")
        except urllib.error.HTTPError as e:
            state["httpStatus"]=e.code;state["reason"]="http_rejected";break
        except (ValueError,TypeError,KeyError,OSError) as e:
            state["reason"]=str(e) if isinstance(e,ValueError) and str(e) in ("request_budget","transport","size","offset","ocpi","total_changed","page_count","duplicate_id","operator_identity","complete") else "transport_or_contract";break
    else:
        s=summarize(parts["locations"],parts["tariffs"])
        x={"name":"char.gy","partyIdsExpected":["CGY"],"endpoints":{"locations":p["locations"],"tariffs":p["tariffs"]},"summary":s,"sourceAudit":None,**parts}
        state["status"]="component_candidate"
        state.update(locations=s["locations"],connectors=s["connectors"],missingTariffIds=len(s["missingTariffIds"]),tariffs=s["tariffs"])
        # Preserve source collection time independently of composite assembly.
        row={"source":"char.gy",**state}
        validate_component({"country":"GB","failures":[],"sources":[x],"retrievedAt":now()},row)
        return state,(x,now())
    if state["pages"]:
        # Partial data remains diagnostic, never promoted or automatically resumed.
        b=gzip.compress((json.dumps({"publication":False,"pages":state["pages"],"partial":parts},ensure_ascii=False,allow_nan=False)+"\n").encode(),mtime=0)
        (out/"chargy-partial.json.gz").write_bytes(b);state["partialSha256"]=sha(b)
    return state,None
def assemble(docs,out):
    rows=[]
    for i,(x,stamp) in sorted(docs.items()):
        rows.append({**x,"tccSourceRetrievedAt":stamp})
    summary={"requestedSources":12,"successfulSources":12,"failedSources":0,"totalLocations":sum(x["summary"]["locations"] for x in rows),"totalEvses":sum(x["summary"]["evses"] for x in rows),"totalConnectors":sum(x["summary"]["connectors"] for x in rows),"completeSources":sum(x["summary"]["status"]=="complete" for x in rows),"partialSources":sum(x["summary"]["status"]=="partial" for x in rows)}
    d={"schemaVersion":1,"country":"GB","retrievedAt":now(),"policy":"Exact independently collected operator components; original source timestamps retained. No tariff extrapolation.","sources":rows,"summary":summary,"failures":[]}
    root=out/"candidate";write(root/RAW,d)
    dest=root/OUTPUT;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(gzip.compress((json.dumps(d,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n").encode(),mtime=0))
    write(root/REPORT,{"country":"GB","retrievedAt":d["retrievedAt"],"summary":summary,"failures":[],"sources":[{"name":x["name"],"summary":x["summary"]} for x in rows]})
    need(validate_output(root)==d,"composite_contract")
    return {"summary":summary,"files":[{"path":str(f),"sha256":sha((root/f).read_bytes()),"bytes":(root/f).stat().st_size} for f in (RAW,OUTPUT,REPORT)]}
def main(out):
    p=read(PLAN);out.mkdir(parents=True,exist_ok=True);docs=prior(p);state,component=acquire(p,out)
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"verifiedPriorComponents":11,"charGy":state,"publication":False,"registryIncrement":0,"strictCompositeReady":False}
    if component is not None:
        docs[1]=component
        result["composite"]=assemble(docs,out);result["strictCompositeReady"]=True
    write(out/"result.json",result);print(json.dumps({**result,"charGy":{k:v for k,v in state.items() if k!="pages"}},ensure_ascii=False))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)

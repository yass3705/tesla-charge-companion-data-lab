#!/usr/bin/env python3
"""Isolated source handoffs for the twelve UK open feeds, no automatic admission."""
import argparse,contextlib,gzip,hashlib,io,json,os,re,sys,tempfile
from pathlib import Path
from urllib.error import HTTPError,URLError
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts import collect_uk_validated_open_feeds as old
from scripts.v9_global_closure import sha,write
from scripts.v9_g2_operator_unification import need,read
PLAN=ROOT/"migration/v9/g2-residual-transfer-priority-request.json"
class StopSource(BaseException):pass
def main(index,out,request_gate=None):
    plan=read(PLAN);names=plan["uk"]["names"];need([s["name"] for s in old.SOURCES]==names,"source_identity")
    name=names[index];out.mkdir(parents=True,exist_ok=True)
    state={"requests":0,"httpStatus":None,"stopped":False}
    original=old.request_json
    # Retain exact historical endpoints/pagination, never retry denial or throttling.
    def once(url,timeout=90,retries=1):
        if state["stopped"] or state["requests"]>=2000:raise StopSource()
        if request_gate is not None:request_gate()
        state["requests"]+=1
        try:
            # One request, no sleeps or retries; preserve original UA and Accept.
            req=old.urllib.request.Request(url,headers={"User-Agent":old.UA,"Accept":"application/json"})
            with old.urllib.request.urlopen(req,timeout=min(timeout,60)) as resp:
                data=resp.read(40_000_001)
                need(len(data)<=40_000_000,"response_limit")
                return json.loads(data.decode("utf-8")),dict(resp.headers.items())
        except HTTPError as e:
            state["httpStatus"]=e.code
            if e.code in (401,403,429):
                state["stopped"]=True;raise StopSource()
            raise RuntimeError("http_failure") from None
        except (URLError,TimeoutError,ValueError):
            raise RuntimeError("transport_or_json_failure") from None
    old.request_json=once
    row={"source":name,"index":index,"publication":False,"status":"blocked"}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"source.json"
            sys.argv=["collector","--only",name,"--output",str(p)]
            # Do not publish raw error messages or provider response bodies.
            with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                old.main()
            d=read(p);need(d["country"]=="GB" and d["failures"]==[] and len(d["sources"])==1 and d["summary"]["successfulSources"]==1,"source_contract")
            x=d["sources"][0];need(x["name"]==name and isinstance(x["locations"],list) and bool(x["locations"]) and isinstance(x["tariffs"],list),"source_contract")
            need(x["summary"]["locations"]==len(x["locations"]) and x["summary"]["tariffs"]==len(x["tariffs"]) and x["summary"].get("missingTariffIds") is not None,"source_counts")
            if name=="PoGo Charge":need((x["sourceAudit"] or {}).get("coverageComplete") is True,"pogo_coverage")
            # Exact unique source-local connector keys, never infer missing tariff links.
            keys=set()
            for loc in x["locations"]:
                for evse in loc.get("evses") or []:
                    for co in evse.get("connectors") or []:
                        k=(loc.get("id"),evse.get("evse_id") or evse.get("uid") or evse.get("id"),co.get("id"))
                        need(all(k) and k not in keys,"connector_identity")
                        keys.add(k)
            need(len(keys)==x["summary"]["connectors"],"connector_count")
            b=gzip.compress((json.dumps(d,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode(),mtime=0)
            need(json.loads(gzip.decompress(b))==d,"roundtrip")
            f=out/"candidate.json.gz";f.write_bytes(b)
            row.update(status="component_candidate",file=f.name,sha256=sha(b),bytes=len(b),locations=x["summary"]["locations"],connectors=len(keys),missingTariffIds=len(x["summary"]["missingTariffIds"]),tariffs=len(x["tariffs"]))
    except StopSource:row["reason"]="access_throttle_or_request_budget"
    except (Exception,SystemExit) as e:
        row["reason"]=str(e) if isinstance(e,ValueError) and re.fullmatch(r"[a-z_]{3,60}",str(e)) else "collection_or_contract_failed"
    finally:old.request_json=original
    row.update(state);write(out/"result.json",row);print(json.dumps(row));return row
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--index",type=int,required=True);a.add_argument("--out",type=Path,required=True);p=a.parse_args();main(p.index,p.out)

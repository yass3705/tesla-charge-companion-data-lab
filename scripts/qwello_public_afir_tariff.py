#!/usr/bin/env python3
"""Public Qwello AFIR tariff view: one bounded GET, raw evidence, no publication."""
import argparse, datetime as dt, hashlib, json, os, re, urllib.request
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError

URL="https://tariff-locations-file-production.s3.eu-central-1.amazonaws.com/tariff-view.json"
MAX_BYTES=8*1024*1024
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None
def sha(data): return hashlib.sha256(data).hexdigest()
def now(): return dt.datetime.now(dt.timezone.utc).isoformat()
def atomic(path,data):
    temp=path.with_suffix(path.suffix+".tmp")
    temp.write_bytes(data); os.replace(temp,path)
def dump(path,obj): atomic(path,(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode())
def amount(v):
    if not isinstance(v,dict) or set(v)!={"significand","power"} or type(v["significand"]) is not int or type(v["power"]) is not int or not -9<=v["power"]<=9 or v["significand"]<0: raise ValueError("invalid money component")
    return str(Decimal(v["significand"]).scaleb(v["power"]))
def france(raw):
    rows=json.loads(raw)
    if not isinstance(rows,list) or not rows or any(not isinstance(x,dict) for x in rows): raise ValueError("unexpected tariff view")
    out=[]; seen=set(); held=[]
    for row in rows:
        if row.get("country")!="FRA": continue
        ids=row.get("id")
        if not isinstance(ids,list) or not ids or any(not isinstance(x,str) or not re.fullmatch(r"FRQWC[A-Z0-9]+",x) for x in ids) or len(set(ids))!=len(ids) or set(ids)&seen: raise ValueError("duplicate or invalid exact EVSE ID")
        seen.update(ids)
        if row.get("currency")!="EUR" or not row.get("location") or not row.get("city"): raise ValueError("missing France scope")
        t=row.get("tariff",{})
        if not isinstance(t,dict): raise ValueError("missing tariff")
        version=t.get("version")
        chunks=t.get("chunks") if version=="V2" else [t.get("day"),t.get("night")] if version=="V1" else None
        reasons=[]; scopes=[]
        if type(t.get("gracePeriodMinutes")) is not int or t["gracePeriodMinutes"]<0: reasons.append("unproved_grace_period")
        if not isinstance(chunks,list) or not chunks: reasons.append("unrecognized_tariff_version")
        else:
            minutes=set()
            for chunk in chunks:
                try:
                    win=chunk["time"]; start=win["start"]; end=win["end"]
                    if type(start) is not int or type(end) is not int or not 0<=start<1440 or not 0<=end<=1440 or start==end: raise ValueError("bad period")
                    span=set(range(start,end)) if start<end else set(range(start,1440))|set(range(end))
                    if minutes&span: raise ValueError("overlapping periods")
                    minutes.update(span)
                    scopes.append({"startMinute":start,"endMinute":end,"energyEurPerKwh":amount(chunk["costPerKwh"]),"infrastructureEurPerMinute":amount(chunk["costPerMinute"]),"maxInfrastructureCostEur":amount(chunk["maxCostTime"]) if "maxCostTime" in chunk else None,"unknownFields":sorted(set(chunk)-{"title","costPerMinute","costPerKwh","time","maxCostTime"})})
                except (KeyError,TypeError,ValueError): reasons.append("invalid_tariff_chunk")
            if len(minutes)!=1440: reasons.append("incomplete_day")
            if any(s["unknownFields"] for s in scopes): reasons.append("unrecognized_fee_fields")
        if reasons: held.append({"evseIds":ids,"reasons":sorted(set(reasons))})
        out.append({"evseIds":ids,"stationCity":row["city"],"location":row["location"],"currency":"EUR","version":version,"gracePeriodMinutes":t.get("gracePeriodMinutes"),"scopes":scopes,"reviewReasons":sorted(set(reasons)),"raw":row})
    if not out: raise ValueError("empty France tariff view")
    return {"globalRows":len(rows),"franceRows":len(out),"franceEvseIds":len(seen),"held":held,"stations":out,"publication":False,"qualificationOnly":True}
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True);modes.add_argument("--collect",action="store_true");modes.add_argument("--fixture",type=Path)
    parser.add_argument("--out",type=Path,required=True);a=parser.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    metadata={"schemaVersion":1,"url":URL,"retrievedAt":now(),"fixture":not a.collect,"publication":False}
    if a.collect:
        try:
            with urllib.request.build_opener(NoRedirect()).open(urllib.request.Request(URL,headers={"User-Agent":"TCC public AFIR tariff evidence","Accept":"application/json"}),timeout=30) as r:
                if r.status!=200: raise ValueError("unexpected source status")
                raw=r.read(MAX_BYTES+1)
                metadata.update(httpStatus=r.status,lastModified=r.headers.get("Last-Modified"),etag=r.headers.get("ETag"))
        except HTTPError as e:
            metadata.update(httpStatus=e.code,retryAfter=e.headers.get("Retry-After"),state="stopped")
            dump(a.out/"receipt.json",metadata)
            raise SystemExit(1)
    else: raw=a.fixture.read_bytes()
    if len(raw)>MAX_BYTES: raise ValueError("bounded read exceeded")
    atomic(a.out/"tariff-view.raw.json",raw)
    metadata.update(sha256=sha(raw),bytes=len(raw))
    try:
        normalized=france(raw)
    except (ValueError,TypeError,KeyError):
        metadata["state"]="held_invalid_source"; dump(a.out/"receipt.json",metadata); raise
    dump(a.out/"france-review.json",normalized)
    metadata.update(state="review_only",franceRows=normalized["franceRows"],franceEvseIds=normalized["franceEvseIds"],globalRows=normalized["globalRows"],reviewSHA256=sha((a.out/"france-review.json").read_bytes()))
    dump(a.out/"receipt.json",metadata)
if __name__=="__main__":main()

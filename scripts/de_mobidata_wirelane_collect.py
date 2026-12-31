"""Bounded public MobiData BW Wirelane acquisition, exact location 382083.
Open-data source; no auth token, no alternate access, no redirect or retry.
See https://mobidata-bw.de/pages/breaking-changes and
https://github.com/binary-butterfly/ocpdb/blob/main/docs/access_strategies.md.
Only run on the native scheduled main workflow; tests use injected fake transport.
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.mobidata-bw.de"
PREFIX = "/ocpdb/api/public/ocpi/3.0/"
SOURCE = "datex2_wirelane"
LOCATION = "382083"
MAX_PAGES = 3
MAX_ROWS = 300  # scope budget, not expected completeness count
MAX_BYTES = 4 * 1024 * 1024
USER_AGENT = "Tesla Charge Companion (TCC) tariff qualification"
POLICY = "https://mobidata-bw.de/pages/breaking-changes"
def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def utc(s):
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None: raise ValueError("timezone_required")
    return t.astimezone(dt.timezone.utc)
def atomic(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    tmp.replace(path)
def require(cond, reason):
    if not cond: raise ValueError(reason)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def public_read(url):
    # No authentication, alternate hostname, redirect or retries.
    u = urllib.parse.urlparse(url)
    require(u.scheme=="https" and u.netloc=="api.mobidata-bw.de" and not u.fragment, "invalid_url")
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(urllib.request.Request(url, headers={"User-Agent": USER_AGENT,"Accept":"application/json"}),timeout=30) as resp:
            body=resp.read(MAX_BYTES+1)
            return resp.status, body, resp.headers.get("Retry-After")
    except urllib.error.HTTPError as ex:
        # Keep small public refusal body and stop; never retry the request.
        return ex.code, ex.read(65536), ex.headers.get("Retry-After")

def collect(out, origin, fetch=public_read, clock=now, pause=time.sleep):
    out.mkdir(parents=True, exist_ok=False)
    rec={"schema":"tcc/mobidata-wirelane-native-acquisition/v1","source":SOURCE,
         "locationId":LOCATION,"origin":origin,"accessPolicy":POLICY,
         "retrievalStartedAt":clock(),"requests":[],"complete":False}
    def persist():
        rec["retrievalEndedAt"]=clock()
        atomic(out/"receipt.json",json.dumps(rec,indent=2,sort_keys=True).encode())
    def pull(name,url):
        requested=clock()
        try:
            status,raw,retry_after=fetch(url)
        except Exception as ex:
            rec["requests"].append({"url":url,"requestedAt":requested,"receivedAt":clock(),
                                    "transportError":type(ex).__name__})
            persist()
            raise ValueError("transport_error") from ex
        m={"url":url,"requestedAt":requested,"receivedAt":clock(),"status":status,
           "sha256":sha(raw),"bytes":len(raw),"file":name+".json","retryAfter":retry_after}
        atomic(out/m["file"],raw);rec["requests"].append(m);persist()
        require(status==200 and len(raw)<=MAX_BYTES,"http_"+str(status)+"_or_size")
        pause(3)
        return json.loads(raw)
    persist()
    try:
        registry = pull("sources", BASE+"/ocpdb/api/public/v1/sources")
        attr=[x for x in registry["items"] if x.get("uid")==SOURCE]
        require(len(attr)==1 and attr[0]["static_status"]=="ACTIVE" and attr[0]["realtime_status"]=="ACTIVE"
                and attr[0]["attribution_license"] in ("cc-zero","cc-by/4.0") and attr[0]["attribution_url"],"source_registry_scope")
        loc = pull("location-"+LOCATION,BASE+PREFIX+"locations/"+LOCATION)
        require(loc["id"]==LOCATION and loc["source"]==SOURCE and loc["publish"] is True
                and loc["country"]=="DEU" and loc["operator"]["name"]=="Wirelane GmbH","location_scope")
        counts={}
        for resource in ("tariff-associations","tariffs"):
            url=BASE+PREFIX+resource+"?source_uid="+SOURCE+"&sorted_by=id&limit=100"
            total=None;seen=set();count=0;page_n=0
            while url:
                page_n+=1
                require(page_n<=MAX_PAGES,"page_budget")
                page=pull(resource+"-"+str(page_n),url)
                n=page["total_count"]
                require(type(n) is int and 0<=n<=MAX_ROWS,"scope_budget")
                if total is None: total=n
                require(total==n and isinstance(page["items"],list),"count_drift")
                for row in page["items"]:
                    rid=row["id"]
                    require(row["source"]==SOURCE and isinstance(rid,str) and rid and rid not in seen,
                            "source_identity_or_duplicate")
                    seen.add(rid)
                count+=len(page["items"])
                require(count<=total,"page_count")
                path=page.get("next_path")
                if path:
                    require(page.get("next_offset")==count and count<total and page["items"],"nonadvancing_page")
                    next_url=urllib.parse.urljoin(url,path)
                    u=urllib.parse.urlparse(next_url);q=urllib.parse.parse_qs(u.query)
                    require(u.scheme=="https" and u.netloc=="api.mobidata-bw.de" and u.path==PREFIX+resource
                            and not u.fragment and set(q)=={"source_uid","sorted_by","limit","offset"}
                            and q["source_uid"]==[SOURCE] and q["sorted_by"]==["id"] and q["limit"]==["100"]
                            and q["offset"]==[str(count)],"pagination_scope")
                    url=next_url
                else:
                    require(count==total and not page.get("next_offset"),"terminal_count")
                    url=None
            counts[resource]=count
        rec["scopeCounts"]=counts;rec["complete"]=True
        persist()
        return rec
    except Exception as ex:
        rec["failure"]=type(ex).__name__+":"+str(ex)[:120]
        persist()
        raise

def native_origin():
    keys=("GITHUB_REPOSITORY","GITHUB_REF","GITHUB_EVENT_NAME","GITHUB_WORKFLOW_REF",
          "GITHUB_RUN_ID","GITHUB_RUN_ATTEMPT","GITHUB_SHA")
    v={k:os.environ[k] for k in keys}
    require(v["GITHUB_REPOSITORY"]=="yass3705/tesla-charge-companion-data-lab"
            and v["GITHUB_REF"]=="refs/heads/main"
            # Only the daily timer (daily-readings.yml, GitHub's own account), never a hand.
            and v["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ.get("GITHUB_ACTOR_ID")=="41898282"
            and v["GITHUB_RUN_ATTEMPT"]=="1"
            and v["GITHUB_WORKFLOW_REF"]=="yass3705/tesla-charge-companion-data-lab/.github/workflows/de-mobidata-wirelane-daily.yml@refs/heads/main",
            "native_schedule_only")
    require(v["GITHUB_RUN_ID"].isdigit() and len(v["GITHUB_SHA"])==40,"native_identity")
    return v

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=pathlib.Path)
    args=parser.parse_args()
    collect(args.out,native_origin())

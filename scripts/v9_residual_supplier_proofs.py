#!/usr/bin/env python3
"""Independent bounded diagnostic acquisitions; never publish or activate a source."""
import argparse,json,os,re,sys,time,urllib.error
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,sha
from scripts.v9_global_parent_chains import err
from scripts.v9_verified_renewal_inputs import require
from scripts.v9_uk_manual_price_watch import inspect
from scripts.swiss_national_input import acquire,operator_records
from scripts import collect_swiss_atlas_cpo as atlas
from scripts.v9_global_next_residual import signed
from scripts.v9_waat_shared_map import chain
from v9_rebuild import waat_monta_sharded as ws,waat_monta_public as wp
OFFICIAL={
"CH:ail_emoti":["https://www.ail.ch/aziende/elettricita/prodotti/mobilita-elettrica.html","https://www.emoti.swiss/prezzi/"],
"CH:iwb_basel":["https://www.iwb.ch/servicecenter/oeffentliches-ladenetz/mobilitaet-tarife"],
"CH:ebs_closeout":["https://parkhaushofmatt.ch/tarife/","https://mythenforum.ch/parking/"],
"CH:plenitude_closeout":["https://eniplenitude.com/mobilita-elettrica/tariffe-ricarica-auto-elettrica","https://map.evromandie.ch/?location=81976c4d-c319-4715-820b-3adcbba7dacc","https://www.goingelectric.de/stromtankstellen/Schweiz/Mendrisio/Via-Moree-Via-Moree-16/109549/"]
}
def official(out):
    pages={};blocked=set()
    from urllib.parse import urlsplit
    for url in sorted({u for urls in OFFICIAL.values() for u in urls}):
        host=urlsplit(url).hostname
        if host in blocked:pages[url]={"status":"deferred_host"};continue
        try:pages[url]=inspect(url)
        except urllib.error.HTTPError as e:
            pages[url]={"status":"http_error","httpStatus":e.code}
            if e.code in (403,429):blocked.add(host)
        except Exception as e:pages[url]={"status":"retrieval_failed","exceptionType":type(e).__name__}
        time.sleep(2)
    return {"status":"official_evidence_review_required","sources":{sid:{u:pages[u] for u in urls} for sid,urls in OFFICIAL.items()},"retrievedPages":sum(v["status"]=="retrieved_review_required" for v in pages.values()),"pageCount":len(pages),"automaticTariffAdmission":0}
def collect_atlas(out):
    # Reuse the established public atlas adapter, one runtime key, globally bounded and serial.
    # No retry of any failed API request, and halt the remaining operators on a provider limit.
    ops=[("CH*CCI","cci-direct-tariffs-second-pass.json"),("CH*SOC","soc-direct-tariffs.json"),("CH*CPI","cpi-direct-tariffs-second-pass.json"),("CH*IWB","iwb-direct-tariffs-second-pass.json")]
    d=acquire(out/"national");groups=json.loads((out/"national/national.json").read_bytes())["EVSEData"]
    key=atlas.extract_public_key();original=atlas.api_call;calls=0;halt=False;rows={}
    def bounded(url,key,method="GET",body=None,**kw):
        nonlocal calls,halt
        if halt or calls>=600:halt=True;raise ValueError("atlas_budget_or_limit")
        calls+=1
        status,p=original(url,key,method,body,retries=1,delay=1.0,stop_on_limit=True)
        if status in (401,403,429):halt=True;raise ValueError("atlas_provider_limit_"+str(status))
        require(status==200 and isinstance(p,dict) and isinstance(p.get("data"),list),"atlas_incomplete_response")
        return status,p
    for op,name in ops:
        if halt:rows[op]={"status":"deferred_provider_limit"};continue
        dest=out/"payload"/name
        try:
            with patch.object(atlas,"extract_public_key",lambda:key),patch.object(atlas,"api_call",bounded),patch.object(sys,"argv",["collector","--operator",op,"--name",op,"--output",str(dest),"--delay","1"]):
                atlas.main()
            p=json.loads(dest.read_bytes());records,ambiguous=operator_records(groups,op)
            require(p["operatorId"]==op and p["stations"] and all(s["evseOperator"]==op for s in p["stations"]),"atlas_operator_scope")
            for s in p["stations"]:
                for cp in s.get("chargePoints",[]):
                    require(cp["status"]==200 or (cp["status"] is None and not cp["directTariffs"]),"atlas_failed_detail")
                    for t in cp["directTariffs"]:
                        require(t["attributes"]["is_roaming"] is False and t["emp"]["id"]==t["cpo"]["id"],"atlas_direct_scope")
            rows[op]={"status":"fresh_atlas_candidate_pass","nationalEvseCount":len(records),"ambiguousNationalIds":len(ambiguous),"sha256":sha(dest.read_bytes()),"file":name,"summary":p["summary"],"nationalSha256":d}
        except (Exception,SystemExit) as e:
            dest.unlink(missing_ok=True);rows[op]={"status":"blocked","exceptionType":type(e).__name__,"reason":str(e) if re.fullmatch(r"[a-z0-9_]{3,100}",str(e)) else "atlas_execution_failed"}
    return {"status":"fresh_atlas_review","rows":rows,"requests":calls,"requestBudget":600,"providerLimitHalted":halt,"nationalSha256":d,"automaticTariffAdmission":0}
def waat(out):
    inventory=out/"inventory";r=signed("FR:waat_inventory",inventory)
    previous=out/"previous";p=signed("FR:waat_monta_sharded",previous)
    os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
    # One wide map per station, then detail requests only. Compare against previous narrow map
    # as a diagnostic, not as proof that different generations have identical coverage.
    result=chain(out/"combined",inventory)
    old=ws.validate_output(previous);new=ws.validate_output(out/"combined/shards")
    def index(doc):
        return {s["stationIdNormalized"]:{g["montaGroupId"] for g in s.get("montaGroups") or []} for s in doc["stations"]}
    a,b=index(old),index(new);common=set(a)&set(b)
    result.update(status="live_shared_map_pass_scope_review_pending",inventoryArtifactId=r["artifactId"],previousMapArtifactId=p["artifactId"],historicalStationOverlap=len(common),changedHistoricalMatches=sum(a[s]!=b[s] for s in common),missingHistoricalGroups=sum(len(a[s]-b[s]) for s in common),newHistoricalGroups=sum(len(b[s]-a[s]) for s in common),sameLiveMapTimeNotProven=True)
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--mode",choices=("official","atlas","waat"),required=True);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/rebuild/v9-20261020" and os.environ.get("GITHUB_EVENT_NAME")=="push","review_branch_only")
    require(not a.out.exists(),"new_diagnostic");a.out.mkdir()
    report={"status":"blocked","mode":a.mode,"publication":False,"admitted":False}
    try:report.update({"official":official,"atlas":collect_atlas,"waat":waat}[a.mode](a.out))
    except Exception as e:report.update(**err(e))
    write(a.out/"proof.json",report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("sources","trace","rows")}))
if __name__=="__main__":main()

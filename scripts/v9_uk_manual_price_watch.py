#!/usr/bin/env python3
"""Read official manual-tariff evidence once per page; no automatic price admission."""
import argparse,collections,hashlib,html.parser,json,os,re,sys,time,urllib.error,urllib.parse,urllib.request
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.collect_uk_validated_open_feeds import POGO_OFFICIAL_PRICING,CPS_TARIFF_OVERRIDES,EVOLT_TARIFF_OVERRIDES
from scripts.v9_global_closure import write,sha
from scripts.v9_verified_renewal_inputs import require
class Text(html.parser.HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.hidden=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","noscript"):self.hidden+=1
        if tag in ("p","div","li","tr","h1","h2","h3","br"):self.parts.append(" ")
    def handle_endtag(self,tag):
        if tag in ("script","style","noscript") and self.hidden:self.hidden-=1
        if tag in ("p","div","li","tr","h1","h2","h3"):self.parts.append(" ")
    def handle_data(self,data):
        if not self.hidden:self.parts.append(data)
def targets():
    result={}
    for mode in ("AC","DC"):
        result["POGO-DIRECT-"+mode]={"operator":"PoGo Charge","urls":[POGO_OFFICIAL_PRICING["source"]],"expectedComponents":[{"type":"ENERGY","price":POGO_OFFICIAL_PRICING[mode]}],"scope":mode}
    for rows in (CPS_TARIFF_OVERRIDES,EVOLT_TARIFF_OVERRIDES):
        for tid,t in rows.items():
            result[tid]={"operator":t["party_id"],"urls":t.get("source_urls") or [t["source_url"]],"scope":t["source"],"expectedComponents":[c for e in t["elements"] for c in e["price_components"]],"minimumFee":t.get("tcc_minimum_fee_gbp"),"overstay":t.get("tcc_overstay")}
    # Select only the manual IDs actually present in the last verified live feed;
    # a native tariff may supersede a configured override.
    plan=json.loads((ROOT/"docs/v9-rebuild/evidence/renewal-20261128/global-electroverse-cycle-20261130.json").read_bytes())
    selection=plan["postEcarupInstall"]["manualPriceIds"]
    ids=[v["id"] for v in selection]
    require(len(ids)==12 and len(set(ids))==12 and set(ids)<=set(result),"manual_tariff_scope")
    expected={"PoGo Charge":"PoGo Charge","ChargePlace Scotland":"CPS","Evolt Network":"SSM"}
    require(all(result[v["id"]]["operator"]==expected[v["feed"]] for v in selection),"manual_feed_identity")
    return {i:result[i] for i in ids}
def inspect(url,get=urllib.request.urlopen):
    with get(urllib.request.Request(url,headers={"User-Agent":"TCC/9 public tariff review","Accept":"text/html"}),timeout=30) as resp:
        require(resp.status==200,"page_http_status")
        final=resp.geturl()
        require(urllib.parse.urlsplit(final).scheme=="https","https_required")
        b=resp.read(5_000_001);require(len(b)<=5_000_000,"page_too_large")
        charset=resp.headers.get_content_charset() or "utf-8"
    parser=Text();parser.feed(b.decode(charset,errors="replace"));text=re.sub(r"\s+"," "," ".join(parser.parts)).strip()
    hits=[]
    # Context for manual review only. A matching number cannot prove operator, station, fee or currency scope.
    for m in re.finditer(r"(?i)(?:£\s*\d+(?:[.,]\d+)?|\b\d+(?:[.,]\d+)?\s*p(?:ence)?\s*(?:/|per)\s*kWh|\bCHF\s*\d+(?:[.,]\d+)?|\b\d+(?:[.,]\d+)?\s*(?:CHF|Rp\.|ct\.)|\b(?:tariff|tarif|tariffe|prezzi|ricarica|ladetarif|ladestrom|overstay|connection fee|minimum fee)\b)",text):
        s=text[max(0,m.start()-80):min(len(text),m.end()+100)]
        if s not in hits:hits.append(s)
        if len(hits)>=35:break
    return {"status":"retrieved_review_required","finalUrl":final,"bodySha256":sha(b),"textSha256":sha(text.encode()),"priceContext":hits}
def run(out):
    require(not out.exists(),"new_review");out.mkdir()
    t=targets();pages={};blocked=set()
    for url in sorted({u for v in t.values() for u in v["urls"]}):
        host=urllib.parse.urlsplit(url).hostname
        if host in blocked:pages[url]={"status":"deferred_host"};continue
        try:pages[url]=inspect(url)
        except urllib.error.HTTPError as e:
            pages[url]={"status":"http_error","httpStatus":e.code}
            if e.code in (403,429):blocked.add(host)
        except Exception as e:pages[url]={"status":"retrieval_failed","exceptionType":type(e).__name__}
        time.sleep(2)
    result={"status":"evidence_review_required","retrievedAt":datetime.now(timezone.utc).isoformat(),"manualTariffs":t,"pages":pages,"pageCount":len(pages),"retrievedPages":sum(v["status"]=="retrieved_review_required" for v in pages.values()),"automaticTariffAdmission":0,"publication":False}
    write(out/"proof.json",result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("manualTariffs","pages")}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/rebuild/v9-20261020" and os.environ.get("GITHUB_EVENT_NAME")=="push","review_branch_only")
    run(a.out)

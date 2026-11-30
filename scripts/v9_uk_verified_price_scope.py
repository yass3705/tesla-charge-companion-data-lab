#!/usr/bin/env python3
"""Candidate: preserve inventory and feed-native tariffs; quarantine unverified manual pricing."""
import argparse,copy,gzip,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.collect_uk_validated_open_feeds import summarize
from scripts.v9_global_closure import write,sha
from scripts.v9_verified_renewal_inputs import require,seal
from v9_rebuild import uk_open_feeds
from v9_rebuild.orchestrator import read_sources
S=next(s for s in read_sources() if s["id"]=="UK:validated_open_feeds")
def quarantine(payload,confirmed=()):
    confirmed=set(confirmed)
    require(confirmed<={"POGO-DIRECT-AC","POGO-DIRECT-DC"},"reviewed_manual_scope")
    p=copy.deepcopy(payload);affected=[]
    for s in p["sources"]:
        manual={str(t["id"]) for t in s["tariffs"] if (t.get("tcc_manual_exact_override") or t.get("tcc_current_direct_tariff")) and not (s["name"]=="PoGo Charge" and str(t["id"]) in confirmed)}
        if not manual:continue
        s["tariffs"]=[t for t in s["tariffs"] if str(t["id"]) not in manual]
        affected.append({"feed":s["name"],"ids":sorted(manual),"connectors":0})
        for loc in s["locations"]:
            for evse in loc.get("evses") or []:
                for c in evse.get("connectors") or []:
                    ids=[str(v) for v in c.get("tariff_ids") or []];bad=sorted(set(ids)&manual)
                    if bad:
                        # Keep unresolved references so missing tariff accounting stays explicit.
                        c.pop("tcc_direct_price_gbp_per_kwh",None)
                        c["tcc_unverified_manual_tariff_ids"]=bad
                        affected[-1]["connectors"]+=1
        audit=s.get("sourceAudit")
        if audit and s["name"]=="PoGo Charge":
            audit.pop("directPricing",None);audit["pricingComplete"]=False
            audit["pricingReason"]="manual_official_price_not_revalidated"
        s["summary"]=summarize(s["locations"],s["tariffs"])
        if audit:
            s["summary"]["sourceAudit"]=audit
            if s["name"]=="PoGo Charge":s["summary"]["pricingStatus"]="partial"
    p["summary"]["completeSources"]=sum(s["summary"]["status"]=="complete" for s in p["sources"])
    p["summary"]["partialSources"]=sum(s["summary"]["status"]=="partial" for s in p["sources"])
    p["manualPriceQuarantine"]={"policy":"Manual tariffs not independently revalidated remain unresolved; source-native tariffs unchanged.","affected":affected}
    return p
def verify(before,after,confirmed=()):
    confirmed=set(confirmed)
    require(before["country"]==after["country"]=="GB" and len(before["sources"])==len(after["sources"])==12,"uk_feed_scope")
    require(before["summary"]["totalLocations"]==after["summary"]["totalLocations"] and before["summary"]["totalEvses"]==after["summary"]["totalEvses"] and before["summary"]["totalConnectors"]==after["summary"]["totalConnectors"],"uk_inventory_scope")
    for a,b in zip(before["sources"],after["sources"]):
        require(a["name"]==b["name"] and [t for t in a["tariffs"] if not (t.get("tcc_manual_exact_override") or t.get("tcc_current_direct_tariff")) or (a["name"]=="PoGo Charge" and str(t["id"]) in confirmed)]==b["tariffs"],"uk_native_price_scope")
        require(len(a["locations"])==len(b["locations"]),"uk_locations")
        def strip(c):
            z=copy.deepcopy(c)
            z.pop("tcc_direct_price_gbp_per_kwh",None);z.pop("tcc_unverified_manual_tariff_ids",None)
            return z
        def stripped(s):
            z=copy.deepcopy(s["locations"])
            for loc in z:
                for evse in loc.get("evses") or []:evse["connectors"]=[strip(c) for c in evse.get("connectors") or []]
            return z
        require(stripped(a)==stripped(b),"uk_connector_identity")
        require(not any((t.get("tcc_manual_exact_override") or t.get("tcc_current_direct_tariff")) and not (b["name"]=="PoGo Charge" and str(t["id"]) in confirmed) for t in b["tariffs"]),"uk_manual_price_admitted")
        for loc in b["locations"]:
            for e in loc.get("evses") or []:
                for c in e.get("connectors") or []:
                    if c.get("tcc_unverified_manual_tariff_ids"):require("tcc_direct_price_gbp_per_kwh" not in c,"uk_manual_connector_price")
    return {"feeds":len(after["sources"]),"inventoryPreserved":True,"nativeTariffsPreserved":True,"manualPriceCount":sum(len(r["ids"]) for r in after["manualPriceQuarantine"]["affected"]),"affected":after["manualPriceQuarantine"]["affected"],"publication":False}
def project(source,out,confirmed=()):
    old=uk_open_feeds.validate_output(source);new=quarantine(old,confirmed);proof=verify(old,new,confirmed)
    proof["confirmedManualIds"]=sorted(confirmed)
    require(not out.exists(),"new_uk_output")
    out.mkdir(parents=True);stage=out/"staged"
    for p in (uk_open_feeds.RAW,uk_open_feeds.OUTPUT,uk_open_feeds.REPORT):
        (stage/p).parent.mkdir(parents=True,exist_ok=True)
    write(stage/uk_open_feeds.RAW,new)
    (stage/uk_open_feeds.OUTPUT).write_bytes(gzip.compress((json.dumps(new,ensure_ascii=False,separators=(",",":"))+"\n").encode(),mtime=0))
    write(stage/uk_open_feeds.REPORT,{"country":new["country"],"retrievedAt":new["retrievedAt"],"summary":new["summary"],"failures":new["failures"],"sources":[{"name":s["name"],"summary":s["summary"]} for s in new["sources"]]})
    uk_open_feeds.validate_output(stage)
    row=seal(out,S,stage,parent_sha=None)
    return {**proof,"artifactSetSha256":row["artifact_set_sha256"]}

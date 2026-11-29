#!/usr/bin/env python3
"""National public ad-hoc tariff diagnostic. No production, renewal or ranking."""
import argparse,csv,gzip,io,json,os,re,sys,hashlib
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v9_global_closure import gh,check_zip,sha,write
from scripts.v9_g2_atlante_public_tariff_audit import fetch,norm
REQ=ROOT/"migration/v9/g2-qualicharge-national-audit-request.json"
UTC=timezone.utc

def csv_rows(data):
    csv.field_size_limit(30_000_000)
    text=data.decode("utf-8-sig")
    # Determine the delimiter from the header only, not large quoted JSON fields.
    expected={"raw","start","end","id_pdc_itinerance"}
    matches=[]
    for delimiter in (",",";","\t"):
        reader=csv.DictReader(io.StringIO(text,newline=""),delimiter=delimiter,strict=True)
        if set(reader.fieldnames or [])==expected and len(reader.fieldnames)==4:
            matches.append(reader)
    if len(matches)!=1: raise ValueError("csv_header_contract")
    for row in matches[0]:
        if None in row or any(v is None for v in row.values()):raise ValueError("csv_row_width")
        yield row

def instant(value):
    value=value.strip()
    if not value: return None
    d=datetime.fromisoformat(value.replace("Z","+00:00"))
    if d.tzinfo is None: raise ValueError("timezone_missing")
    return d

def validity(row,now):
    try:
        start=instant(row["start"]) if row["start"].strip().lower() not in ("-infinity",) else datetime.min.replace(tzinfo=UTC)
        end=instant(row["end"]) if row["end"].strip().lower() not in ("infinity","+infinity") else None
    except ValueError:return "unknown_window"
    if start is None:return "unknown_window"
    if end is not None and end<=start:return "invalid_window"
    if start>now:return "future"
    if end is not None and end<=now:return "expired"
    return "current"

def dec(v):
    if isinstance(v,bool) or v is None:return None
    try:
        d=Decimal(str(v))
        return d if d.is_finite() and d>=0 else None
    except (InvalidOperation,ValueError):return None

def objects(obj):
    if isinstance(obj,list):
        return [v for x in obj for v in objects(x)]
    if not isinstance(obj,dict):return []
    if isinstance(obj.get("elements"),list):return [obj]
    return [v for k in ("tariff","tariffs") if k in obj for v in objects(obj[k])]

def analyse(raw):
    out={"flags":set(),"simple":set(),"shapes":set(),"restrictions":set(),"components":set(),"unknown":False}
    try: obj=json.loads(raw)
    except (ValueError,TypeError):
        out["flags"].add("invalid_json");out["unknown"]=True;return out
    if isinstance(obj,dict):out["shapes"].update(k for k in obj if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,60}",k))
    elif isinstance(obj,list):out["shapes"].add("list")
    else:out["shapes"].add("scalar")
    tariffs=objects(obj)
    if not tariffs:out["flags"].add("unrecognized_tariff_shape");out["unknown"]=True;return out
    for t in tariffs:
        currency=t.get("currency")
        if currency!="EUR":out["flags"].add("non_eur_or_missing_currency")
        es=t["elements"]
        if not es:out["flags"].add("empty_elements");continue
        simple=len(es)==1 and currency=="EUR" and not any(t.get(k) is not None for k in ("min_price","max_price","minPrice","maxPrice","start_date_time","end_date_time","startDateTime","endDateTime","tariff_alt_text","tariff_alt_url"))
        for e in es:
            if not isinstance(e,dict):out["unknown"]=True;continue
            restriction=e.get("restrictions")
            if restriction:
                out["flags"].add("restricted");simple=False
                if isinstance(restriction,dict):out["restrictions"].update(k for k in restriction if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,60}",k))
            pcs=e.get("price_components",e.get("priceComponents"))
            if not isinstance(pcs,list) or not pcs:
                out["flags"].add("missing_components");out["unknown"]=True;continue
            for c in pcs:
                if not isinstance(c,dict):out["unknown"]=True;continue
                kind=c.get("type")
                if kind not in ("ENERGY","TIME","PARKING_TIME","FLAT"):
                    out["flags"].add("unsupported_component");out["unknown"]=True;continue
                out["components"].add(kind)
                price=dec(c.get("price"));vat=dec(c.get("vat"));step=dec(c.get("step_size",c.get("stepSize")))
                if price is None:out["flags"].add("invalid_price")
                else:out["flags"].add("numeric_"+kind)
                if vat is None:out["flags"].add("missing_vat")
                if step is None or step<=0 or step!=step.to_integral_value():out["flags"].add("missing_or_invalid_step")
                # OCPI candidate conversion only. Never assume VAT or billing equivalence.
                if simple and len(pcs)==1 and kind=="ENERGY" and price is not None and vat is not None and vat<=100 and step==1:
                    out["simple"].add(price*(1+vat/100))
    if len(tariffs)!=1 or out["unknown"] or len(out["simple"])!=1:out["simple"].clear()
    if out["unknown"]:out["flags"].add("unknown_structure")
    return out

def load_gz_json(b):return json.loads(gzip.decompress(b))
def read_unique(z,suffix,digest):
    names=[n for n in z.namelist() if n.endswith("/"+suffix) or n==suffix]
    if len(names)!=1:raise ValueError("national_object_missing_or_ambiguous")
    b=z.read(names[0])
    if sha(b)!=digest:raise ValueError("national_object_hash")
    return b

def restore_national(p):
    n=p["national"]; a=gh("actions/artifacts/"+str(n["artifact"]))
    run=a.get("workflow_run") or {}
    if a.get("expired") or run.get("id")!=n["run"] or run.get("head_sha")!=n["codeSha"] or a.get("digest")!="sha256:"+n["zipSha256"]:raise ValueError("national_artifact_origin")
    raw=gh("actions/artifacts/"+str(n["artifact"])+"/zip",binary=True)
    with check_zip(raw,n["zipSha256"]) as z:
        static=load_gz_json(read_unique(z,"data/national/france-irve-static-v9/all.json.gz",n["allSha256"]))
        dynamic=load_gz_json(read_unique(z,"data/national/france-irve-dynamic-status-v9.json.gz",n["dynamicSha256"]))
    active=set(dynamic["enServicePdcIds"]); ids={};collision=set();raw_count=set()
    for s in static:
        for g in s[8]:
            for ident in g[6]:
                raw_count.add(ident)
                k=norm(ident)
                mode=str(g[2]).upper()
                op=str(s[5] or "UNKNOWN").strip()
                # Public IRVE operator, only safe characters/length in aggregate labels.
                op=re.sub(r"[^\w .&+()/,'-]"," ",op)[:100] or "UNKNOWN"
                if k in ids and (ids[k]["station"]!=s[0] or ids[k]["id"]!=ident or ids[k]["operator"]!=op):collision.add(k)
                r=ids.setdefault(k,{"station":s[0],"id":ident,"operator":op,"modes":set(),"active":ident in active})
                r["modes"].add(mode)
    if len(raw_count)!=n["staticCount"] or len(active)!=n["activeCount"] or not active<=raw_count:raise ValueError("national_counts")
    for k in collision:ids.pop(k,None)
    return ids,{"artifact":n["artifact"],"generatedAt":dynamic["generatedAt"],"staticCount":len(raw_count),"activeCount":len(active),"normalizedCollisionCount":len(collision),"eligibleAfterCollision":sum(r["active"] for r in ids.values())}

def archived_comparison():
    directory=ROOT/"reports/france/tariff-coverage"
    report=json.loads((directory/"latest.json").read_bytes())
    files=report["checksums"]
    evse=directory/"evse-latest.jsonl.gz";prices=directory/"cpo-prices-latest.jsonl.gz"
    for f in (evse,prices):
        if sha(f.read_bytes())!=files[f.name]:raise ValueError("historical_archive_hash")
    baseline={};direct_prices=defaultdict(set)
    with gzip.open(evse,"rt",encoding="utf-8") as f:
        for line in f:
            r=json.loads(line);k=norm(r["evseIdNormalise"])
            if k in baseline:raise ValueError("historical_archive_duplicate")
            baseline[k]=set(r["cpo"]["directSourceFiles"])
    with gzip.open(prices,"rt",encoding="utf-8") as f:
        for line in f:
            r=json.loads(line);v=r.get("rawValidatedRow")
            if not isinstance(v,dict):continue
            # Explicit historic per-kWh field only, numerical comparison, not full cost.
            amount=dec(v.get("pricePerKwhEur"))
            if amount is not None:direct_prices[norm(r["irveEvseId"])].add(amount)
    return baseline,direct_prices,{"generatedAt":report["generatedAt"],"evseCount":len(baseline),"checksums":{f.name:files[f.name] for f in (evse,prices)},"scope":"historical_archive_not_current_preproduction"}

def atlante_comparison(p):
    a=p["atlante"];raw=gh("actions/artifacts/"+str(a["artifact"])+"/zip",binary=True)
    with check_zip(raw,a["zipSha256"]) as z:
        m=z.read("manifest.json")
        if sha(m)!=a["manifestSha256"]:raise ValueError("atlante_manifest")
        r=json.loads(m)["sources"][0];b=z.read(r["artifact"])
        if sha(b)!=r["sha256"]:raise ValueError("atlante_object")
        doc=load_gz_json(b)
    result=defaultdict(set)
    for s in doc["locations"]:
        for c in s["connectors"]:
            price=dec(c.get("pricePerKwhEur"))
            if price is not None:result[norm(c["evseId"])].add(price)
    if len(result)!=1517:raise ValueError("atlante_count")
    return result

def main(out):
    p=json.loads(REQ.read_bytes()); now=datetime.now(UTC)
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"auditAt":now.isoformat(),"status":"incomplete","publication":False,"renewalQualified":False,"channelEquivalenceProven":False,"replacementAuthorized":False,"source":"public_ad_hoc_only"}
    stage="restore_national"
    try:
        ids,result["national"]=restore_national(p)
        stage="restore_historical_comparison"
        baseline,prices,result["historicalComparison"]=archived_comparison()
        stage="restore_atlante"
        atl=atlante_comparison(p)
        # No GitHub token is passed to the public provider.
        for k in ("GH_TOKEN","GITHUB_TOKEN"):os.environ.pop(k,None)
        stage="public_metadata"
        meta=json.loads(fetch(p["datasetUrl"],8_000_000))
        if meta["id"]!=p["datasetId"] or meta["organization"]["slug"]!="qualicharge" or meta["license"]!="lov2" or meta.get("private"):raise ValueError("dataset_scope")
        matches=[r for r in meta["resources"] if str(r.get("title","")).strip().lower()=="qualicharge-irve-tarifs"]
        if len(matches)!=1 or str(matches[0].get("format","")).lower()!="csv":raise ValueError("tariff_resource_contract")
        r=matches[0];stage="public_csv"
        data=fetch(r["url"],30_000_000)
        result["resource"]={"id":r["id"],"lastModified":r.get("last_modified"),"sha256":sha(data),"bytes":len(data)}
        stats=Counter();prefixes=defaultdict(Counter);coverage=defaultdict(Counter);details=defaultdict(Counter);schema=Counter();restrictions=Counter();component_types=Counter()
        observed=set();current=set();numeric=set();unknown=set();simple=defaultdict(set);shapes=Counter();validity_counts=Counter()
        for row in csv_rows(data):
            stats["rows"]+=1
            k=norm(row["id_pdc_itinerance"])
            if not k:stats["missing_pdc_id"]+=1;continue
            observed.add(k)
            prefix=k[:5] if re.fullmatch(r"FR[A-Z0-9]{3}E[A-Z0-9]+",k) else "OTHER_OR_INVALID"
            prefixes[prefix]["rows"]+=1
            v=validity(row,now);validity_counts[v]+=1
            a=analyse(row["raw"])
            schema.update(a["flags"]);shapes.update(a["shapes"]);restrictions.update(a["restrictions"]);component_types.update(a["components"])
            if k in ids:
                details[ids[k]["operator"]].update(a["flags"]|a["components"]|{v})
            if v!="current":continue
            current.add(k)
            if any(f.startswith("numeric_") for f in a["flags"]):numeric.add(k)
            if a["unknown"] or not a["simple"]:unknown.add(k)
            simple[k].update(a["simple"])
        if not stats["rows"]:raise ValueError("empty_tariff_csv")
        for k in observed:
            prefix=k[:5] if re.fullmatch(r"FR[A-Z0-9]{3}E[A-Z0-9]+",k) else "OTHER_OR_INVALID"
            c=prefixes[prefix];c["distinct_pdcs"]+=1;c["current_pdcs"]+=int(k in current);c["matched_static"]+=int(k in ids);c["matched_active"]+=int(k in ids and ids[k]["active"])
        by_source=defaultdict(Counter);comparison=Counter();atlcomp=Counter()
        for k,r in ids.items():
            c=coverage[r["operator"]]
            mode="AC_DC" if {"AC","DC"}<=r["modes"] else "DC" if "DC" in r["modes"] else "AC" if "AC" in r["modes"] else "UNKNOWN"
            c["static"]+=1;c["static_"+mode]+=1;c["observed_static"]+=int(k in observed)
            if not r["active"]:continue
            c["active"]+=1;c["active_"+mode]+=1
            c["observed_active"]+=int(k in observed);c["current_active"]+=int(k in current);c["current_"+mode]+=int(k in current)
            c["numeric_component_active"]+=int(k in numeric)
            comparable=k in current and k not in unknown and len(simple[k])==1
            c["simple_ocpi_ttc_candidate"]+=int(comparable)
            if k in baseline:
                c["historical_baseline_overlap"]+=1
                c["historical_direct"]+=int(bool(baseline[k]))
                c["historical_direct_and_current_qualicharge"]+=int(bool(baseline[k]) and k in current)
                c["historical_no_direct_but_current_numeric"]+=int(not baseline[k] and k in numeric)
                c["historical_no_direct_but_simple_candidate"]+=int(not baseline[k] and comparable)
                for source in baseline[k]:
                    x=by_source[source];x["historical_active_overlap"]+=1;x["qualicharge_current"]+=int(k in current);x["numeric_component"]+=int(k in numeric);x["simple_candidate"]+=int(comparable)
            else:c["not_in_historical_baseline"]+=1
            if comparable and len(prices.get(k,set()))==1:
                key="same_within_0.005" if abs(next(iter(simple[k]))-next(iter(prices[k])))<=Decimal("0.005") else "different"
                comparison[key]+=1;c["historical_energy_"+key]+=1
        for k,amounts in atl.items():
            atlcomp["reference_pdcs"]+=1;atlcomp["observed"]+=int(k in observed);atlcomp["current"]+=int(k in current);atlcomp["matched_active"]+=int(k in ids and ids[k]["active"])
            if k in current and k not in unknown and len(simple[k])==len(amounts)==1:
                atlcomp["same_within_0.005" if abs(next(iter(simple[k]))-next(iter(amounts)))<=Decimal("0.005") else "different"]+=1
        result.update(status="national_diagnostic_complete",rows=dict(stats),validity=dict(validity_counts),distinctPdc=len(observed),currentPdc=len(current),numericCurrentPdc=len(numeric),simpleTtcCandidates=sum(k not in unknown and len(v)==1 for k,v in simple.items()),matchedStatic=len(observed&ids.keys()),matchedActive=sum(k in observed and r["active"] for k,r in ids.items()),currentMatchedActive=sum(k in current and r["active"] for k,r in ids.items()),unmatched=len(observed-ids.keys()),byOperator={k:dict(v) for k,v in coverage.items()},byIdPrefix={k:dict(v) for k,v in prefixes.items()},tariffFlagsByOperator={k:dict(v) for k,v in details.items()},schemaFlags=dict(schema),rootKeys=dict(shapes),restrictionKeys=dict(restrictions),componentTypes=dict(component_types),historicalSourceCoverage={k:dict(v) for k,v in by_source.items()},historicalEnergyNumericalComparison=dict(comparison),atlanteNumericalComparison=dict(atlcomp),limitations=["IRVE 24 November fixed scope, not real-time","Historical direct-price archive is not the latest runtime","OCPI TTC candidate requires explicit VAT and no conditional or extra components, not runtime qualification","Direct app/channel and all costs not proven","Single download does not prove renewal reliability","No raw rows or customer data exported"])
    except Exception as e:
        result.update(status="incomplete",stage=stage,exceptionType=type(e).__name__)
        # Only known diagnostic text; no arbitrary exception or raw supplier rows.
        if isinstance(e,ValueError) and re.fullmatch(r"[a-z_]{3,80}",str(e)):result["rule"]=str(e)
        if isinstance(e,csv.Error):result["rule"]="csv_parse_error"
        if getattr(e,"code",None) and isinstance(e.code,int):result["httpStatus"]=e.code
        raise
    finally:
        write(out/"result.json",result)
        print(json.dumps({k:v for k,v in result.items() if k not in {"byOperator","byIdPrefix","tariffFlagsByOperator","historicalSourceCoverage"}},ensure_ascii=False,default=str))

def selftest():
    text=io.StringIO(newline=""); w=csv.writer(text);w.writerow(["raw","start","end","id_pdc_itinerance"])
    raw=json.dumps({"currency":"EUR","elements":[{"price_components":[{"type":"ENERGY","price":0.5,"vat":20,"step_size":1}]}],"padding":"x"*150000})
    w.writerow([raw,"2026-01-01T00:00:00Z","","FR*ABC*E1"])
    row=list(csv_rows(text.getvalue().encode()))[0]
    assert row["raw"]==raw and validity(row,datetime(2026,11,29,tzinfo=UTC))=="current"
    a=analyse(raw);assert a["simple"]=={Decimal("0.6")}
    d=json.loads(raw);d["elements"][0]["price_components"].append({"type":"FLAT","price":1,"vat":20,"step_size":1})
    assert not analyse(json.dumps(d))["simple"]
    d=json.loads(raw);del d["elements"][0]["price_components"][0]["vat"]
    assert not analyse(json.dumps(d))["simple"]
    assert analyse("invalid")["unknown"]
    row["end"]="2026-02-01T00:00:00Z";assert validity(row,datetime(2026,11,29,tzinfo=UTC))=="expired"
    print("National diagnostic synthetic checks PASS")
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path);ap.add_argument("--self-test",action="store_true");a=ap.parse_args()
    if a.self_test:selftest()
    else:
        if not a.out:ap.error("--out required")
        main(a.out)

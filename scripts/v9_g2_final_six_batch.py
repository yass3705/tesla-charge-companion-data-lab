#!/usr/bin/env python3
"""Six residual transfers, one independent result each; no automatic admission."""
import argparse,gzip,json,os,re,sys,tempfile,hashlib,math,shutil,io,zlib
from pathlib import Path
from collections import Counter
from urllib.request import Request,urlopen
from urllib.error import HTTPError
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,check_zip,sha,write,REPO_ID
from scripts.v9_g2_operator_unification import need,read,restore_receipt,avia
from scripts.atlante.extract_atlante import validate_unified,country_view
from scripts.v9_g2_atlante_avia_scope import fetch_national,national_index,norm
from v9_rebuild import uk_connected_kerb_operator as cko,uk_connected_kerb_app as ck,suc_tracker as suc
PLAN=ROOT/"migration/v9/g2-final-six-batch-request.json"
def archive(run,head,aid,digest,size=None):
    a=gh("actions/artifacts/"+str(aid));o=a["workflow_run"]
    need(not a["expired"] and a["digest"]=="sha256:"+digest and o["id"]==run and o["head_sha"]==head and o["repository_id"]==REPO_ID,"origin")
    b=gh("actions/artifacts/"+str(aid)+"/zip",binary=True);need(len(b)==a["size_in_bytes"] and (size is None or size==len(b)),"size")
    return check_zip(b,digest)
def atlante(out,p):
    e=read(ROOT/p["atlante"]);f=e["files"][0]
    with archive(e["runId"],e["headSha"],e["artifactId"],e["artifactZipSha256"],e["artifactZipBytes"]) as z:
        need(set(z.namelist())=={x["path"] for x in e["files"]},"entries")
        for x in e["files"]:
            b=z.read(x["path"]);need(len(b)==x["bytes"] and sha(b)==x["sha256"],"file_hash")
        b=z.read(f["path"]);d=json.loads(gzip.decompress(b));validate_unified(d)
    old=read(ROOT/p["atlanteProjection"]);of=old["files"][0]
    with archive(old["runId"],old["runHeadSha"],old["artifactId"],old["artifactZipSha256"],old["artifactZipBytes"]) as z:
        names=[n for n in z.namelist() if n==of["path"] or n.endswith("/"+of["path"])]
        need(len(names)==1,"projection_path");ob=z.read(names[0]);need(sha(ob)==of["sha256"] and len(ob)==of["bytes"],"projection_hash")
        legacy=json.loads(gzip.decompress(ob))
    fr=country_view(d,"FR");it=country_view(d,"IT")
    def index(rows,legacy=False):
        result={}
        for s in rows:
            for c in s["connectors"]:
                k=(s["id"],c["evseId"],c["connectorId"])
                need(k not in result,"duplicate")
                result[k]=(c["pricePerKwhEur"],c["powerKw"],c["connectorType"],c["kind"] if legacy else ("DC" if c["powerType"].upper()=="DC" else "AC"),c["status"],c["statusLastUpdated"])
        return result
    need(index(fr["locations"])==index(legacy["locations"],True),"fr_semantic_parity")
    need({x["id"] for x in fr["locations"]}=={x["id"] for x in legacy["locations"]} and len(fr["locations"])==177 and len(it["locations"])==469 and len(index(fr["locations"]))==1517 and len(index(it["locations"]))==1879,"counts")
    (out/f["path"]).write_bytes(b)
    return {"status":"unified_dependency_parity_pass","frStations":177,"frConnectors":1517,"itStations":469,"itConnectors":1879,"fileSha256":f["sha256"],"sourceRun":e["runId"],"legacyProjectionRun":old["runId"],"freshAcquisition":False,"runtimeParity":"pending_cli","renewalQualified":False}
def avia_check(out,p):
    orig=read(ROOT/"migration/v9/g2-operator-unification-request.json");proof=avia(out,orig)
    a=orig["avia"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["zipSha256"]) as z:
        c=json.loads(z.read("scoped-candidate.json"));n=json.loads(z.read("national-avia-identity.json"))
    raw,doc=fetch_national();current=national_index(doc)
    old={norm(x["id"]) for x in n["evse"]};priced={norm(x["evseId"]) for x in c["connectors"]}
    need(old==priced and len(old)==591,"prior_scope")
    matches=set(current)&priced
    failure_uuid="419ba664-5dc1-59bb-a3be-9a9cd7578fa3"
    failure_station_exact=norm(failure_uuid) in {norm(v[1]) for v in current.values()}
    # A missing UUID equality is not a proof of a different physical station.
    result={"status":"national_scope_unchanged" if set(current)==old else "national_scope_changed","priorEvse":len(old),"currentEvse":len(current),"exactMatches":len(matches),"missing":len(set(current)-priced),"extra":len(priced-set(current)),"failedDetailUuidExactNationalStationMatch":failure_station_exact,"failureOutsideNationalProven":False,"nationalSha256":sha(raw),"strictRenewalQualified":False,"supplierCalls":0,"publicNationalCalls":1}
    if set(current)==old:
        write(out/"national-scoped-candidate.json",c)
    return result
def kerb(out,p):
    with tempfile.TemporaryDirectory() as t:
        stage=Path(t);receipt=restore_receipt(p["ckReceipt"],stage);cko.validate_output(stage)
        base=cko.read_gzip(stage/cko.LOCATIONS)
        public={x["id"]:x for x in base["locations"] if x.get("publish") is True}
        ids=list(public)
        incidents=read(ROOT/p["oldIncidents"])["individualResults"]["GB:connected_kerb_app"]
        dep=incidents["result.json"]["dependencies"][0]
        need(dep["artifactId"]==receipt["artifactId"] and dep["setSha256"]==receipt["artifactSetSha256"],"signed_parent")
        events=incidents["typed-events.json"]
        need(len(events)==122 and all(e.get("code")=="connected_kerb_guest_failure" and type(e.get("stationIndex")) is int and 0<=e["stationIndex"]<len(ids) for e in events),"incident_indices")
        # Index is defined by validate_app_output against this exact public baseline.
        tariffs=cko.read_gzip(stage/cko.TARIFFS)["tariffs"];by_tariff={x["id"]:x for x in tariffs}
        historical=cko.read_gzip(ROOT/ck.DETAILS) if (ROOT/ck.DETAILS).is_file() else {}
        hist_by={x.get("operatorLocationId"):x for x in historical.get("records",[])}
        rows=[]
        for e in events:
            sid=ids[e["stationIndex"]];loc=public[sid]
            evses=loc.get("evses") or [];refs=[v.get("physical_reference") for v in evses if v.get("physical_reference")]
            conn=[c for v in evses for c in v.get("connectors") or []]
            h=hist_by.get(sid) or {}
            rows.append({"stationIndex":e["stationIndex"],"operatorLocationId":sid,"httpStatus":e.get("httpStatus"),"reasonKind":e.get("reasonKind"),"evseCount":len(evses),"connectors":len(conn),"physicalReferenceCount":len(refs),"allTariffReferencesKnown":all(t in by_tariff for c in conn for t in c.get("tariff_ids",[])),"historicalGuestDetailPresent":isinstance(h.get("location"),dict),"historicalGuestBaselineMatches":historical.get("operatorBaselineCollectedAt")==base["collectedAt"],"resolution":"unresolved_guest_scope_no_price_inference"})
        write(out/"station-incident-ledger.json",{"baselineCollectedAt":base["collectedAt"],"baselineArtifact":receipt["artifactId"],"sourceRun":46195606781,"rows":rows,"publication":False})
        return {"status":"exact_incident_ledger_prepared","publicLocations":len(public),"events":len(rows),"uniqueStations":len({x["operatorLocationId"] for x in rows}),"httpStatusCounts":dict(Counter(str(x["httpStatus"]) for x in rows)),"historicalGuestDetailMatches":sum(x["historicalGuestDetailPresent"] for x in rows),"historicalSameBaseline":historical.get("operatorBaselineCollectedAt")==base["collectedAt"],"supplierCalls":0,"strictRenewalQualified":False}
def shell(out,p):
    from scripts import shell_recharge_official as s
    samples=[]
    for x in s.REPRESENTATIVE_RENDERED_SAMPLES:
        k=x["key"]
        try:
            a=s.render_station_tariff(s.SOURCES[k]);v=a.get("eurPerKwh");fee=a.get("sessionFeeEur")
            need(type(v) in (int,float) and math.isfinite(v) and v>=0,"energy")
            need(fee is None or type(fee) in (int,float) and math.isfinite(fee) and fee>=0,"fee")
            samples.append({"key":k,"url":s.SOURCES[k],**a,"rankable":False,"feeScope":"station_sample_not_independently_proven"})
        except Exception as e:samples.append({"key":k,"status":"render_failed","exceptionType":type(e).__name__})
    policy={"url":p["shellPolicy"]}
    try:
        status,body=s.fetch(p["shellPolicy"]);t=s.norm(s.text_from_html(body));policy.update(httpStatus=status,sha256=sha(body.encode()),cardMention="carte" in t,appMention="application" in t,amount035=bool(re.search(r"0[,.]35",t)))
    except Exception as e:policy["exceptionType"]=type(e).__name__
    write(out/"shell-station-candidate.json",{"country":"FR","operator":"Shell Recharge","samples":samples,"policy":policy,"nationwideTariff":None,"directAppFee":None,"publication":False,"runtimeAdmission":False})
    return {"status":"station_samples_for_scope_review","sampleCount":len(samples),"rendered":sum("eurPerKwh" in x for x in samples),"observedEnergy":[x.get("eurPerKwh") for x in samples],"observedFee":[x.get("sessionFeeEur") for x in samples],"policy":policy,"strictRenewalQualified":False}
def suc_check(out,p):
    from scripts.suc_tracker import core
    historical=suc.validate_output(ROOT)
    result={"status":"published_format_unresolved","historicalExport":historical["exportStationCount"],"sourceUrl":core.SOURCE_URL,"supplierCalls":1}
    try:
        req=Request(core.SOURCE_URL,headers={"User-Agent":"TCC-SuC-comparison/1.0","Accept":"application/json","Accept-Encoding":"identity"})
        with urlopen(req,timeout=60) as resp:
            raw=resp.read(20_000_001);result.update(httpStatus=resp.status,responseBytes=len(raw),contentEncoding=resp.headers.get("Content-Encoding","identity").lower())
            need(resp.geturl()==core.SOURCE_URL and len(raw)<=20_000_000,"transport")
        decoded=raw
        encoding=result["contentEncoding"]
        if encoding=="gzip" or raw.startswith(b"\x1f\x8b"):
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:decoded=z.read(20_000_001)
            result["decodedAs"]="gzip"
        elif encoding=="deflate":
            z=zlib.decompressobj();decoded=z.decompress(raw,20_000_001);need(z.eof and not z.unconsumed_tail,"deflate")
            result["decodedAs"]="deflate"
        elif encoding not in ("identity",""):
            result["status"]="unsupported_declared_encoding";return result
        need(len(decoded)<=20_000_000,"expanded_limit")
        doc=json.loads(decoded.decode("utf-8-sig"));core.validate_source(doc)
        need(core.parse_date(historical["sourceGeneratedAt"])<=core.parse_date(doc["generatedAt"])<=core.parse_date(core.now()),"generation")
        with tempfile.TemporaryDirectory() as t:
            fixture=Path(t)/"source.json";write(fixture,doc);suc.run(out/"candidate",fixture=fixture)
            meta=suc.validate_output(out/"candidate")
        result.update(status="source_format_and_conversion_pass",sourceGeneratedAt=meta["sourceGeneratedAt"],exportStationCount=meta["exportStationCount"],withoutComparableTariff=meta["withoutComparableTariff"])
    except HTTPError as e:result.update(status="provider_http_rejected",httpStatus=e.code)
    except Exception as e:result.update(exceptionType=type(e).__name__,status="published_format_or_contract_unresolved")
    return result
def evyve(out,p):
    d=read(ROOT/p["evyveBlock"]);need(d["status"]=="provider_scope_blocked","scope_block")
    return {"status":"provider_authorization_required","priorRun":d["runId"],"priorJob":d["jobId"],"officialAccessRequest":"https://forms.gle/tJCAi6pm4rZt513t8","supplierCalls":0,"strictRenewalQualified":False,"next":"provider-confirmed EVYVE PCPR scope; no reuse of other operator credential"}
def main(index,out):
    p=read(PLAN);registry=read(ROOT/"v9_rebuild/sources.json")["sources"]
    need(len(registry)==135 and sum(x["github_handoff"]!="unverified" for x in registry)==p["registryBefore"] and set(x["id"] for x in registry if x["github_handoff"]=="unverified")==set(p["ids"]+p["acceptedNonblocking"]),"registry_scope")
    sid=p["ids"][index];out.mkdir(parents=True,exist_ok=True)
    fn=[atlante,avia_check,shell,kerb,suc_check,evyve][index]
    row={"sourceId":sid,"index":index,"runId":int(os.environ["GITHUB_RUN_ID"]),"publication":False,"registryIncrement":0}
    try:row.update(fn(out,p))
    except Exception as e:row.update(status="diagnostic_failed",exceptionType=type(e).__name__,rule=str(e) if isinstance(e,ValueError) and re.fullmatch(r"[a-z_]{3,80}",str(e)) else "unclassified")
    write(out/"result.json",row);print(json.dumps(row,ensure_ascii=False))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--index",type=int,required=True);a.add_argument("--out",type=Path,required=True);p=a.parse_args();main(p.index,p.out)

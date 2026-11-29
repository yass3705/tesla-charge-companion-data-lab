#!/usr/bin/env python3
"""Four residuals: independent artifact verification and bounded transport diagnosis."""
import argparse, gzip, io, json, os, sys, tempfile, zlib
from pathlib import Path
from collections import Counter
from urllib.request import Request, urlopen
from urllib.error import HTTPError
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_g2_final_six_batch import archive, need, read, write, sha, atlante
from scripts.atlante.extract_atlante import validate_unified
from v9_rebuild import uk_connected_kerb_app as ck, suc_tracker as suc
from scripts.suc_tracker import core
PLAN=ROOT/"migration/v9/g2-final-four-request.json"
LIMIT=20_000_000

def format_kind(raw):
    if raw.startswith(b"\x1f\x8b"): return "gzip"
    if raw.startswith(b"\x28\xb5\x2f\xfd"): return "zstd"
    if raw.startswith(b"PK\x03\x04"): return "zip"
    if raw.startswith(b"BZh"): return "bzip2"
    if raw.startswith(b"\xfd7zXZ\x00"): return "xz"
    if raw.startswith((b"\xff\xfe\x00\x00",b"\x00\x00\xfe\xff")): return "utf32_bom"
    if raw.startswith((b"\xff\xfe",b"\xfe\xff")): return "utf16_bom"
    if raw.startswith(b"\xef\xbb\xbf"): return "utf8_bom"
    if raw.lstrip()[:1] in (b"{",b"["): return "json_prefix"
    if raw.lstrip().lower().startswith((b"<!doctype html",b"<html")): return "html"
    return "unrecognized"

def decode(raw,encoding):
    if encoding=="gzip" or format_kind(raw)=="gzip":
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f: data=f.read(LIMIT+1)
    elif encoding=="deflate":
        z=zlib.decompressobj(); data=z.decompress(raw,LIMIT+1)
        need(z.eof and not z.unconsumed_tail and not z.unused_data,"deflate")
    elif encoding in ("identity",""):
        data=raw
    else:
        raise ValueError("unsupported_declared_encoding")
    need(len(data)<=LIMIT,"expanded_limit")
    return json.loads(data) # standard JSON encoding detection, including UTF16/32

def check_suc(out,r):
    historical=suc.validate_output(ROOT)
    r.update(historicalExport=historical["exportStationCount"],historicalGeneration=historical["sourceGeneratedAt"],supplierCalls=1,status="published_format_unresolved")
    try:
        req=Request(core.SOURCE_URL,headers={"User-Agent":"TCC-SuC-comparison/1.0","Accept":"application/json","Accept-Encoding":"identity"})
        with urlopen(req,timeout=60) as response:
            raw=response.read(LIMIT+1)
            enc=response.headers.get("Content-Encoding","identity").strip().lower()
            r.update(httpStatus=response.status,responseBytes=len(raw),bodySha256=sha(raw),bodyClass=format_kind(raw),contentEncoding=enc if enc in ("identity","gzip","deflate","br","zstd","") else "other")
            typ=response.headers.get_content_type()
            r["declaredType"]=typ if typ in ("application/json","application/octet-stream","application/gzip","text/html","text/plain") else "other"
            need(response.geturl()==core.SOURCE_URL and len(raw)<=LIMIT,"transport")
        doc=decode(raw,enc)
        core.validate_source(doc)
        need(core.parse_date(historical["sourceGeneratedAt"])<=core.parse_date(doc["generatedAt"])<=core.parse_date(core.now()),"generation")
        with tempfile.TemporaryDirectory() as t:
            fixture=Path(t)/"source.json";write(fixture,doc);suc.run(out/"candidate",fixture=fixture)
            meta=suc.validate_output(out/"candidate")
        r.update(status="source_format_and_conversion_pass",sourceGeneratedAt=meta["sourceGeneratedAt"],exportStationCount=meta["exportStationCount"],withoutComparableTariff=meta["withoutComparableTariff"])
    except HTTPError as e:r.update(status="provider_http_rejected",httpStatus=e.code)
    except UnicodeDecodeError as e:r.update(exceptionType=type(e).__name__,decodeErrorOffset=e.start)
    except Exception as e:
        r.update(exceptionType=type(e).__name__)
        if isinstance(e,json.JSONDecodeError):r["jsonErrorOffset"]=e.pos

def main(i,out):
    p=read(PLAN); sid=p["sources"][i]; a=p["artifacts"][i];out.mkdir(parents=True,exist_ok=True)
    r={"sourceId":sid,"priorRun":p["priorRun"],"priorArtifact":a["id"],"priorZipSha256":a["sha"],"runId":int(os.environ["GITHUB_RUN_ID"]),"registryIncrement":0,"publication":False,"supplierCalls":0,"strictRenewalQualified":False}
    try:
        with archive(p["priorRun"],p["priorHead"],a["id"],a["sha"],a["bytes"]) as z:
            prev=json.loads(z.read("result.json"))
            need(prev["sourceId"]==sid and prev["runId"]==p["priorRun"],"prior_identity")
            r["priorStatus"]=prev["status"];r["priorArchiveVerified"]=True
            if i==0:
                files=[n for n in z.namelist() if n!="result.json"]
                need(len(files)==1,"atlante_entry")
                b=z.read(files[0]);need(sha(b)==prev["fileSha256"],"atlante_file_hash")
                validate_unified(json.loads(gzip.decompress(b)))
                r.update(atlante(out,read(ROOT/"migration/v9/g2-final-six-batch-request.json")))
                r["status"]="data_lab_parity_verified_cli_runtime_pending"
            elif i==1:
                ledger=json.loads(z.read("station-incident-ledger.json")); rows=ledger["rows"]
                need(len(rows)==prev["events"] and len({x["operatorLocationId"] for x in rows})==prev["uniqueStations"],"incident_identity")
                r.update(status="guest_404_external_unresolved",failedStations=len(rows),httpStatusCounts=dict(Counter(str(x["httpStatus"]) for x in rows)),historicalDetailPresent=sum(x["historicalGuestDetailPresent"] for x in rows),sameBaseline=sum(x["historicalGuestBaselineMatches"] for x in rows),allTariffReferencesKnown=sum(x["allTariffReferencesKnown"] for x in rows),noPhysicalReference=sum(not x["physicalReferenceCount"] for x in rows))
                # Historical data is not reattributed to the new operator snapshot.
                try:
                    h=ck.validate_app_output(ROOT)
                    r.update(lastGoodContract="pass",lastGoodResolvedConnectors=h["resolvedConnectors"],lastGoodUnresolvedConnectors=h["unresolvedConnectors"])
                except Exception as e:r.update(lastGoodContract="not_verified",lastGoodExceptionType=type(e).__name__)
                write(out/"station-incident-ledger.json",ledger)
            elif i==2:check_suc(out,r)
            else:
                r.update(status="provider_authorization_required",secretPresent=os.environ.get("EVYVE_SECRET_PRESENT")=="true",providerScopeVerified=False,credentialReadByScript=False)
    except Exception as e:r.update(status="diagnostic_failed",exceptionType=type(e).__name__)
    write(out/"result.json",r);print(json.dumps(r,ensure_ascii=False))

def self_test():
    sample={"schemaVersion":2,"stations":[]}
    for enc in ("utf-8","utf-16","utf-32"):
        need(decode(json.dumps(sample).encode(enc),"identity")==sample,"json_encoding_test")
    raw=json.dumps(sample).encode()
    need(decode(gzip.compress(raw),"identity")==sample,"gzip_test")
    need(decode(zlib.compress(raw),"deflate")==sample,"deflate_test")
    need(format_kind(b"\x28\xb5\x2f\xfd")=="zstd","zstd_marker_test")
    try:decode(b"\x80","identity")
    except (UnicodeError,ValueError):pass
    else:raise AssertionError("invalid input accepted")

if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--index",type=int,required=True);a.add_argument("--out",type=Path,required=True);args=a.parse_args();self_test();main(args.index,args.out)

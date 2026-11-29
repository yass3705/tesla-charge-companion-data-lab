#!/usr/bin/env python3
"""All remaining G2 transfers in one workflow; no changes to last-good or publication."""
import argparse, contextlib, hashlib, html, io, json, os, re, runpy, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlparse
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"scripts"))
from v9_rebuild.orchestrator import read_sources, run_source, artifact_digest
from v9_rebuild.failure_diagnostics import process_failure
from scripts.v9_global_closure import active_overlap, safe_process
from v9_rebuild import delmonicos_watch as d, shell_official as sh, suc_tracker as suc
from scripts.suc_tracker import core
from v9_g2_bump_checkpoint_transport import scan

PLAN=ROOT/"migration/v9/g2-residual-parallel-request.json"
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,sort_keys=True,ensure_ascii=False)+"\n")
def load():
    p=json.loads(PLAN.read_text())
    registry={x["id"]:x for x in read_sources()}
    pending={k for k,v in registry.items() if v["github_handoff"]=="unverified"}
    assert len(registry)==135 and len(pending)==12 and p["technicalVerified"]==123
    assert {x["source"] for x in p["rows"]}==pending-set(p["acceptedNonblocking"])|{"FR:bump_tariffs"}
    assert len(p["rows"])==11 and len({x["source"] for x in p["rows"]})==11
    return p,registry
def preflight(source,out,host):
    assert os.readlink("/proc/self/ns/net")!=host
    assert all(x.split()[0]=="lo" for x in Path("/proc/net/route").read_text().splitlines()[1:] if x.strip())
    p,_=load(); entry=next(x for x in p["rows"] if x["source"]==source)
    suites=[]
    for name in entry["suites"]:
        start=time.monotonic()
        result=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",name,"-v"],cwd=ROOT,capture_output=True,text=True,timeout=600)
        content=result.stdout+"\n"+result.stderr
        matches=re.findall(r"^Ran ([0-9]+) tests? in ",content,re.M)
        n=int(matches[-1]) if matches else 0
        skipped=re.findall(r"^OK \(skipped=([0-9]+)\)$",content,re.M)
        failures=re.findall(r"^(FAIL|ERROR): ([A-Za-z0-9_. ()-]{1,200})$",content,re.M)
        suites.append({"suite":name,"tests":n,"status":"PASS" if n and result.returncode==0 and not skipped else "FAIL_OR_PARTIAL","exitCode":result.returncode,"failures":[{"kind":k,"test":v} for k,v in failures]})
    dirty=subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],cwd=ROOT,text=True)
    result={"sourceId":source,"status":"PASS" if all(x["status"]=="PASS" for x in suites) and not dirty else "FAIL","networkIsolated":True,"supplierCalls":0,"headSha":os.environ.get("GITHUB_SHA"),"suites":suites,"trackedCheckoutUnchanged":not dirty,"publication":False}
    write(out/"qualification.json",result)
    if result["status"]!="PASS":raise SystemExit(1)

def normalize_page(raw):
    s=raw.decode("utf-8","ignore")
    s=re.sub(r"<(?:script|style)[^>]*>.*?</(?:script|style)>"," ",s,flags=re.I|re.S)
    s=html.unescape(re.sub(r"<[^>]+>"," ",s)).replace("\xa0"," ")
    return re.sub(r"\s+"," ",s).strip().lower()

ORNE="https://orne-transition.fr/nos-services/collectivites/bornes-de-recharge-irve/"
YUTZ="https://yutz.connectandgo.fr/tarifs/"
def delmonicos_semantics(pages,seed):
    a=normalize_page(pages[ORNE]);b=normalize_page(pages[YUTZ])
    scope=seed["validatedOverlayYutz"]
    archive=scope["noSubscription"]
    assert archive=={"dayUpTo25KwEurPerKwh":0.38,"nightUpTo25KwEurPerKwh":0.29,"from50KwEurPerKwh":0.53}
    assert scope["sourceUrl"]==YUTZ and scope["status"]=="validated-separate-territorial-overlay"
    assert all(x["directTariff"]["energyEurPerKwh"]==0.35 for x in seed["directMapped"]["stations"])
    # The explicitly reviewed first-party semantics, not an arbitrary number match.
    checks={
       "orne_unique_ttc":bool(re.search(r"tarif unique\s+0,35\s*€\s*ttc\s*/\s*kwh\s+identique sur l.ensemble du parc",a)),
       "orne_delmonicos_channel":"application gratuite delmonicos" in a,
       "orne_operator_scope":"communauté de communes du pays orne moselle" in a,
    }
    start=b.find("sans abonnement");end=b.find("avec abonnement",start+1)
    section=b[start:end] if start>=0 and end>start else ""
    checks["yutz_no_subscription"]=bool(re.search(r"0\s*€\s*/\s*mois",section))
    day=section.find("tarifs de jour");night=section.find("tarifs de nuit")
    dpart=section[day:night] if day>=0 and night>day else "";npart=section[night:] if night>=0 else ""
    checks["yutz_day_exact"]=bool(re.search(r"de 8h à 20h.*?jusqu.à 25\s*kw\s+0,38\s*€/kwh.*?à partir de 50\s*kw\s+0,53\s*€/kwh",dpart))
    checks["yutz_night_exact"]=bool(re.search(r"de 20h à 8h.*?jusqu.à 25\s*kw\s+0,29\s*€/kwh.*?à partir de 50\s*kw\s+0,53\s*€/kwh",npart))
    checks["yutz_day_fee"]=all(x in dpart for x in ["15 min","0,10 € la minute","0,20 € la minute"])
    checks["yutz_night_fee"]=all(x in npart for x in ["14h","10 €ttc/heure","1h30","0,20 € la minute","3h"])
    return checks
def official_bytes(url):
    req=Request(url,headers={"User-Agent":"TeslaChargeCompanion/9 delmonicos-tariff-watch","Accept":"text/html,*/*"})
    with urlopen(req,timeout=30) as resp:
        assert resp.status==200 and urlparse(resp.geturl()).hostname==urlparse(url).hostname
        raw=resp.read(5_000_001)
        assert len(raw)<=5_000_000
        return raw
def historical_page_runner(pages):
    def runner(command,**kwargs):
        def fixture(req,*args,**kw):
            return io.BytesIO(pages[req.full_url])
        cwd=Path.cwd()
        try:
            os.chdir(kwargs["cwd"])
            with patch("urllib.request.urlopen",side_effect=fixture),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                try:runpy.run_path(command[1],run_name="__main__")
                except SystemExit as exc:return SimpleNamespace(returncode=int(exc.code),stdout="",stderr="")
            return SimpleNamespace(returncode=0,stdout="",stderr="")
        finally:os.chdir(cwd)
    return runner
def candidate(spec,root,adapter):
    out=root/"candidate"
    item=run_source(spec,out,attempts=1,runner=adapter)
    if item.get("status")!="ok":
        shutil.rmtree(out,ignore_errors=True)
        return {"status":"candidate_rejected","reason":item.get("reason")}
    manifest={"schema_version":1,"status":"complete","sources":[item]}
    write(out/"manifest.json",manifest)
    scan(out)
    return {"status":"candidate_pending_independent_review","artifactSetSha256":item["artifact_set_sha256"],"fileCount":len(item["files"])}

def delmonicos_review(spec,root,record):
    seed=json.loads((ROOT/d.DATA).read_text());pages={u:official_bytes(u) for u in (ORNE,YUTZ)}
    checks=delmonicos_semantics(pages,seed);record["semanticChecks"]=checks
    if not all(checks.values()):
        record["status"]="semantic_review_required"
        return
    # Observe exact current hashes using the existing script against the unchanged seed.
    with tempfile.TemporaryDirectory(dir=root) as temp:
        tmp=Path(temp); (tmp/d.DATA).parent.mkdir(parents=True);shutil.copy2(ROOT/d.DATA,tmp/d.DATA)
        (tmp/d.SCRIPT).parent.mkdir(parents=True);shutil.copy2(ROOT/d.SCRIPT,tmp/d.SCRIPT)
        runner=historical_page_runner(pages)
        assert runner([sys.executable,str(tmp/d.SCRIPT)],cwd=tmp).returncode==0
        observed=json.loads((tmp/d.DATA).read_text())
        old=dict(seed);new=dict(observed);old.pop("refresh");new.pop("refresh");assert old==new
        hashes=observed["refresh"]["sourceHashes"]
        assert set(hashes)=={ORNE,YUTZ} and all(re.fullmatch(r"[a-f0-9]{64}",v) for v in hashes.values())
        reviewed=dict(seed);reviewed["refresh"]=dict(seed["refresh"],sourceHashes=hashes)
        seedpath=tmp/"reviewed-seed.json";write(seedpath,reviewed)
        record["oldSourceHashes"]=seed["refresh"]["sourceHashes"];record["reviewedSourceHashes"]=hashes
        def adapter(command,**kw):
            d.run(Path(command[command.index("--out")+1]),seed=seedpath,runner=runner)
            return SimpleNamespace(returncode=0)
        record.update(candidate(spec,root,adapter))
        record["tariffValuesUnchanged"]=True

def suc_review(spec,root,record):
    # Same published URL, exactly one request; classify the representation,
    # never guess a replacement endpoint or persist a non-JSON response.
    req=Request(core.SOURCE_URL,headers={"User-Agent":"TCC-SuC-comparison/1.0","Accept":"application/json","Accept-Encoding":"identity"})
    try:
        with urlopen(req,timeout=60) as response:
            status=response.status;headers=response.headers
            final=urlparse(response.geturl());original=urlparse(core.SOURCE_URL)
            exact=(final.scheme,final.hostname,final.path,final.query)==(original.scheme,original.hostname,original.path,original.query)
            data=response.read(20_000_001)
    except HTTPError as exc:
        record.update(status="supplier_http_rejected",httpStatus=exc.code);return
    encoding=str(headers.get("Content-Encoding","")).lower().strip()
    record.update(httpStatus=status,responseBytes=len(data),exactPublishedEndpoint=exact,
                  encodingClass=encoding if encoding in ("gzip","br","deflate","identity") else "none" if not encoding else "other",
                  bodySignature="gzip" if data.startswith(b"\x1f\x8b") else "zip" if data.startswith(b"PK\x03\x04") else "utf8_bom" if data.startswith(b"\xef\xbb\xbf") else "json" if data.lstrip().startswith((b"{",b"[")) else "html" if data.lstrip().lower().startswith((b"<html",b"<!doctype")) else "other")
    if status!=200 or not exact or len(data)>20_000_000:
        record["status"]="published_transport_unverified";return
    # Only ordinary JSON or the declared standard gzip representation of the same URL.
    if encoding=="gzip" and record["bodySignature"]=="gzip":
        import gzip
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as f: data=f.read(20_000_001)
        except (OSError,EOFError):
            record["status"]="invalid_gzip";return
        if len(data)>20_000_000:record["status"]="oversized_decoded_response";return
    elif encoding not in ("","identity"):
        record["status"]="unsupported_encoding";return
    try:
        payload=json.loads(data);core.validate_source(payload)
    except (ValueError,TypeError,UnicodeError):
        record["status"]="published_payload_contract_invalid";return
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        fixture=Path(tmp)/"source.json";write(fixture,payload)
        def adapter(command,**kw):
            suc.run(Path(command[command.index("--out")+1]),fixture=fixture)
            return SimpleNamespace(returncode=0)
        record.update(candidate(spec,root,adapter))

def shell_review(spec,root,record):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        temp=Path(tmp);out=temp/"review";out.mkdir()
        result=subprocess.run([sys.executable,str(ROOT/sh.SCRIPT),"--out",str(out)],cwd=temp,capture_output=True,text=True,timeout=1800)
        if result.returncode:
            record.update(status="render_failed",diagnostic=safe_process(process_failure(result)));return
        payload=json.loads((out/"shell_recharge_official_france.json").read_text())
        rows=payload.get("representativeStationChecks",[])
        record["stationSamples"]=[{k:x.get(k) for k in ("key","url","eurPerKwh","sessionFeeEur","powerKwObserved")} for x in rows]
        record["uniformNationalRateProven"]=False
        record["historicalRepresentativeEurPerKwh"]=0.64
        def adapter(command,**kw):
            def copy_renderer(command,**kwargs):
                target=Path(command[command.index("--out")+1]);target.mkdir(parents=True,exist_ok=True)
                for name in ("shell_recharge_official_france.json","SUMMARY.md"):shutil.copy2(out/name,target/name)
                return SimpleNamespace(returncode=0,stdout="",stderr="")
            sh.run(Path(command[command.index("--out")+1]),runner=copy_renderer)
            return SimpleNamespace(returncode=0)
        record.update(candidate(spec,root,adapter))
        if record["status"]!="candidate_pending_independent_review":
            record["status"]="exact_sample_review_required"
def collect(source,root):
    p,registry=load();entry=next(x for x in p["rows"] if x["source"]==source)
    root.mkdir(parents=True,exist_ok=True)
    proof=json.loads((root/"qualification.json").read_text())
    assert proof["sourceId"]==source and proof["status"]=="PASS" and proof["networkIsolated"] and proof["supplierCalls"]==0
    record={"sourceId":source,"mode":entry["mode"],"priorRunId":p["priorResidualRun"],"priorArtifactId":entry["priorArtifactId"],"priorReason":entry["priorReason"],"status":"protected_hold","attempts":0,"nextAction":entry["nextAction"],"lastGoodPreserved":True,"publication":False,"headSha":os.environ["GITHUB_SHA"],"runId":int(os.environ["GITHUB_RUN_ID"])}
    try:
        if entry["mode"]=="validated_transfer_checkpoint_correction":
            record.update(status="transfer_verified_checkpoint_fixture_qualified",receiptRunId=46258324573)
        elif entry["mode"]=="offline_safety_correction":
            record["status"]="safety_fix_qualified_resume_transport_still_open"
        elif entry["mode"].startswith("live_"):
            if active_overlap(source):
                record["status"]="concurrent_provider_scope_unconfirmed";return
            os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
            record["attempts"]=1
            if source=="FR:delmonicos_watch":delmonicos_review(registry[source],root,record)
            elif source=="GL:suc_tracker":suc_review(registry[source],root,record)
            elif source=="FR:shell_recharge_official":shell_review(registry[source],root,record)
        else:
            record["status"]="protected_diagnostic_qualified_no_authorized_change"
            record["namedRuntimePrerequisites"]=registry[source].get("secret_names",[])
    except Exception as exc:
        record["status"]="review_or_collection_failed";record["exceptionType"]=type(exc).__name__
        shutil.rmtree(root/"candidate",ignore_errors=True)
    finally:
        write(root/"result.json",record);scan(root)
        print(json.dumps(record))
def summary(root,out):
    p,_=load();rows=[]
    for entry in p["rows"]:
        folder=root/("tcc-v9-parallel-result-"+entry["slug"])
        path=folder/"result.json"
        if path.is_file():
            row=json.loads(path.read_text());assert row["sourceId"]==entry["source"] and row["publication"] is False
        else:
            q=folder/"qualification.json"
            row={"sourceId":entry["source"],"status":"qualification_failed_or_result_unavailable","attempts":0,"priorArtifactId":entry["priorArtifactId"],"qualification":json.loads(q.read_text()) if q.is_file() else None}
        rows.append(row)
    write(out,{"schemaVersion":1,"registered":135,"technicalVerifiedBefore":123,"nonblocking":2,"blockingBefore":10,"newVerifiedHandoffs":0,"rows":rows,"publication":False,"candidateAdmission":"independent_review_required"})
def main():
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest="action",required=True)
    a=sub.add_parser("qualify");a.add_argument("--source",required=True);a.add_argument("--out",type=Path,required=True);a.add_argument("--host-netns",required=True)
    a=sub.add_parser("collect");a.add_argument("--source",required=True);a.add_argument("--out",type=Path,required=True)
    a=sub.add_parser("summary");a.add_argument("--results",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if args.action=="qualify":preflight(args.source,args.out,args.host_netns)
    elif args.action=="collect":collect(args.source,args.out)
    else:summary(args.results,args.out)
if __name__=="__main__":main()

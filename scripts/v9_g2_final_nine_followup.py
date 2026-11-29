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

PLAN=ROOT/"migration/v9/g2-final-nine-followup-request.json"
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,sort_keys=True,ensure_ascii=False)+"\n")
def load():
    p=json.loads(PLAN.read_text())
    registry={x["id"]:x for x in read_sources()}
    pending={k for k,v in registry.items() if v["github_handoff"]=="unverified"}
    assert len(registry)==135 and len(pending)==11 and p["technicalVerified"]==124
    assert {x["source"] for x in p["rows"]}==pending-set(p["acceptedNonblocking"])
    assert len(p["rows"])==9 and len({x["source"] for x in p["rows"]})==9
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
    write(out,{"schemaVersion":1,"registered":135,"technicalVerifiedBefore":124,"nonblocking":2,"blockingBefore":9,"newVerifiedHandoffs":0,"rows":rows,"publication":False,"candidateAdmission":"independent_review_required"})

# Final nine: separate qualification of historical shapes and fresh bounded
# collection; public documentation review is never a successful transfer.
from scripts.v9_global_closure import restore, gh, check_zip
from v9_rebuild.orchestrator import validated_dependency, run_isolated_process
from v9_rebuild import waat_monta_public as waat, swiss_easy_closeouts as soc
from soc_exact_checkpoint import digest as soc_digest
from soc_tariff_public_projection import project_soc_tariffs
import gzip
import math

def insist(ok,code):
    if not ok:
        raise ValueError(code)

def sha_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def kind(value):
    return "null" if value is None else "bool" if type(value) is bool else "num" if type(value) in (float,int) else "str" if isinstance(value,str) else "dict" if isinstance(value,dict) else "list" if isinstance(value,list) else "invalid"

# Exact historical public field paths and scalar types; no new fields accepted.
# Privacy-sensitive fields remain prohibited even if present in an archive.
def schema_walk(value, shape, path=(), learn=False):
    k=kind(value)
    if learn:
        shape.setdefault(path,set()).add(k)
    else:
        insist(k in shape.get(path,set()),"archive_shape_mismatch")
        if k=="num":insist(math.isfinite(value),"nonfinite")
        if k=="str":
            insist(len(value)<=12000 and not re.search(r"bearer\s+[A-Za-z0-9._-]{12,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.|(?:https?://[^/\s]+/[^ \s]*[?&](?:token|key|auth|session)=)|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",value,re.I),"private_or_unbounded_value")
    if k=="dict":
        for key,v in value.items():
            if not learn:
                n=re.sub(r"[^a-z0-9]","",key.lower())
                insist(not re.search(r"authorization|cookie|secret|password|credential|accesstoken|refreshtoken|apikey|sessionid|userid|customerid|accountid|email|telephone|phonenumber|creditcard|paymentcard",n),"private_field")
            schema_walk(v,shape,path+(key,),learn)
    elif k=="list":
        for v in value:schema_walk(v,shape,path+("[]",),learn)

def archived(source):
    shape={}
    if source=="FR:waat_monta_public":
        with gzip.open(ROOT/waat.OUTPUT,"rt",encoding="utf-8") as f:
            data=json.load(f)
        rows=data["directGroups"]
    else:
        data=json.loads((ROOT/soc.SOC).read_text())
        rows=[{k:p[k] for k in ("chargePoint","status","directTariffs","error") if k in p} for s in data["stations"] for p in s.get("chargePoints",[]) if p.get("status")==200]
        rows=[dict(x,error=None,directTariffs=project_soc_tariffs(x["directTariffs"])) for x in rows]
    insist(bool(rows),"archive_empty")
    for row in rows:schema_walk(row,shape,learn=True)
    return rows,shape

def verify_archive(source,root):
    rows,shape=archived(source)
    accepted=0
    for row in rows:
        try:schema_walk(row,shape)
        except ValueError:continue
        accepted+=1
    # At least one genuine archived payload must satisfy the strict exporter
    # policy. Others remain rejected; no loosening at runtime.
    insist(accepted>0,"no_safe_archived_unit")
    if source=="CH:easy_closeouts":insist(accepted==len(rows),"soc_projection_incomplete")
    result={"sourceId":source,"archivedUnits":len(rows),"safeArchivedUnits":accepted,"fieldPathCount":len(shape),"unknownFieldRejected":False,"privateFieldRejected":False}
    for key,label in (("tcc_unrecognized_field_fixture","unknownFieldRejected"),("private_email","privateFieldRejected")):
        try:schema_walk(dict(rows[0],**{key:"fixture"}),shape)
        except ValueError:result[label]=True
    insist(all(result[k] for k in ("unknownFieldRejected","privateFieldRejected")),"archive_negative_gate")
    write(root/"archive-qualification.json",result)
    return shape

def verify_prior_transport():
    # Independently download both prior immutable fixture ZIPs from Actions.
    expected={15311134106:"cb3c2a5f7af1ae4f8c7b93111fb9efd4f67b3a0066d95f0c9f76b009003b1480",15311352954:"5bda6f72c8b504f1fb8f18ffd6e22f3345784a733b6f774ce39c2736f4c11f56"}
    report=None
    for aid,sha in expected.items():
        meta=gh(f"actions/artifacts/{aid}")
        insist(not meta.get("expired") and meta.get("digest")=="sha256:"+sha and (meta.get("workflow_run") or {}).get("id")==46264250374,"prior_transport_origin")
        raw=gh(f"actions/artifacts/{aid}/zip",binary=True)
        insist(len(raw)==meta["size_in_bytes"],"prior_transport_size")
        with check_zip(raw,sha) as z:
            if aid==15311134106:
                insist(set(z.namelist())=={"waat.json","soc.json","manifest.json"},"prior_fixture_entries")
                m=json.loads(z.read("manifest.json"))
                insist(hashlib.sha256(z.read("manifest.json")).hexdigest()=="39f216c33799540dcaa2f9213071f420a6c31f61aa28b990a0b5e9fe9f1c56e7","prior_manifest_digest")
                for f in ("waat.json","soc.json"):
                    insist(m["files"][f]=={"bytes":len(z.read(f)),"sha256":hashlib.sha256(z.read(f)).hexdigest()},"prior_fixture_file")
            else:
                insist(z.namelist()==["qualification.json"],"prior_report_entries")
                report=json.loads(z.read("qualification.json"))
    insist(report["status"]=="PASS" and report["supplierCalls"]==0 and len(report["sources"])==2 and all(x["cooldownEnforced"] and x["replayedSuccesses"]==0 for x in report["sources"]),"prior_resume_proof")
    return {"runId":46264250374,"zipDigestsVerified":2,"fixtureOnly":True}

def check_unit_hashes(path):
    # Native JS serialization is essential for WAAT hashes.
    code="""import fs from 'node:fs';import crypto from 'node:crypto';
const s=JSON.parse(fs.readFileSync(process.argv[1]));
for(const b of Object.values(s.phases))for(const r of Object.values(b.successes)){
 if(crypto.createHash('sha256').update(JSON.stringify(r.value)).digest('hex')!==r.sha256)process.exit(1);
}"""
    subprocess.run(["node","--input-type=module","-e",code,str(path)],check=True,capture_output=True,timeout=60)

def export_checkpoint(source,cp,out,shape):
    insist(cp.is_file() and not cp.is_symlink() and 0<cp.stat().st_size<=100000000,"checkpoint_file")
    state=json.loads(cp.read_bytes())
    common={"schemaVersion","source","binding","notBefore"}
    insist(state.get("schemaVersion")==1 and state.get("source")==source and re.fullmatch(r"[a-f0-9]{64}",state.get("binding","")) and type(state.get("notBefore")) in (int,float) and math.isfinite(state["notBefore"]) and state["notBefore"]>=0,"checkpoint_envelope")
    counts={}
    if source=="FR:waat_monta_public":
        insist(set(state)==common|{"phases"} and isinstance(state["phases"],dict) and set(state["phases"])<= {"map","group"},"waat_envelope")
        check_unit_hashes(cp)
        for phase,b in state["phases"].items():
            insist(set(b)=={"plan","successes"} and re.fullmatch(r"[a-f0-9]{64}",b["plan"]) and isinstance(b["successes"],dict),"waat_phase")
            counts[phase]=len(b["successes"])
            for key,row in b["successes"].items():
                insist(set(row)=={"sha256","value"} and re.fullmatch(r"[a-f0-9]{64}",row["sha256"]),"unit_envelope")
                v=row["value"]
                if phase=="map":
                    insist(set(v)=={"calls","groups","stationKey"} and v["stationKey"]==key and type(v["calls"]) is int and v["calls"]>=1 and isinstance(v["groups"],list),"map_unit")
                    for g in v["groups"]:schema_walk(g,shape,("group",))
                elif v.get("directWaatEvidence") is False:
                    insist(set(v)=={"childrenStatus","detailStatus","directWaatEvidence","key"} and v["key"]==key and v["detailStatus"]==200 and v["childrenStatus"] in (None,200),"negative_group")
                else:
                    insist(v.get("directWaatEvidence") is True and v.get("key")==key and v.get("detailStatus")==200,"positive_group")
                    schema_walk(v,shape)
    else:
        insist(set(state)==common|{"plan","successes"} and re.fullmatch(r"[a-f0-9]{64}",state["plan"]) and isinstance(state["successes"],dict),"soc_envelope")
        counts["point"]=len(state["successes"])
        for key,row in state["successes"].items():
            insist(re.fullmatch(r"\d+:\d+",key) and set(row)=={"sha256","value"} and soc_digest(row["value"])==row["sha256"],"soc_unit_digest")
            v=row["value"]
            insist(set(v)=={"chargePoint","status","directTariffs","error"} and v["status"]==200 and v["error"] is None,"soc_unit")
            schema_walk(v,shape)
            for tariff in v["directTariffs"]:
                emp=tariff.get("emp") or {};cpo=tariff.get("cpo") or {}
                e=emp.get("id") or (emp.get("attributes") or {}).get("id")
                c=cpo.get("id") or (cpo.get("attributes") or {}).get("id")
                insist(e and e==c and (tariff.get("attributes") or {}).get("is_roaming") is False,"soc_not_direct")
    insist(sum(counts.values())>0,"no_successful_units")
    out.mkdir(exist_ok=False)
    try:
        target=out/"checkpoint.json"
        shutil.copyfile(cp,target)
        insist(sha_file(cp)==sha_file(target),"checkpoint_copy")
        manifest={"schemaVersion":1,"source":source,"status":"checkpoint_only","mode":"live","producer":{"runId":int(os.environ["GITHUB_RUN_ID"]),"attempt":int(os.environ["GITHUB_RUN_ATTEMPT"]),"headSha":os.environ["GITHUB_SHA"]},"binding":state["binding"],"notBefore":state["notBefore"],"successfulUnits":counts,"file":{"path":"checkpoint.json","bytes":target.stat().st_size,"sha256":sha_file(target)},"promotionAllowed":False}
        write(out/"manifest.json",manifest)
        scan(out)
        return {"status":"exported_pending_independent_review","manifestSha256":sha_file(out/"manifest.json"),"successfulUnits":counts,"notBefore":state["notBefore"]}
    except Exception:
        shutil.rmtree(out,ignore_errors=True)
        raise

def scan_candidate(path):
    scan(path)
    # Inspect uncompressed contents as well; only temporary bytes, never upload.
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)
        for i,p in enumerate(path.rglob("*.gz")):
            with gzip.open(p,"rb") as f:data=f.read(100000001)
            insist(len(data)<=100000000,"candidate_gzip_oversized")
            (target/str(i)).write_bytes(data)
        scan(target)

def checkpoint_collect(source,root,registry,record):
    shape=verify_archive(source,root)
    record["priorTransport"]=verify_prior_transport()
    if active_overlap(source):
        record["status"]="concurrent_provider_scope_unconfirmed";return
    with tempfile.TemporaryDirectory(prefix="tcc-final-nine-") as tmp:
        temp=Path(tmp);cp=temp/"checkpoint.json";candidate_root=temp/"collection"
        if source=="FR:waat_monta_public":
            dep=candidate_root/"input_dependencies/FR_waat_inventory"
            record["dependency"]=restore(registry["FR:waat_inventory"],dep)
        for name in ("GH_TOKEN","GITHUB_TOKEN"):os.environ.pop(name,None)
        os.environ["TCC_G2_DIAGNOSTIC_PATH"]=str(temp/"typed-events.jsonl")
        record["attempts"]=1
        if source=="FR:waat_monta_public":
            probe=subprocess.run(["node","--input-type=module","-e","import('playwright-core')"],cwd=ROOT,capture_output=True,timeout=30)
            if probe.returncode:
                record.update(status="browser_dependency_not_available",attempts=0);return
        def adapter(command,**kw):
            cmd=list(command)+["--checkpoint",str(cp)]
            return run_isolated_process(cmd,**kw)
        item=run_source(registry[source],candidate_root,attempts=1,timeout_s=3600,runner=adapter)
        record["collectorStatus"]=item.get("status")
        record["collectorReason"]=item.get("reason")
        if item.get("status")=="ok":
            stage=root/"candidate"
            stage.mkdir()
            try:
                shutil.copytree(candidate_root/"objects",stage/"objects")
                write(stage/"manifest.json",{"schema_version":1,"status":"complete","sources":[item]})
                scan_candidate(stage)
                record.update(status="candidate_pending_independent_review",artifactSetSha256=item["artifact_set_sha256"],fileCount=len(item["files"]))
            except Exception:
                shutil.rmtree(stage,ignore_errors=True)
                record["status"]="candidate_export_rejected"
        else:
            record["status"]="collection_incomplete"
            for f in (candidate_root/"failures").rglob("process.json"):
                record["processDiagnostic"]=safe_process(json.loads(f.read_text()))
        if cp.is_file() and record["status"]!="candidate_pending_independent_review":
            try:record["checkpoint"]=export_checkpoint(source,cp,root/"checkpoint",shape)
            except Exception as exc:
                allowed={"archive_shape_mismatch","private_field","private_or_unbounded_value","checkpoint_envelope","waat_envelope","waat_phase","map_unit","negative_group","positive_group","soc_envelope","soc_unit","soc_unit_digest","soc_not_direct","unit_envelope","no_successful_units","checkpoint_file","checkpoint_copy","nonfinite"}
                code=str(exc)
                record["checkpoint"]={"status":"not_exported","rule":code if code in allowed else "integrity_or_safety_rejected"}
        elif record["status"]!="candidate_pending_independent_review":
            record["checkpoint"]={"status":"not_created"}

def public_review(entry,record):
    # Public documentation only, not a probe of a rejected or protected API.
    url=entry["publicEvidenceUrl"]
    record["publicEvidenceUrl"]=url
    try:
        req=Request(url,headers={"User-Agent":"TCC-public-source-documentation/1.0","Accept":"text/html"})
        with urlopen(req,timeout=40) as response:
            status=response.status
            final=urlparse(response.geturl())
            data=response.read(5000001)
        insist(len(data)<=5000000 and final.scheme=="https" and final.hostname==urlparse(url).hostname,"public_page_scope")
        text=normalize_page(data)
        tests={
          "FR:atlante_direct":{"myAtlante":r"myatlante","station_payment":r"credit card|carte bancaire","roaming":r"emsp|mobility service provider"},
          "GB:evyve_pcpr":{"open_data":r"open data","request_process":r"complete the form|review your request"},
          "GB:connected_kerb_app":{"station_public":r"charge point","price_scope":r"tariff|kwh"},
          "CH:avia_guest":{"public_network":r"avia volt","station_finder":r"station"},
          "UK:validated_open_feeds":{"open_data":r"open data","ocpi":r"ocpi|open charge point interface"},
          "GL:suc_tracker":{"format_documented":r"schema.?version|europe\.json","dataset_documented":r"data export|download|api documentation"},
          "FR:shell_recharge_official":{"shell_app":r"application shell","contactless":r"sans contact","transaction_fee":r"0,35"}
        }[entry["source"]]
        record["publicPage"]={"httpStatus":status,"bodySha256":hashlib.sha256(data).hexdigest(),"markers":{k:bool(re.search(v,text,re.I)) for k,v in tests.items()}}
    except HTTPError as exc:
        record["publicPage"]={"httpStatus":exc.code,"status":"public_document_unavailable"}
    except Exception as exc:
        record["publicPage"]={"status":"public_document_unverified","exceptionType":type(exc).__name__}

def shell_channel(record):
    # Review each exact historical station, visible text only. Never assign
    # the first numeric price to an unlabelled payment channel.
    from scripts import shell_recharge_official as legacy
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    options=webdriver.ChromeOptions()
    for arg in ("--headless=new","--no-sandbox","--disable-dev-shm-usage","--disable-gpu","--lang=fr-FR"):options.add_argument(arg)
    rows=[]
    for sample in legacy.REPRESENTATIVE_RENDERED_SAMPLES:
        row={"key":sample["key"],"visiblePrices":[],"channelExplicit":False,"status":"unconfirmed"}
        driver=None
        try:
            driver=webdriver.Chrome(options=options)
            driver.set_page_load_timeout(45)
            url=legacy.SOURCES[sample["key"]]
            driver.get(url)
            WebDriverWait(driver,35).until(lambda d: bool(re.search(r"\d+[.,]\d+\s*€\s*/\s*kwh",d.find_element(By.TAG_NAME,"body").text,re.I)))
            lines=driver.find_element(By.TAG_NAME,"body").text.splitlines()
            for line in lines:
                n=legacy.norm(line)
                nums=re.findall(r"(\d+(?:[.,]\d+)?)\s*€\s*/\s*kwh",n)
                if nums:
                    values=[int(round(float(x.replace(",","."))*1000000)) for x in nums if 0.1<=float(x.replace(",","."))<=2]
                    row["visiblePrices"].extend(values)
                    if len(values)==1 and re.search(r"application shell|shell app",n) and not re.search(r"sans contact|carte bancaire|rfid|carte shell|roaming",n):
                        row["channelExplicit"]=True
                        row["appPriceMicros"]=values[0]
            row["visiblePrices"]=sorted(set(row["visiblePrices"]))
            row["status"]="channel_evidence_only" if row["channelExplicit"] else "no_unambiguous_channel"
        except Exception as exc:
            row["exceptionType"]=type(exc).__name__
        finally:
            if driver:driver.quit()
        rows.append(row)
    record["stationChannelEvidence"]=rows
    record["status"]="channel_review_required"
    record["uniformNationalRateProven"]=False


def review_previous(entry,record):
    aid=entry["priorArtifactId"];expected=entry["priorZipSha256"]
    meta=gh(f"actions/artifacts/{aid}")
    insist(not meta.get("expired") and meta.get("digest")=="sha256:"+expected and (meta.get("workflow_run") or {}).get("id")==46265188052,"previous_result_origin")
    raw=gh(f"actions/artifacts/{aid}/zip",binary=True)
    insist(len(raw)==meta["size_in_bytes"],"previous_result_size")
    with check_zip(raw,expected) as z:
        insist(set(z.namelist())=={"qualification.json","result.json"},"previous_result_entries")
        prior=json.loads(z.read("result.json"))
        qual=json.loads(z.read("qualification.json"))
    insist(prior["sourceId"]==entry["source"] and prior["publication"] is False and qual["status"]=="PASS","previous_result_contract")
    record["previousEvidence"]={"runId":46265188052,"artifactId":aid,"zipSha256":expected,"status":prior["status"]}
    record["status"]="documented_hold_no_new_supplier_requests"
    record["nextAction"]=entry["nextAction"]
    if entry["source"]=="FR:shell_recharge_official":
        rows=prior["stationChannelEvidence"]
        insist(len(rows)==5 and all(x["channelExplicit"] and x["appPriceMicros"]==610000 for x in rows),"shell_channel_evidence")
        record["stationChannelEvidence"]=rows
        record["status"]="exact_app_energy_samples_confirmed_fees_unresolved"
        record["feePolicyEvidence"]={"url":"https://www.shell.fr/recharge-electrique/tarifs-de-shell-recharge.html","cardTransactionFeeEur":0.35,"partnerAppOrCardTransactionFeeEur":0.35,"directAppFeeEur":None,"nationalRateProven":False}

def collect(source,root):
    p,registry=load();entry=next(x for x in p["rows"] if x["source"]==source)
    root.mkdir(parents=True,exist_ok=True)
    proof=json.loads((root/"qualification.json").read_text())
    insist(proof["sourceId"]==source and proof["status"]=="PASS" and proof["networkIsolated"] and proof["supplierCalls"]==0,"offline_gate")
    record={"sourceId":source,"mode":entry["mode"],"priorRunId":p["priorResidualRun"],"priorArtifactId":entry["priorArtifactId"],"priorReason":entry["priorReason"],"status":"unresolved","attempts":0,"lastGoodPreserved":True,"publication":False,"headSha":os.environ["GITHUB_SHA"],"runId":int(os.environ["GITHUB_RUN_ID"])}
    try:
        if entry["mode"]=="bounded_checkpoint_after_archive_gate":
            checkpoint_collect(source,root,registry,record)
        else:
            review_previous(entry,record)
    except Exception as exc:
        record["status"]="qualification_or_collection_blocked"
        record["exceptionType"]=type(exc).__name__
        if str(exc) in {"no_safe_archived_unit","archive_negative_gate","archive_empty","prior_transport_origin","prior_transport_size","prior_fixture_entries","prior_manifest_digest","prior_fixture_file","prior_report_entries","prior_resume_proof"}:record["rule"]=str(exc)
        shutil.rmtree(root/"candidate",ignore_errors=True)
        shutil.rmtree(root/"checkpoint",ignore_errors=True)
    finally:
        write(root/"result.json",record)
        scan(root)
        print(json.dumps(record))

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

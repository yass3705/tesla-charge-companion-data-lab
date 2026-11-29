#!/usr/bin/env python3
"""One-shot Atlante workflow bridge test and AVIA national-scope review."""
import argparse,gzip,json,math,os,re,sys,tempfile,shutil
from collections import Counter,defaultdict
from pathlib import Path
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,check_zip,sha,safe_path,write
from scripts.v9_g2_final_seven_fallback import metadata
from scripts.v9_atlante_parent_projection import project_bundle
from v9_rebuild import swiss_avia_guest as avia
from v9_rebuild.failure_diagnostics import observed_http_statuses
RECEIPT=ROOT/"docs/v9-rebuild/evidence/emsp-restoration-20261105/atlante-handoff.json"
URL="https://data.geo.admin.ch/ch.bfe.ladestellen-elektromobilitaet/data/oicp/ch.bfe.ladestellen-elektromobilitaet.json"
def need(ok,reason):
    if not ok:raise ValueError(reason)
def read(p):return json.loads(p.read_bytes())
def norm(v):return re.sub(r"[^A-Z0-9]","",str(v or "").upper())
def bridge(out):
    r=read(RECEIPT);raw=metadata(r)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);bundle=root/"parent"
        with check_zip(raw,r["artifactZipSha256"]) as z:
            for n in z.namelist():
                f=bundle/safe_path(n);f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(z.read(n))
        result=project_bundle(bundle,out/"projection",r["runId"])
        need(result["counts"]["franceLocationCount"]==177 and result["counts"]["franceConnectorCount"]==1517,"historical_reference_counts")
        manifest=bundle/"manifest.json";old=manifest.read_bytes();m=json.loads(old);m["status"]="partial_failure";manifest.write_text(json.dumps(m))
        try:project_bundle(bundle,root/"bad-parent",r["runId"])
        except ValueError:result["incompleteParentRejected"]=True
        else:raise ValueError("incomplete_parent_accepted")
        manifest.write_bytes(old)
        row=m["sources"][0];primary=bundle/row["artifact"];primary.write_bytes(primary.read_bytes()+b"x")
        try:project_bundle(bundle,root/"bad-hash",r["runId"])
        except ValueError:result["tamperedParentRejected"]=True
        else:raise ValueError("tampered_parent_accepted")
        need(not (root/"bad-parent").exists() and not (root/"bad-hash").exists(),"rejected_output_absent")
    write(out/"result.json",result);print(json.dumps(result))
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**k):raise ValueError("unexpected_public_redirect")
def fetch_national():
    req=Request(URL,headers={"User-Agent":"TCC-V9-AVIA-scope-review/1.0","Accept":"application/json"})
    with build_opener(NoRedirect()).open(req,timeout=120) as r:
        need(r.geturl()==URL and r.status==200,"national_http_contract")
        raw=r.read(35_000_001)
    need(0<len(raw)<=35_000_000,"national_size")
    if raw.startswith(b"\x1f\x8b"):
        import io
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:raw=z.read(35_000_001)
        need(len(raw)<=35_000_000,"national_expanded_size")
    doc=json.loads(raw);need(isinstance(doc,(dict,list)),"national_schema")
    return raw,doc
def national_index(doc):
    rows={};collisions=set()
    def walk(v,owner=None,station=None):
        if isinstance(v,dict):
            owner=v.get("OperatorID",owner);station=v.get("ChargingStationId",station);eid=v.get("EvseID")
            if owner=="CH*AVI" and isinstance(eid,str):
                key=norm(eid);value=(eid,station)
                if key in rows and rows[key]!=value:collisions.add(key)
                rows[key]=value
            for x in v.values():walk(x,owner,station)
        elif isinstance(v,list):
            for x in v:walk(x,owner,station)
    walk(doc);need(rows and not collisions and all(k and v[1] for k,v in rows.items()),"national_avia_identity")
    return rows
def audit_scope(g,n):
    need(g["schemaVersion"]==1 and g["country"]=="CH" and g["operatorId"]=="CH*AVI","guest_scope")
    rows=g["connectors"];keys=[];valid=set();bad=0;locs=defaultdict(set)
    for r in rows:
        k=(r.get("evseId"),r.get("connectorInternalId"));keys.append(k)
        p=r.get("price") or {};price=p.get("pricePerKwhInclVat")
        if type(price) not in (int,float) or not math.isfinite(price) or price<0 or p.get("currency")!="CHF":bad+=1;continue
        eid=norm(k[0]);valid.add(eid);locs[r.get("locationUuid")].add(eid)
    need(len(keys)==len(set(keys)) and all(all(x) for x in keys),"guest_duplicate_or_missing_identity")
    missing=set(n)-valid;extra=valid-set(n)
    failures=[]
    for f in g.get("failures") or []:
        statuses=observed_http_statuses(str(f.get("error") or ""))
        lid=f.get("locationId")
        failures.append({"stage":f.get("stage") if f.get("stage") in ("detail","simulate","price") else "other","httpStatus":statuses[-1] if statuses else None,"hasPricedGuestRows":bool(locs.get(lid)),"exactNationalStationId":norm(lid) in {norm(v[1]) for v in n.values()},"failedEvseInNational":bool(f.get("evseId") and norm(f["evseId"]) in n)})
    only404=bool(failures) and all(f["stage"]=="detail" and f["httpStatus"]==404 and not f["exactNationalStationId"] and not f["failedEvseInNational"] for f in failures)
    complete=not missing and not extra and not bad and bool(rows)
    scope_candidate=complete and not g.get("mapErrors") and only404
    return {"nationalEvse":len(n),"nationalStations":len({v[1] for v in n.values()}),"guestEvse":len(valid),"matched":len(valid&set(n)),"missing":len(missing),"guestOnly":len(extra),"invalidPriceRows":bad,"connectorRows":len(rows),"mapErrors":len(g.get("mapErrors") or []),"failureCount":len(failures),"failureClasses":failures,"exactNationalCoverageComplete":complete,"candidateNationalScopeOnly":scope_candidate,"failureOutsideNationalProven":False}
def avia_review(out):
    result={"sourceId":"CH:avia_guest","status":"unresolved","publication":False,"liveRenewalQualified":False}
    try:
        # Public national request is independent of AVIA credential and never forwards it.
        raw,doc=fetch_national();n=national_index(doc)
        result["national"]={"sha256":sha(raw),"bytes":len(raw),"evse":len(n),"stations":len({v[1] for v in n.values()})}
        old=national_index(json.loads(gzip.decompress((ROOT/avia.NATIONAL).read_bytes())))
        result["nationalChanges"]={"added":len(set(n)-set(old)),"removed":len(set(old)-set(n)),"unchanged":len(set(n)&set(old))}
        result["historicalPricesAgainstCurrentNational"]=audit_scope(read(ROOT/avia.OUTPUT),n)
        if not os.environ.get("AVIA_APIM_SUBSCRIPTION_KEY"):
            result["status"]="authorized_runtime_configuration_unavailable";return
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp);national=work/"national.json.gz";national.write_bytes(gzip.compress(raw,mtime=0));stage=work/"stage";stage.mkdir()
            # One bounded execution of the preserved authorized collector, no automatic recovery passes.
            os.environ.update(AVIA_WORKERS="2",AVIA_REQUEST_ATTEMPTS="1",AVIA_FAILURE_RETRY_PASSES="0",AVIA_TLS_INSECURE="0",AVIA_RESOLVE_IP="")
            strict=False
            try:
                avia.run(stage,national);strict=True
            except Exception as e:
                result["collectorExceptionType"]=type(e).__name__
            if not (stage/avia.OUTPUT).is_file():
                result["status"]="collector_output_missing";return
            g=read(stage/avia.OUTPUT);scope=audit_scope(g,n)
            result["currentCollection"]=scope;result["currentCollectionAt"]=g.get("generatedAt")
            result["strictAdapterPass"]=strict
            if strict:
                result["status"]="strict_collection_candidate"
                dest=out/"strict-candidate";dest.mkdir(parents=True)
                for f in (avia.OUTPUT,avia.REPORT,avia.NATIONAL,avia.INPUT_SHA):
                    target=dest/f;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(stage/f,target)
            elif scope["candidateNationalScopeOnly"]:
                result["status"]="complete_national_scope_with_unresolved_detail_404"
                # Preserve exact priced rows and explicitly separated failure classes only; not a strict source receipt.
                write(out/"scoped-candidate.json",{"scope":"national_exact_only_unpublished","sourceGeneratedAt":g.get("generatedAt"),"nationalSha256":sha(raw),"connectors":g["connectors"],"unresolvedFailureClasses":scope["failureClasses"],"publication":False})
            else:result["status"]="scope_incomplete_or_unproven"
    except Exception as e:
        result.update(status="diagnostic_failed",exceptionType=type(e).__name__)
        if isinstance(e,HTTPError):result["httpStatus"]=e.code
        if isinstance(e,ValueError) and re.fullmatch(r"[a-z_]{3,80}",str(e)):result["rule"]=str(e)
    finally:
        write(out/"result.json",result);print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("mode",choices=["atlante","avia"]);ap.add_argument("--out",type=Path,required=True);a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    if a.mode=="atlante":bridge(a.out)
    else:avia_review(a.out)

#!/usr/bin/env python3
"""Seven remaining G2 sources: reusable Atlante projection and historical fallback audit.
No operator requests, no credential bootstrap, no implicit live renewal or publication.
"""
import argparse,gzip,hashlib,json,os,re,sys,tempfile
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,check_zip,sha,safe_path,pages,REPO_ID,write
from scripts.v9_g2_atlante_offline_projection import projection
from v9_rebuild.orchestrator import artifact_digest,read_sources,validate_isolated_script_output
from v9_rebuild import atlante_fr_it,suc_tracker,uk_connected_kerb_app as ck,uk_connected_kerb_operator as cko,swiss_avia_guest as avia,shell_official as shell,uk_open_feeds as feeds,uk_evyve as evyve

REQUEST=ROOT/"migration/v9/g2-final-seven-fallback-request.json"
def need(ok,reason):
    if not ok:raise ValueError(reason)
def read(p):return json.loads(p.read_bytes())
def metadata(r):
    need(r["sourceId"]=="FR:atlante_fr_it" and r["technicalValidation"]=="PASS" and r["runConclusion"]=="success" and r["jobConclusion"]=="success","dependency_receipt_scope")
    run=gh("actions/runs/"+str(r["runId"]))
    need(run["head_sha"]==r["runHeadSha"] and run["head_branch"]==r["runBranch"] and run["repository"]["id"]==REPO_ID and run["conclusion"]=="success" and run["status"]=="completed","dependency_run_origin")
    jobs=pages("actions/runs/"+str(r["runId"])+"/jobs","jobs")
    need(sum(j["id"]==r["jobId"] and j["conclusion"]=="success" and j["status"]=="completed" for j in jobs)==1,"dependency_job_origin")
    a=gh("actions/artifacts/"+str(r["artifactId"]))
    o=a["workflow_run"]
    need(not a["expired"] and a["digest"]=="sha256:"+r["artifactZipSha256"] and o["id"]==r["runId"] and o["head_sha"]==r["runHeadSha"] and o["repository_id"]==REPO_ID,"dependency_artifact_origin")
    raw=gh("actions/artifacts/"+str(r["artifactId"])+"/zip",binary=True)
    need(len(raw)==a["size_in_bytes"],"dependency_artifact_size")
    return raw

def derive_atlante(r,out):
    raw=metadata(r)
    with check_zip(raw,r["artifactZipSha256"]) as z:
        m=json.loads(z.read("manifest.json"))
        entries=[x for x in m["sources"] if x.get("source")=="FR:atlante_fr_it" and x.get("module")=="atlante_fr_it" and x.get("status")=="ok"]
        need(m["status"]=="complete" and len(entries)==1,"dependency_manifest")
        e=entries[0];need(e["files"]==r["files"] and e["artifact_set_sha256"]==r["artifactSetSha256"],"dependency_file_manifest")
        prefix="objects/FR_atlante_fr_it/"+r["artifactSetSha256"]+"/"
        need(set(z.namelist())=={"manifest.json"}|{prefix+f["path"] for f in r["files"]},"dependency_entries")
        sethash=hashlib.sha256()
        with tempfile.TemporaryDirectory() as tmp:
            stage=Path(tmp)
            for f in sorted(r["files"],key=lambda x:x["path"]):
                path=stage/safe_path(f["path"]);b=z.read(prefix+f["path"])
                need(len(b)==f["bytes"] and sha(b)==f["sha256"],"dependency_file_hash")
                sethash.update(f["path"].encode()+b"\0"+f["sha256"].encode()+b"\n")
                path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b)
            need(sethash.hexdigest()==r["artifactSetSha256"],"dependency_set_hash")
            reports=atlante_fr_it.validate_output(stage)
            base=stage/"results/atlante-live/FR";reference=read(base/"stations.json")
            tiles=sorted((base/"raw").glob("map-[0-9]*.json"))
            need(bool(tiles),"missing_map_tiles")
            details={p.stem:read(p) for p in (base/"raw/details").glob("*.json")}
            tariffs={p.stem:read(p) for p in (base/"raw/tariffs").glob("*.json")}
            data=projection(read(base/"raw/map-national.json"),[read(p) for p in tiles],details,tariffs,reference,reports["FR"])
    data["provenance"]={"acquisitionKind":"derived_from_verified_snapshot","sourceId":"FR:atlante_fr_it","runId":r["runId"],"artifactId":r["artifactId"],"zipSha256":r["artifactZipSha256"],"artifactSetSha256":r["artifactSetSha256"],"snapshotCompletedAt":reports["FR"]["completedAt"],"supplierCalls":0,"freshAcquisition":False}
    dest=out/"data/national/atlante_direct_stations_france.json.gz"
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(gzip.compress((json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode(),compresslevel=9,mtime=0))
    spec=next(x for x in read_sources() if x["id"]=="FR:atlante_direct")
    need(validate_isolated_script_output(spec,dest),"projection_contract")
    digest,files=artifact_digest(out)
    return data,{"sourceId":"FR:atlante_direct","status":"dependency_projection_validated","freshAcquisition":False,"liveRenewalQualified":False,"sourceDependency":"FR:atlante_fr_it","originalCollectionAt":reports["FR"]["completedAt"],"sourceRun":r["runId"],"sourceArtifact":r["artifactId"],"artifactSetSha256":digest,"files":files,"counts":data["counts"],"publication":False}

def compare_prior(data,r):
    a=gh("actions/artifacts/"+str(r["artifactId"]))
    need(not a["expired"] and a["digest"]=="sha256:"+r["artifactZipSha256"] and a["workflow_run"]["id"]==r["runId"] and a["workflow_run"]["head_sha"]==r["runHeadSha"],"prior_projection_origin")
    raw=gh("actions/artifacts/"+str(r["artifactId"])+"/zip",binary=True)
    need(len(raw)==r["artifactZipBytes"],"prior_projection_size")
    with check_zip(raw,r["artifactZipSha256"]) as z:
        m=z.read("manifest.json");need(sha(m)==r["manifestSha256"],"prior_projection_manifest")
        row=json.loads(m)["sources"][0];b=z.read(row["artifact"])
        need(sha(b)==r["files"][0]["sha256"],"prior_projection_file")
        prev=json.loads(gzip.decompress(b))
    need(data==prev,"prior_projection_semantic_mismatch")
    return {"priorArtifact":r["artifactId"],"semanticEquality":True,"stations":len(data["locations"]),"connectors":sum(len(s["connectors"]) for s in data["locations"])}

def file_refs(paths):
    return [{"path":str(p),"present":(ROOT/p).is_file(),**({"sha256":sha((ROOT/p).read_bytes()),"bytes":(ROOT/p).stat().st_size} if (ROOT/p).is_file() else {})} for p in paths]

def avia_audit():
    # Independently recompute exact national scope against the immutable checkout.
    # A failed map/detail is retained as a failure, even if known national scope is covered.
    n=json.loads(gzip.decompress((ROOT/avia.NATIONAL).read_bytes()));g=read(ROOT/avia.OUTPUT);r=read(ROOT/avia.REPORT)
    national={};collisions=set()
    def norm(x):return re.sub(r"[^A-Z0-9]","",str(x or "").upper())
    def walk(v,owner=None,station=None):
        if isinstance(v,dict):
            owner=v.get("OperatorID",owner);station=v.get("ChargingStationId",station)
            eid=v.get("EvseID")
            if owner=="CH*AVI" and isinstance(eid,str):
                key=norm(eid)
                if key in national and national[key]!=(eid,station):collisions.add(key)
                national[key]=(eid,station)
            for x in v.values():walk(x,owner,station)
        elif isinstance(v,list):
            for x in v:walk(x,owner,station)
    walk(n)
    rows=g["connectors"];keys=[(x.get("evseId"),x.get("connectorInternalId")) for x in rows]
    valid=[x for x in rows if isinstance(x.get("price"),dict) and type(x["price"].get("pricePerKwhInclVat")) in (int,float) and x["price"]["pricePerKwhInclVat"]>=0 and x["price"].get("currency")=="CHF"]
    gs={norm(x["evseId"]) for x in valid};ns=set(national)
    need(bool(ns) and not collisions and len(keys)==len(set(keys)) and all(a and b for a,b in keys),"avia_identity_scope")
    return {"nationalEvse":len(ns),"pricedGuestEvse":len(gs),"exactMatched":len(ns&gs),"missingNational":len(ns-gs),"guestOnly":len(gs-ns),"validPriceRows":len(valid),"connectorRows":len(rows),"collectorFailures":len(g.get("failures") or []),"mapErrors":len(g.get("mapErrors") or []),"archivedReportedComplete":r.get("complete"),"archivedReportGeneratedAt":r.get("generatedAt"),"archivedReportCounts":r.get("counts"),"nationalScopeComplete":not(ns-gs),"strictLiveContract":False}

def history(source,paths,validator,reason):
    row={"sourceId":source,"status":"historical_fallback_unqualified","liveRenewalQualified":False,"publication":False,"reason":reason,"files":file_refs(paths)}
    if not all(x["present"] for x in row["files"]):
        row["status"]="historical_files_missing";return row
    try:
        extra=validator()
        row.update(status="historical_contract_pass",historicalEvidence=extra)
    except Exception as e:
        row.update(status="historical_contract_failed",exceptionType=type(e).__name__)
        # No raw errors or private fields in aggregate output.
    return row

def main(out):
    p=read(REQUEST);out.mkdir(parents=True,exist_ok=True);rows=[]
    r=read(ROOT/p["atlanteReceipt"]);prior=read(ROOT/p["priorProjectionReceipt"])
    try:
        data,summary=derive_atlante(r,out/"atlante-candidate")
        summary["reproducibility"]=compare_prior(data,prior)
        rows.append(summary)
    except Exception as e:
        import shutil
        shutil.rmtree(out/"atlante-candidate",ignore_errors=True)
        rows.append({"sourceId":"FR:atlante_direct","status":"dependency_projection_failed","exceptionType":type(e).__name__,"rule":str(e) if re.fullmatch(r"[a-z_]{3,80}",str(e)) else "unclassified","liveRenewalQualified":False,"publication":False})
    # Historical outputs are inspected read-only; no fixture is represented as new data.
    def suc():
        m=suc_tracker.validate_output(ROOT)
        return {k:m.get(k) for k in ("sourceGeneratedAt","sourceStationCount","exportStationCount","withoutComparableTariff")}
    def kerb():
        r=ck.validate_app_output(ROOT)
        return {k:r.get(k) for k in ("operatorBaselineCollectedAt","requestedLocations","detailedLocationMatches","resolvedConnectors","unresolvedConnectors")}
    def shell_check():
        d=shell.validate_output(ROOT)
        return {"historicalAppEnergy":d["operatorDirect"]["fastShellRechargeWithShellApp"]["representativeCurrentEurPerKwh"],"historicalAppFee":d["fees"]["representativeShellAppSessionFeeEur"],"historicalSamples":len(d["representativeStationChecks"]),"currentAppEnergyObserved":0.61,"currentDirectAppFee":None}
    def open_feeds():
        d=feeds.validate_output(ROOT)
        return {"historicalSummary":d["summary"],"historicalSourceCount":len(d["sources"])}
    def evyve_check():
        d=evyve.validate_output(ROOT)
        return {"historicalCollectionAt":d.get("collectedAt"),"locations":len(d["sources"][0]["locations"])}
    rows.append(history("GL:suc_tracker",[suc_tracker.DATA/x for x in suc_tracker.OUTPUTS],suc,"published_source_format_unresolved"))
    rows.append(history("GB:connected_kerb_app",list(cko.OUTPUTS)+[ck.DETAILS,ck.OFFERS,ck.REPORT,ck.V9,ck.CANDIDATE,ck.DOC],kerb,"live_exact_guest_404"))
    av=history("CH:avia_guest",[avia.NATIONAL,avia.OUTPUT,avia.REPORT],avia_audit,"live_exact_detail_404")
    if av["status"]=="historical_contract_pass":av["status"]="historical_national_scope_audited_not_strict_contract"
    rows.append(av)
    rows.append(history("FR:shell_recharge_official",[shell.OUTPUT,shell.REPORT],shell_check,"direct_app_fee_and_current_full_cost_unproved"))
    rows.append(history("UK:validated_open_feeds",[feeds.OUTPUT,feeds.REPORT],open_feeds,"one_feed_access_403"))
    rows.append(history("GB:evyve_pcpr",[evyve.RAW,evyve.STAGED,evyve.REPORT],evyve_check,"provider_scope_blocked"))
    need(len(rows)==7 and len({x["sourceId"] for x in rows})==7,"source_accounting")
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"status":"seven_source_review_complete","supplierCalls":0,"publication":False,"registryIncrement":0,"rows":rows}
    write(out/"result.json",result)
    print(json.dumps({**result,"rows":[{k:v for k,v in x.items() if k!="files"} for x in rows]},ensure_ascii=False))
def project_only(receipt_path,out):
    out=out.resolve()
    need(out!=ROOT and ROOT not in out.parents and not out.exists(),"projection_output_must_be_new_off_checkout")
    r=read(receipt_path)
    try:
        data,summary=derive_atlante(r,out/"candidate")
        need(summary["sourceDependency"]=="FR:atlante_fr_it" and not summary["freshAcquisition"],"projection_provenance")
        write(out/"result.json",summary)
        print(json.dumps(summary,ensure_ascii=False))
    except Exception:
        import shutil
        shutil.rmtree(out,ignore_errors=True)
        raise

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--atlante-receipt",type=Path,help="Project a reviewed FR/IT source-job receipt only; no supplier calls")
    a=ap.parse_args()
    if a.atlante_receipt:project_only(a.atlante_receipt,a.out)
    else:main(a.out)


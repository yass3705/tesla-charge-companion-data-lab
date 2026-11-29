#!/usr/bin/env python3
"""Offline closeout evidence; no supplier requests, no registry promotion."""
import argparse, gzip, json, shutil, subprocess, sys, tempfile, os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_g2_final_six_batch import archive, need, read, write, sha
from scripts.atlante.extract_atlante import validate_unified
from v9_rebuild import uk_connected_kerb_app as ck, uk_connected_kerb_operator as cko, suc_tracker as suc
RECEIPT=ROOT/"docs/v9-rebuild/evidence/renewal-20261128/g2-final-four-46305082477.json"

def doc(path):
    if str(path).endswith(".gz"):
        with gzip.open(path,"rt",encoding="utf-8") as f:return json.load(f)
    return read(path)

def historic_ck(out):
    base=doc(ROOT/cko.LOCATIONS); details=doc(ROOT/ck.DETAILS); app=doc(ROOT/ck.OFFERS); report=doc(ROOT/ck.REPORT)
    stamp=base["collectedAt"]
    need(stamp==details["operatorBaselineCollectedAt"]==app["operatorBaselineCollectedAt"]==report["operatorBaselineCollectedAt"],"baseline")
    need(app["pricingScope"]=="cpo_direct_standard_guest" and report["searchPricesUsed"] is False and report["credentialsPersisted"] is False,"scope")
    records=details["records"]; by_id={x["operatorLocationId"]:x for x in records}
    unique={}
    for l in base["locations"]:
        if l["id"] not in unique or l.get("last_updated","")>unique[l["id"]].get("last_updated",""):unique[l["id"]]=l
    public={k:v for k,v in unique.items() if v.get("publish") is True}
    need(len(by_id)==len(records)==len(public)==report["requestedLocations"] and set(by_id)==set(public),"location_coverage")
    offers=app["offers"]; key=lambda o:(o["locationId"],o["evseUid"],o["connectorId"])
    exact={key(x) for x in offers}; unresolved={key(x) for x in report["unresolved"]}
    all_keys={(l["id"],e["uid"],c["id"]) for l in public.values() for e in l["evses"] for c in e["connectors"]}
    need(len(exact)==len(offers)==report["resolvedConnectors"] and len(unresolved)==len(report["unresolved"])==report["unresolvedConnectors"] and not exact&unresolved and exact|unresolved==all_keys,"exact_partition")
    need(all(isinstance(by_id[x["locationId"]].get("location"),dict) and not by_id[x["locationId"]].get("error") and x["operatorBaselineCollectedAt"]==stamp and x["pricingScope"]=="cpo_direct_standard_guest" and x["pricing"]["currency"]=="GBP" and x["pricing"]["timeBasis"]=="UTC" and x["pricing"]["energySlices"] for x in offers),"guest_offer_scope")
    # Replay only the deterministic reconciliation; never run the guest collector.
    inputs=[cko.LOCATIONS,ck.OFFERS,ck.REPORT,ck.DOC]
    outputs=[cko.EXCLUSIONS,cko.ELIGIBLE,ck.V9,ck.CANDIDATE]
    with tempfile.TemporaryDirectory() as t:
        stage=Path(t)
        for f in inputs:
            (stage/f).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/f,stage/f)
        script=stage/"scripts/uk_connected_kerb_reconcile.py";script.parent.mkdir();shutil.copy2(ROOT/"scripts/uk_connected_kerb_reconcile.py",script)
        result=subprocess.run([sys.executable,str(script)],cwd=stage,capture_output=True,timeout=120)
        need(result.returncode==0,"historical_reconcile")
        for f in outputs:need(doc(stage/f)==doc(ROOT/f),"historical_output_parity")
    files=[]
    for f in [ck.V9,ck.CANDIDATE,cko.EXCLUSIONS]:
        target=out/"ck-last-good"/f;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/f,target);files.append({"path":str(target.relative_to(out)),"sha256":sha(target.read_bytes()),"bytes":target.stat().st_size})
    return {"status":"historical_scoped_candidate_verified_pending_acceptance","baseline":stamp,"appCollectedAt":app["collectedAt"],"resolvedConnectors":len(exact),"unresolvedConnectors":len(unresolved),"freshAcquisition":False,"strictRenewalQualified":False,"files":files}

def historic_suc(out):
    meta=suc.validate_output(ROOT)
    files=[]
    for name in suc.OUTPUTS:
        f=ROOT/suc.DATA/name;target=out/"suc-last-good"/suc.DATA/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,target);files.append({"path":str(target.relative_to(out)),"sha256":sha(target.read_bytes()),"bytes":target.stat().st_size})
    suc.validate_output(out/"suc-last-good")
    return {"status":"historical_comparison_catalogue_verified_no_renewal","sourceGeneratedAt":meta["sourceGeneratedAt"],"exportStationCount":meta["exportStationCount"],"freshAcquisition":False,"runtimeTeslaMacChanged":False,"files":files}

def main(out):
    out.mkdir(parents=True,exist_ok=True);p=read(RECEIPT); rows=[]
    for a in p["artifacts"]:
        r={"sourceId":a["source"],"priorArtifact":a["id"],"supplierCalls":0,"registryIncrement":0,"publication":False,"strictRenewalQualified":False}
        try:
            with archive(p["runId"],p["headSha"],a["id"],a["sha"],a["bytes"]) as z:
                old=json.loads(z.read("result.json"));need(old["sourceId"]==a["source"] and old["runId"]==p["runId"],"origin");r.update(priorArchiveVerified=True,priorStatus=old["status"])
                if a["source"]=="FR:atlante_direct":
                    names=[n for n in z.namelist() if n!="result.json"];need(len(names)==1,"entry")
                    b=z.read(names[0]);need(sha(b)==p["atlante"]["fileSha256"],"file_hash");validate_unified(json.loads(gzip.decompress(b)));r.update(status="verified_cli_handoff_pending_runtime",fileSha256=sha(b),artifactFile=names[0])
                elif a["source"]=="GB:connected_kerb_app":
                    ledger=json.loads(z.read("station-incident-ledger.json"));need(len(ledger["rows"])==old["failedStations"] and all(x["httpStatus"]==404 for x in ledger["rows"]),"ledger");r.update(historic_ck(out))
                elif a["source"]=="GL:suc_tracker":r.update(historic_suc(out))
                else:
                    need(old["secretPresent"] is True and old["providerScopeVerified"] is False,"scope");r.update(status="provider_authorization_required",secretPresentAtPriorRun=True,providerScopeVerified=False)
        except Exception as e:
            r.update(status="diagnostic_failed",exceptionType=type(e).__name__)
            if isinstance(e,ValueError) and str(e) in ("baseline","scope","location_coverage","exact_partition","guest_offer_scope","historical_reconcile","historical_output_parity","origin","entry","file_hash","ledger"):r["rule"]=str(e)
        rows.append(r);print(json.dumps(r))
    write(out/"result.json",{"runId":int(os.environ["GITHUB_RUN_ID"]),"sourceRun":p["runId"],"supplierCalls":0,"results":rows,"publication":False,"registryIncrement":0})
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)

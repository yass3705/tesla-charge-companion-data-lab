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
    need(stamp==details["operatorBaselineCollectedAt"]==report["operatorBaselineCollectedAt"] and app.get("operatorBaselineCollectedAt",stamp)==stamp and app["collectedAt"]==details["collectedAt"]==report["collectedAt"],"baseline")
    need(app["pricingScope"]=="cpo_direct_standard_guest" and report["searchPricesUsed"] is False and report["credentialsPersisted"] is False,"scope")
    records=details["records"]; by_id={x["operatorLocationId"]:x for x in records}
    unique={}
    for l in base["locations"]:
        if l["id"] not in unique or l.get("last_updated","")>unique[l["id"]].get("last_updated",""):unique[l["id"]]=l
    public={k:v for k,v in unique.items() if v.get("publish") is True}
    need(len(by_id)==len(records)==len(public)==report["requestedLocations"] and set(by_id)==set(public),"location_coverage")
    offers=app["offers"]; key=lambda o:(o["locationId"],o["evseUid"],o["connectorId"])
    exact={key(x) for x in offers}; unresolved={key(x) for x in report["unresolved"]}
    all_keys={(l["id"],e["uid"],c["id"]) for l in public.values() for e in (l.get("evses") or []) for c in (e.get("connectors") or [])}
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
        for f in outputs:
            need(doc(stage/f)==doc(ROOT/f),"historical_output_parity_"+f.name)
    files=[]
    for f in [ck.V9,ck.CANDIDATE,cko.EXCLUSIONS]:
        target=out/"ck-last-good"/f;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/f,target);files.append({"path":str(target.relative_to(out)),"sha256":sha(target.read_bytes()),"bytes":target.stat().st_size})
    return {"status":"historical_scoped_candidate_verified_pending_acceptance","baseline":stamp,"appCollectedAt":app["collectedAt"],"resolvedConnectors":len(exact),"unresolvedConnectors":len(unresolved),"freshAcquisition":False,"strictRenewalQualified":False,"files":files}

def main(out):
    import traceback
    out.mkdir(parents=True,exist_ok=True)
    r={"sourceId":"GB:connected_kerb_app","sourceRun":46305902579,"supplierCalls":0,"publication":False,"registryIncrement":0,"strictRenewalQualified":False}
    try:
        r.update(historic_ck(out))
    except Exception as e:
        r.update(status="diagnostic_failed",exceptionType=type(e).__name__)
        r["frames"]=[{"file":Path(f.filename).name,"line":f.lineno,"function":f.name} for f in traceback.extract_tb(e.__traceback__)]
        if isinstance(e,KeyError) and len(e.args)==1 and e.args[0] in ("operatorBaselineCollectedAt","collectedAt","locationId","evseUid","connectorId","pricing","currency","timeBasis","energySlices","evses","connectors","records","offers","locations","uid","id","pricingScope"):r["missingSchemaField"]=e.args[0]
        if isinstance(e,ValueError) and len(e.args)==1 and isinstance(e.args[0],str) and (e.args[0] in ("baseline","scope","location_coverage","exact_partition","guest_offer_scope","historical_reconcile") or e.args[0].startswith("historical_output_parity_")):r["rule"]=e.args[0]
    write(out/"result.json",r);print(json.dumps(r))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)

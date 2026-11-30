#!/usr/bin/env python3
"""Build EBS input from the same national pin and eCarUp raw inventory, without provider calls."""
import json,math,os,subprocess,sys
from pathlib import Path
from scripts.swiss_national_input import validate,operator_records
from scripts.v9_global_closure import sha,write
from scripts.v9_verified_renewal_inputs import require
from v9_rebuild.cwd_script import validate_output
ROOT=Path(__file__).resolve().parents[1]
ARCHIVE=Path("docs/switzerland-ecarup-targeted-national-queries-2026-09-28.json")
OP="CH*EBS"
def xy(row):
    try:
        a,b=row["GeoCoordinates"]["Google"].replace(","," ").split()[:2]
        return float(a),float(b)
    except (KeyError,ValueError,TypeError,AttributeError):return None
def distance(p,q):
    a,b,c,d=map(math.radians,(*p,*q))
    x=math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 6371000*2*math.asin(math.sqrt(max(0,min(1,x))))
def derive(out,pin,d,raw):
    require(not out.exists() and sha(pin.read_bytes())==d,"ebs_national_pin")
    validate(pin.read_bytes());records,ambiguous=operator_records(json.loads(pin.read_bytes())["EVSEData"],OP)
    data=json.loads(raw.read_bytes());require(data["errorCount"]==0 and data["stationCount"]==len(data["stations"]),"ebs_raw_scope")
    require(bool(records) and bool(data["stations"]),"ebs_empty_input")
    stations=[s for s in data["stations"] if (s.get("ContactDetails") or {}).get("OperatorName","").strip()=="ebs Energie AG"]
    rows=[]
    for eid,r in sorted(records.items()):
        p=xy(r);candidates=[]
        if p and eid not in ambiguous:
            for s in stations:
                try:m=distance(p,(float(s["Latitude"]),float(s["Longitude"])))
                except (KeyError,TypeError,ValueError):continue
                if m>50:continue
                connectors=[{"id":c.get("Id"),"name":c.get("Name"),"accessType":c.get("AccessType"),"state":c.get("State"),"maxPowerW":c.get("MaxPower"),"hubjectId":(c.get("Hubject") or {}).get("ID"),"price":c.get("Price")} for c in s.get("Connectors") or []]
                candidates.append({"distanceMeters":round(m,1),"stationId":s.get("ID"),"name":s.get("Name"),"operatorName":"ebs Energie AG","address":s.get("Address"),"connectors":connectors})
        # The existing finalizer tests energy, currency and parking. Prevent a
        # shared price with different penalty terms from being called unique.
        terms={json.dumps(c["price"],sort_keys=True) for s in candidates for c in s["connectors"] if c.get("accessType")==0 and isinstance(c.get("price"),dict) and c["price"].get("EnergyPrice") is not None}
        if len(terms)>1:candidates=[]
        rows.append({"evseId":eid,"chargingStationId":r.get("ChargingStationId"),"address":r.get("Address"),"geo":r.get("GeoCoordinates"),"facilities":r.get("ChargingFacilities"),"plugs":r.get("Plugs"),"candidates":sorted(candidates,key=lambda x:x["distanceMeters"])})
    out.mkdir(parents=True)
    write(out/ARCHIVE,{"requestCount":0,"errorCount":0,"errors":[],"operators":{OP:rows},"nationalSha256":d,"ecarupRawSha256":sha(raw.read_bytes()),"source":"same_generation_ecarup_grid"})
    rr=subprocess.run([sys.executable,str(ROOT/"scripts/finalize_swiss_ebs_ecarup.py")],cwd=out,capture_output=True,timeout=120)
    require(rr.returncode==0,"ebs_finalizer")
    p=validate_output(out,"swiss_ebs")
    require({x["evseId"] for x in p["evses"]+p["unresolved"]}==set(records) and not ({x["evseId"] for x in p["evses"]}&ambiguous),"ebs_national_scope")
    require(sha(pin.read_bytes())==d,"ebs_pin_mutated")
    return {"status":"shared_input_candidate_pass","nationalSha256":d,"rawSha256":sha(raw.read_bytes()),"counts":p["counts"],"additionalSupplierCalls":0,"freshAcquisition":False,"exactLocationCloseoutPending":True}

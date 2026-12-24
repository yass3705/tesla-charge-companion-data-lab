#!/usr/bin/env python3
"""BUMP checkpoint transport: exact immutable file manifest, never a tariff candidate."""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from bump_graphql_national_tariffs import DATASET_API, BumpCheckpoint, canonical_sha, valid_map_unit

ROOT = Path(__file__).resolve().parents[1]
HEX = re.compile(r"[0-9a-f]{64}")
ID = re.compile(r"[A-Za-z0-9*_.:-]{1,160}")
TILE = re.compile(r"-?\d{1,3}:-?\d{1,3}")
TARIFF_KEYS = {"tariffId","name","currency","type","energyEurPerKwh","timeEurPerHour",
               "flatFeeEur","minPriceEur","quickPriceType","quickPriceEur",
               "isTariffChangingInTime","parkingText","quick","short","long"}
NUMBERS = {"energyEurPerKwh","timeEurPerHour","flatFeeEur","minPriceEur","quickPriceEur"}
MAX_BYTES = 100_000_000

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

class TransportRejected(ValueError):
    def __init__(self, rule):
        self.rule = rule
        super().__init__("Bump checkpoint transport contract invalid: " + rule)

def require(condition, rule="envelope"):
    if not condition:
        raise TransportRejected(rule)

def ident(v, optional=False):
    return (v is None and optional) or (isinstance(v,str) and ID.fullmatch(v) is not None)

def text_value(v):
    # Only normalised public display strings, not arbitrary objects, URLs or header lines.
    return v is None or (isinstance(v,str) and len(v)<=12000
          and not any(ord(c)<32 and c not in "\n\r\t" for c in v)
          and not re.search(r"https?://|authorization\s*:|cookie\s*:|(?:access|refresh)[_-]?token\s*[:=]",v,re.I))

def finite(v, low, high):
    return type(v) in (int,float) and math.isfinite(v) and low<=v<=high

def validate_inputs(inputs):
    # Public official IRVE identities only; no free-form field.
    require(isinstance(inputs,dict) and set(inputs)=={"stations","source"}
            and isinstance(inputs["stations"],list) and inputs["stations"],"inputs_schema")
    s=inputs["source"]
    require(isinstance(s,dict) and set(s)=={"datasetApi","datasetId","resourceId","resourceModified","headers"}
            and s["datasetApi"]==DATASET_API and all(text_value(s[k]) for k in ("datasetId","resourceId","resourceModified"))
            and isinstance(s["headers"],list) and all(isinstance(h,str) and text_value(h) for h in s["headers"]),"inputs_source")
    for row in inputs["stations"]:
        require(isinstance(row,dict) and set(row)=={"stationKey","idStationItinerance","name","address","latitude","longitude","points"}
                and all(text_value(row[k]) for k in ("stationKey","idStationItinerance","name","address"))
                and finite(row["latitude"],-90,90) and finite(row["longitude"],-180,180)
                and isinstance(row["points"],list),"inputs_station")
        for p in row["points"]:
            require(isinstance(p,dict) and set(p)=={"idPdcItinerance","suffix","powerKw"}
                    and all(text_value(v) for v in p.values()),"inputs_point")

def validate_state(path):
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=MAX_BYTES,"file_envelope")
    state=json.loads(path.read_bytes())
    require(isinstance(state,dict) and set(state)-{"inputs"}=={"schemaVersion","binding","notBefore","phases"}
            and state["schemaVersion"]==1 and isinstance(state["binding"],str) and HEX.fullmatch(state["binding"])
            and finite(state["notBefore"],0,10**13) and isinstance(state["phases"],dict)
            and not set(state["phases"])-{"map","tariff"},"state_schema")
    if "inputs" in state:
        validate_inputs(state["inputs"])
    counts={}
    for phase, block in state["phases"].items():
        require(isinstance(block,dict) and set(block)=={"plan","successes"}
                and isinstance(block["plan"],str) and HEX.fullmatch(block["plan"])
                and isinstance(block["successes"],dict),"phase_schema")
        counts[phase]=len(block["successes"])
        for key,row in block["successes"].items():
            require(isinstance(row,dict) and set(row)=={"sha256","value"}
                    and row["sha256"]==canonical_sha(row["value"]),"unit_digest")
            v=row["value"]
            require(isinstance(v,dict) and v.get("status")==200 and v.get("errors")==[],"unit_status")
            if phase=="map":
                require(TILE.fullmatch(key) and set(v)=={"key","status","errors","locations"} and v["key"]==key
                        and isinstance(v["locations"],list),"map_unit_schema")
                for loc in v["locations"]:
                    require(isinstance(loc,dict) and set(loc)=={"locationId","name","latitude","longitude","evses"},"map_location_schema")
                    require(ident(loc["locationId"]) or (type(loc["locationId"]) is int and 0<loc["locationId"]<2**63),"map_location_id")
                    require(text_value(loc["name"]),"map_location_name")
                    require(finite(loc["latitude"],-90,90) and finite(loc["longitude"],-180,180),"map_coordinates")
                    require(isinstance(loc["evses"],list),"map_evse_list")
                    for evse in loc["evses"]:
                        require(isinstance(evse,dict) and set(evse)=={"evseId","identifier","suffix","tariffGroupId"},"map_evse_schema")
                        require(ident(evse["evseId"]),"map_evse_id")
                        require(text_value(evse["identifier"]),"map_evse_identifier")
                        require(text_value(evse["suffix"]),"map_evse_suffix")
                        require(ident(evse["tariffGroupId"],True),"map_group_id")
            else:
                require(ident(key),"tariff_group_id")
                require(set(v)=={"status","errors","tariff"},"tariff_unit_schema")
                t=v["tariff"]
                if t is not None:
                    require(isinstance(t,dict) and set(t)==TARIFF_KEYS,"tariff_schema")
                    require(ident(t["tariffId"]),"tariff_id")
                    require(ident(t["currency"]),"tariff_currency")
                    for k in sorted(NUMBERS):
                        require(t[k] is None or finite(t[k],0,10**9),"tariff_number_"+k)
                    require(t["isTariffChangingInTime"] is None or type(t["isTariffChangingInTime"]) is bool,"tariff_time_variable")
                    for k in sorted(TARIFF_KEYS-NUMBERS-{"isTariffChangingInTime","tariffId","currency"}):
                        require(text_value(t[k]),"tariff_text_"+k)
    return state,counts

def check_identity(run_id, attempt, head):
    require(type(run_id) is int and run_id>0 and type(attempt) is int and attempt>0
            and isinstance(head,str) and re.fullmatch(r"[0-9a-f]{40}",head))

def scan(root):
    # Only approved, normalised checkpoint fields reach this stage; never publish raw logs.
    result=subprocess.run([sys.executable,str(ROOT/"scripts/public_safety_check.py"),str(root)],
                          capture_output=True,timeout=60)
    if result.returncode:
        raise TransportRejected("public_safety")

def export_bundle(checkpoint,bundle,run_id,attempt,head,mode):
    check_identity(run_id,attempt,head)
    require(mode in {"fixture","live"} and not bundle.exists())
    state,counts=validate_state(checkpoint)
    bundle.mkdir(parents=True)
    target=bundle/"checkpoint.json"
    try:
        shutil.copyfile(checkpoint,target)
        require(sha(checkpoint)==sha(target))
        manifest={"schemaVersion":1,"source":"FR:bump_tariffs","status":"checkpoint_only","mode":mode,
                  "producer":{"runId":run_id,"attempt":attempt,"headSha":head},
                  "binding":state["binding"],"notBefore":state["notBefore"],"successfulUnits":counts,
                  "file":{"path":"checkpoint.json","bytes":target.stat().st_size,"sha256":sha(target)},
                  "promotionAllowed":False}
        (bundle/"manifest.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
        scan(bundle)
        return sha(bundle/"manifest.json")
    except Exception:
        shutil.rmtree(bundle)
        raise

def restore_bundle(bundle,destination,expected_manifest,run_id,attempt,head,mode):
    check_identity(run_id,attempt,head)
    require(mode in {"fixture","live"} and HEX.fullmatch(expected_manifest)
            and not destination.exists() and bundle.is_dir() and not bundle.is_symlink()
            and set(p.name for p in bundle.iterdir())=={"checkpoint.json","manifest.json"}
            and all(p.is_file() and not p.is_symlink() for p in bundle.iterdir()))
    mp=bundle/"manifest.json"
    require(mp.stat().st_size<=20000 and sha(mp)==expected_manifest)
    m=json.loads(mp.read_bytes())
    cp=bundle/"checkpoint.json"
    state,counts=validate_state(cp)
    expected={"schemaVersion":1,"source":"FR:bump_tariffs","status":"checkpoint_only","mode":mode,
              "producer":{"runId":run_id,"attempt":attempt,"headSha":head},
              "binding":state["binding"],"notBefore":state["notBefore"],"successfulUnits":counts,
              "file":{"path":"checkpoint.json","bytes":cp.stat().st_size,"sha256":sha(cp)},
              "promotionAllowed":False}
    require(m==expected)
    scan(bundle)
    destination.parent.mkdir(parents=True,exist_ok=True)
    with destination.open("xb") as f:
        f.write(cp.read_bytes())
    require(sha(destination)==expected["file"]["sha256"])
    return expected["file"]["sha256"]

def offline_guard(host):
    require(os.readlink("/proc/self/ns/net")!=host)
    require(all(row.split()[0]=="lo" for row in Path("/proc/net/route").read_text().splitlines()[1:] if row.strip()))

UNITS=[{"key":"1:2"},{"key":"1:3"},{"key":"1:4"}]
BINDING=canonical_sha({"synthetic":True,"units":UNITS})

def ok(unit):
    return {"key":unit["key"],"status":200,"errors":[],"locations":[]}

def produce(args):
    offline_guard(args.host_netns)
    checkpoint=args.bundle.parent/"fixture-checkpoint.json"
    seen=[]
    def first(unit):
        seen.append(unit["key"])
        return {"status":429,"retryAfterSeconds":720} if unit["key"]=="1:3" else ok(unit)
    try:
        BumpCheckpoint(checkpoint,BINDING,clock=lambda:1000).phase("map",UNITS,lambda u:u["key"],first,valid_map_unit)
    except RuntimeError as exc:
        require("HTTP 429" in str(exc))
    require(seen==["1:2","1:3"])
    digest=export_bundle(checkpoint,args.bundle,args.run_id,args.attempt,args.head,"fixture")
    print(digest)

def consume(args):
    offline_guard(args.host_netns)
    checkpoint=args.bundle.parent/"restored-checkpoint.json"
    digest=restore_bundle(args.bundle,checkpoint,args.manifest_sha,args.run_id,args.attempt,args.head,"fixture")
    try:
        BumpCheckpoint(checkpoint,BINDING,digest,clock=lambda:1719)
    except ValueError as exc:
        require("cooldown" in str(exc))
    else:
        raise AssertionError("cooldown gate not enforced")
    seen=[]
    def fetch(unit):
        seen.append(unit["key"])
        return ok(unit)
    rows=BumpCheckpoint(checkpoint,BINDING,digest,clock=lambda:1720).phase("map",UNITS,lambda u:u["key"],fetch,valid_map_unit)
    require(len(rows)==3 and seen==["1:3","1:4"])
    report={"schemaVersion":1,"status":"PASS","source":"FR:bump_tariffs","mode":"fixture",
            "runId":args.run_id,"headSha":args.head,"manifestSha256":args.manifest_sha,
            "restoredCheckpointSha256":digest,"previousSuccesses":1,"retriedUnits":2,
            "replayedSuccesses":0,"cooldownEnforced":True,"networkIsolated":True,
            "supplierCalls":0,"publication":False,"promotionAllowed":False}
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(json.dumps(report))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["produce","consume"])
    p.add_argument("--bundle",type=Path,required=True)
    p.add_argument("--run-id",type=int,required=True)
    p.add_argument("--attempt",type=int,required=True)
    p.add_argument("--head",required=True)
    p.add_argument("--host-netns",required=True)
    p.add_argument("--manifest-sha")
    p.add_argument("--report",type=Path)
    args=p.parse_args()
    if args.action=="produce":
        produce(args)
    else:
        require(args.manifest_sha and args.report)
        consume(args)

if __name__=="__main__":
    main()

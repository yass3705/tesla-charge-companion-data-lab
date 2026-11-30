#!/usr/bin/env python3
"""Candidate shared map chain, separate from the installed narrow-map route."""
import json,re,subprocess
from pathlib import Path
from v9_rebuild import waat_monta_sharded as ws,waat_monta_public as wp
from scripts.v9_global_closure import sha,write
from scripts.v9_verified_renewal_inputs import require
def export_map(shards,target):
    ws.validate_output(shards)
    source,parts=ws.validate_shards(shards)
    require(all(p.get("sharedMapScope")=="public_zoom15_wide_v1" for p in parts),"shared_map_scope")
    by={r["stationIdNormalized"]:r for p in parts for r in p["stations"]}
    rows=[]
    for s in source:
        r=by[s["stationIdNormalized"]];m=r.get("publicMap")
        require(isinstance(m,dict) and set(m)=={"calls","groups"} and type(m["calls"]) is int and m["calls"]>=1 and isinstance(m["groups"],list),"shared_map_capture")
        rows.append({"stationKey":re.sub(r"[^A-Z0-9]","",str(s["stationIdNormalized"]).upper()),**m})
    proof={"schemaVersion":1,"scope":"public_zoom15_wide_v1","inventorySha256":sha((shards/ws.INPUT).read_bytes()),"stations":rows}
    write(target,proof)
    return sha(target.read_bytes())
def chain(out,inventory,*,shard_fixture=None,detail_fixture=None,runner=subprocess.run):
    require(not out.exists(),"new_shared_map_generation")
    out.mkdir(parents=True)
    def shared_runner(command,**kw):
        env=dict(kw.pop("env"));env["WAAT_SHARED_MAP"]="1"
        return runner(command,env=env,**kw)
    ws.run(out/"shards",inventory,fixture_map=shard_fixture,runner=shared_runner)
    path=out/"map.json";d=export_map(out/"shards",path)
    def detail_runner(command,**kw):
        env=dict(kw.pop("env"));env.update(WAAT_PUBLIC_SHARED_MAP=str(path),WAAT_PUBLIC_SHARED_MAP_SHA256=d)
        return runner(command,env=env,**kw)
    wp.run(out/"detail",inventory,fixture_map=detail_fixture,runner=detail_runner)
    p=wp.validate_output(out/"detail")
    require(p["scope"]["sharedMapSha256"]==d and p["scope"]["additionalStationMapCalls"]==0 and sha(path.read_bytes())==d,"shared_map_proof")
    result={"scope":"public_zoom15_wide_v1","mapSha256":d,"inventorySha256":sha((out/"shards"/ws.INPUT).read_bytes()),"stations":p["counts"]["irveStationCount"],"inheritedMapCalls":p["counts"]["mapCalls"],"additionalStationMapCalls":0,"detailedGroups":p["counts"]["directWaatGroupCount"],"liveNarrowScopeParityPending":True,"publication":False}
    write(out/"shared-map-proof.json",result)
    return result

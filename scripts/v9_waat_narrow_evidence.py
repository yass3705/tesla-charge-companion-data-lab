#!/usr/bin/env python3
"""Qualify a partial WAAT evidence projection without a duplicate map or scope change."""
import json,re,tempfile,subprocess
from pathlib import Path
from scripts.v9_global_closure import sha,write
from scripts.v9_g2_final_six_batch import archive,need
from v9_rebuild import waat_monta_sharded as ws,waat_monta_public as wp
from tests.test_v9_waat_inventory import FixtureRunner
from tests.test_v9_waat_monta_public import archived_fixture
from v9_rebuild.cwd_script import run as inventory_run
SCOPE="public_zoom17_narrow_evidence_v1"
def export_map(shards,target):
    ws.validate_output(shards)
    source,parts=ws.validate_shards(shards)
    need(all(p.get("sharedMapScope")==SCOPE for p in parts),"narrow_map_scope")
    by={r["stationIdNormalized"]:r for p in parts for r in p["stations"]}
    rows=[]
    for s in source:
        v=by[s["stationIdNormalized"]]["publicMap"]
        need(type(v["calls"]) is int and v["calls"]>=1 and isinstance(v["groups"],list),"map_record")
        rows.append({"stationKey":re.sub(r"[^A-Z0-9]","",str(s["stationIdNormalized"]).upper()),**v})
    write(target,{"schemaVersion":1,"scope":SCOPE,"inventorySha256":sha((shards/ws.INPUT).read_bytes()),"stations":rows})
    return sha(target.read_bytes())
def detail(shards,inventory,out,map_path,fixture=None):
    digest=export_map(shards,map_path)
    return detail_from_map(inventory,out,map_path,digest,fixture)
def detail_from_map(inventory,out,map_path,digest,fixture=None):
    need(sha(map_path.read_bytes())==digest,"map_digest")
    def runner(command,**kw):
        env=dict(kw.pop("env"));env.update(WAAT_PUBLIC_SHARED_MAP=str(map_path),WAAT_PUBLIC_SHARED_MAP_SHA256=digest,WAAT_PUBLIC_NARROW_EVIDENCE="1")
        return subprocess.run(command,env=env,**kw)
    wp.run(out,inventory,fixture_map=fixture,runner=runner)
    v=wp.validate_output(out)
    need(v["scope"]["sharedMapSha256"]==digest and v["scope"]["additionalStationMapCalls"]==0 and v["scope"]["partialNarrowEvidenceOnly"] is True and v["scope"]["sharedMapScope"]==SCOPE,"partial_scope")
    need(all(s["rankableDirect"] is False for s in v["stations"]),"unadmitted")
    return {"scope":SCOPE,"additionalStationMapCalls":0,"mapSha256":digest,"inventorySha256":sha((out/wp.INPUT).read_bytes()),"groups":v["counts"]["directWaatGroupCount"],"fullWideScopeProven":False,"admitted":False}
def test(root):
    inventory=root/"inventory";inventory_run(inventory,"waat_inventory",runner=FixtureRunner())
    f=archived_fixture(root);raw=json.loads(f.read_text())["map:48.85,2.35"]["data"]
    sf=root/"shard-map.json";write(sf,{"FRWA2P000001":{"status":200,"data":raw}})
    ws.run(root/"legacy",inventory,fixture_map=sf)
    def capture(command,**kw):
        env=dict(kw.pop("env"));env["WAAT_RETAIN_NARROW_MAP"]="1"
        return subprocess.run(command,env=env,**kw)
    ws.run(root/"capture",inventory,fixture_map=sf,runner=capture)
    x=ws.validate_output(root/"legacy");y=ws.validate_output(root/"capture")
    need(x["counts"]==y["counts"],"legacy_counts")
    need(x["stations"]==[{k:v for k,v in s.items() if k!="publicMap"} for s in y["stations"]],"legacy_narrow_projection")
    # Prove no map fallback: make the fixture's map entry unusable while leaving detail responses.
    d=json.loads(f.read_text());d["map:48.85,2.35"]={"status":429,"data":None}
    df=root/"detail-only.json";write(df,d)
    q=detail(root/"capture",inventory,root/"detail",root/"shared.json",df)
    need(q["groups"]==1,"fixture_detail")
    try:export_map(root/"legacy",root/"bad.json")
    except ValueError:pass
    else:raise ValueError("unscoped_map_accepted")
    return dict(q,status="narrow_partial_candidate_fixture_pass",legacyNarrowProjectionUnchanged=True,unscopedMapRejected=True,noSupplierCalls=True)
def audit(out,plan,git):
    a=plan["waatNarrowEvidenceAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rr=old["rows"]
        need(old["installed"]==110 and old["publication"] is False and len(rr)==25,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rr),"prior_rows")
        ca=json.loads(z.read("recurring-schedule-candidate.json"))
        need(ca["status"]=="PASS" and ca["rawEvidenceOnly"] is True and ca["strictRenewalsQualified"]==0,"swiss_evidence_scope")
        previous=z.read("v9-scheduled-swiss-evidence-reviewed.yml")
        need(sha(previous)==ca["candidateSha256"],"prior_candidate")
    need(git("show",plan["base"]+":.github/workflows/v9-scheduled.yml").encode()==previous,"exact_installed_workflow")
    rows={r["source"]:dict(r,newExecution=False) for r in rr}
    with tempfile.TemporaryDirectory() as t:
        proof=test(Path(t))
    rows["FR:waat_monta_public"].update(newExecution=True,narrowEvidenceQualification=proof)
    for sid in ca["sources"]:rows[sid]["rawEvidenceInstalled"]=True
    for sid,row in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),row)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":110,"rawEvidenceRoutesInstalled":4,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":25,"active":17,"installed":110,"rawEvidenceRoutesInstalled":4,"waat":proof,"supplierCalls":0,"publication":False})

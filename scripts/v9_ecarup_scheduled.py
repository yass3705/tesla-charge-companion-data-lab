#!/usr/bin/env python3
"""One weekly eCarUp grid, using the same-run Swiss national artifact; retain complete objects."""
import argparse,io,json,os,stat,sys,zipfile
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID,sha,write
from scripts.v9_electroverse_cycle_history import all_items
from scripts.v9_fixed_core_scheduled import WORKFLOW
from scripts.v9_verified_renewal_inputs import require,seal,verified_state
from scripts.swiss_national_input import URL,validate
from scripts.v9_ecarup_live_chain import collect_raw,run_chain,S
from v9_rebuild.orchestrator import artifact_digest
SLOT="17 2 * * *"
ROUTES={"CH:ecarup_owner":"owner","CH:ecarup_coordinate":"coordinate","CH:ecarup_finalization":"final","CH:ewo_ecarup":"ewo"}
def identity(run):
    return run.get("workflow_id")==WORKFLOW and run.get("head_branch")=="main" and run.get("event")=="schedule" and run.get("repository",{}).get("id")==REPO_ID and run.get("run_attempt")==1
def due(run):
    require(identity(run),"scheduled_identity")
    return datetime.fromisoformat(run["created_at"].replace("Z","+00:00")).weekday()==2
def national_parent(run,out,get=gh):
    require(identity(run),"scheduled_identity")
    jobs=all_items(get,f"actions/runs/{run['id']}/jobs?per_page=100","jobs")
    hit=[j for j in jobs if j["name"]=="swiss-shared-projection"]
    require(len(hit)==1,"swiss_parent_job")
    j=hit[0];require(j["run_id"]==run["id"] and j["head_sha"]==run["head_sha"] and j["status"]=="completed" and j["conclusion"]=="success","swiss_parent_provenance")
    arts=all_items(get,f"actions/runs/{run['id']}/artifacts?per_page=100","artifacts")
    hits=[a for a in arts if a["name"]=="tcc-v9-swiss-national-generation"]
    require(len(hits)==1,"swiss_parent_artifact")
    a=hits[0];o=a["workflow_run"]
    require(not a["expired"] and o["id"]==run["id"] and o["head_sha"]==run["head_sha"] and o["head_branch"]=="main" and o["repository_id"]==REPO_ID,"swiss_parent_origin")
    raw=get(f"actions/artifacts/{a['id']}/zip",binary=True)
    require(a["digest"]=="sha256:"+sha(raw) and a["size_in_bytes"]==len(raw),"swiss_parent_zip_sha")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=set(z.namelist())
        require(names=={"national/national.json","national/manifest.json","projections/generation.json"} and len(z.namelist())==3 and z.testzip() is None and not any(stat.S_ISLNK(i.external_attr>>16) for i in z.infolist()),"swiss_parent_zip_entries")
        b=z.read("national/national.json");m=json.loads(z.read("national/manifest.json"));g=json.loads(z.read("projections/generation.json"))
    require(m["source"]==URL and str(m["runId"])==str(run["id"]) and m["bytes"]==len(b) and m["sha256"]==sha(b)==g["nationalSha256"] and g["status"]=="complete","swiss_parent_binding")
    validate(b);require(not out.exists(),"new_pin_required");out.mkdir()
    (out/"national.json").write_bytes(b);write(out/"manifest.json",m)
    return {"artifactId":a["id"],"nationalSha256":m["sha256"],"runId":run["id"]}
def build_collections(out,pin,d,raw,*,runner=None):
    require(not out.exists(),"new_collection_generation")
    out.mkdir();kwargs={} if runner is None else {"runner":runner}
    rows=run_chain(out/"chain",pin,d,raw,**kwargs)
    require(set(rows)==set(ROUTES) and all(v["status"]=="ok" for v in rows.values()),"incomplete_ecarup_chain")
    require(sha(pin.read_bytes())==d,"national_pin_mutation")
    # Use the exact validated outputs; each contains its provenance, not a second acquisition.
    for sid,name in ROUTES.items():
        stage=out/"chain"/name
        require(artifact_digest(stage)[0]==rows[sid]["artifactSetSha256"],"validated_set_changed")
        require(rows[sid]["nationalSha256"]==d and rows[sid]["rawSha256"]==sha(raw.read_bytes()),"generation_mismatch")
        target=out/"collections"/sid.replace(":","_");target.mkdir(parents=True)
        parent=rows["CH:ecarup_owner"]["artifactSetSha256"] if sid=="CH:ecarup_coordinate" else rows["CH:ecarup_coordinate"]["artifactSetSha256"] if sid=="CH:ecarup_finalization" else None
        row=seal(target,S[sid],stage,parent_sha=parent)
        require(row["artifact_set_sha256"]==rows[sid]["artifactSetSha256"],"sealed_set_changed")
        verified_state(target,S[sid])
    return {"status":"complete","rows":rows,"nationalSha256":d,"rawSha256":sha(raw.read_bytes()),"publication":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule" and os.environ.get("SLOT")==SLOT,"scheduled_main_only")
    require(not a.out.exists() and a.out.resolve()!=ROOT and ROOT not in a.out.resolve().parents,"new_workdir")
    run=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"]);require(identity(run) and run["head_sha"]==os.environ["GITHUB_SHA"],"current_run_provenance")
    a.out.mkdir();proof={"status":"skipped","publication":False}
    if due(run):
        parent=national_parent(run,a.out/"national");os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
        raw=a.out/"raw.json";acquisition=collect_raw(raw)
        proof=build_collections(a.out/"result",a.out/"national/national.json",parent["nationalSha256"],raw)
        proof.update(parent=parent,acquisition=acquisition)
    write(a.out/"proof.json",proof)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:print("status="+proof["status"],file=f)
if __name__=="__main__":main()

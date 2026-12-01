#!/usr/bin/env python3
"""Bind a same-run verified parent; no stale fallback or duplicate national calls."""
import argparse,hashlib,io,json,os,re,stat,subprocess,sys,zipfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID,write,sha
from scripts.v9_verified_renewal_inputs import require,verified_state,derived
from scripts.swiss_national_input import validate as validate_national
from v9_rebuild.orchestrator import read_sources,run_batch,artifact_digest,safe_relative,validated_dependency
from v9_rebuild import swiss_powerup,swiss_powerup_closeout,waat_monta_sharded
WORKFLOW=425938005
ROUTES={"waat":("reviewed-renewal (FR:waat_inventory)","tcc-v9-collection-FR_waat_inventory"),"powerup":("swiss-shared-projection","tcc-v9-swiss-national-generation")}
S={s["id"]:s for s in read_sources()}
def identity(run,expected_head):
    return run["workflow_id"]==WORKFLOW and run["head_branch"]=="main" and run["event"]=="schedule" and run["repository"]["id"]==REPO_ID and run["head_sha"]==expected_head and run["run_attempt"]==1
def parent_zip(mode,run_id,head,get=gh):
    run=get("actions/runs/"+str(run_id));require(run["id"]==run_id and identity(run,head),"current_run_provenance")
    name,artifact=ROUTES[mode]
    js=get(f"actions/runs/{run_id}/jobs?per_page=100")
    require(js["total_count"]==len(js["jobs"]),"jobs_pagination")
    matches=[j for j in js["jobs"] if j["name"]==name]
    require(len(matches)==1,"parent_job_identity");j=matches[0]
    require(j["run_id"]==run_id and j["head_sha"]==head and j["status"]=="completed" and j["conclusion"]=="success","parent_job_not_successful")
    ar=get(f"actions/runs/{run_id}/artifacts?per_page=100")
    require(ar["total_count"]==len(ar["artifacts"]),"artifacts_pagination")
    matches=[a for a in ar["artifacts"] if a["name"]==artifact]
    require(len(matches)==1 and not matches[0]["expired"],"same_run_parent_unavailable")
    a=matches[0];o=a["workflow_run"]
    require(o["id"]==run_id and o["head_sha"]==head and o["head_branch"]=="main" and o["repository_id"]==REPO_ID,"same_run_parent_origin")
    raw=get("actions/artifacts/"+str(a["id"])+"/zip",binary=True)
    require(a["digest"]=="sha256:"+sha(raw) and a["size_in_bytes"]==len(raw),"same_run_parent_zip")
    return raw,{"runId":run_id,"headSha":head,"jobId":j["id"],"artifactId":a["id"],"zipSha256":sha(raw)}
def unzip(raw,out,expected):
    require(not out.exists(),"new_parent_required")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        require(z.testzip() is None and len(names)==len(set(names)) and not any(stat.S_ISLNK(i.external_attr>>16) for i in z.infolist()),"parent_zip_structure")
        require(set(names)==expected(z),"parent_entries")
        for name in names:
            p=out/safe_relative(name);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(name))
def restore_waat(raw,out,adapter_sha):
    spec=dict(S["FR:waat_inventory"],manifest_sha256=adapter_sha)
    def entries(z):
        m=json.loads(z.read("manifest.json"));require(len(m["sources"])==1,"inventory_manifest")
        r=m["sources"][0];d=r["artifact_set_sha256"]
        require(r["source"]==spec["id"] and re.fullmatch(r"[a-f0-9]{64}",d),"inventory_identity")
        prefix="objects/FR_waat_inventory/"+d+"/"
        return {"manifest.json"}|{prefix+f["path"] for f in r["files"]}
    unzip(raw,out,entries)
    state=verified_state(out,spec)
    validated_dependency(out,spec["id"],spec["module"])
    return state
def restore_national(raw,out,run_id):
    unzip(raw,out,lambda _:{"national/national.json","national/manifest.json","projections/generation.json"})
    path=out/"national/national.json";b=path.read_bytes()
    m=json.loads((out/"national/manifest.json").read_bytes());g=json.loads((out/"projections/generation.json").read_bytes())
    require(str(m["runId"])==str(run_id) and m["sha256"]==sha(b) and m["bytes"]==len(b),"national_manifest")
    require(g["nationalSha256"]==m["sha256"] and g["scope"]=="national_projection_only" and g["status"]=="complete","national_generation")
    validate_national(b)
    return path,m["sha256"]
def powerup_chain(out,pin,digest,runner=subprocess.run):
    require(sha(pin.read_bytes())==digest,"national_pin")
    p="CH:powerup_monta";c="CH:powerup_closeout";parent=out/p.replace(":","_")
    out.mkdir(parents=True,exist_ok=False)
    with patch.dict(os.environ,TCC_CH_OICP_FILE=str(pin),TCC_CH_OICP_SHA256=digest):
        manifest=run_batch([S[p]],parent,workers=1,attempts=1,runner=runner)
        r=manifest["sources"][0];rows={p:{"status":r["status"],"reason":r.get("reason"),"artifactSetSha256":r.get("artifact_set_sha256"),"nationalSha256":digest}}
        if r["status"]=="ok":
            state=verified_state(parent,S[p]);swiss_powerup.validate_output(state)
            child=derived(out/c.replace(":","_"),S[c],S[p],parent,runner)
            rows[c]=child
        else:rows[c]={"status":"blocked","reason":"validated_parent_unavailable"}
    require(sha(pin.read_bytes())==digest,"national_modified")
    return rows
def waat_chain(out,parent,runner=subprocess.run):
    s="FR:waat_monta_sharded"
    return {s:derived(out/s.replace(":","_"),S[s],S["FR:waat_inventory"],parent,runner)}
def main():
    p=argparse.ArgumentParser();p.add_argument("--mode",choices=ROUTES,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--waat-adapter-sha");a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule","scheduled_main_only")
    require(not a.out.exists() and a.out.resolve()!=ROOT and ROOT not in a.out.resolve().parents,"new_workdir")
    a.out.mkdir(parents=True);run=int(os.environ["GITHUB_RUN_ID"])
    raw,proof=parent_zip(a.mode,run,os.environ["GITHUB_SHA"])
    parent=a.out/"parent";out=a.out/"collections"
    if a.mode=="waat":
        require(bool(a.waat_adapter_sha),"inventory_adapter_pin")
        restore_waat(raw,parent,a.waat_adapter_sha);out.mkdir()
        os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
        if os.environ.get("WAAT_NARROW_EVIDENCE_CAPTURE")=="1":
            from scripts.v9_waat_scheduled_evidence import capture_runner
            rows=waat_chain(out,parent,runner=capture_runner(a.out/"narrow-map.json"))
        else:rows=waat_chain(out,parent)
    else:
        pin,digest=restore_national(raw,parent,run)
        os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
        rows=powerup_chain(out,pin,digest)
    write(a.out/"chain-result.json",{"mode":a.mode,"parent":proof,"rows":rows,"publication":False})
    return 0 if all(r["status"]=="ok" for r in rows.values()) else 1
if __name__=="__main__":raise SystemExit(main())

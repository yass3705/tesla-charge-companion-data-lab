#!/usr/bin/env python3
"""Select and restore an exact recurring Electroverse tariff generation.
This module is not a schedule and never calls the supplier.
"""
import hashlib,io,json,re,shutil,stat,zipfile
from pathlib import Path
from scripts.v9_electroverse_cycle import validate_baseline,checkpoint_proof,choose_phase,ensure_no_rewind,read,write
from scripts.v9_verified_renewal_inputs import require
from v9_rebuild.orchestrator import artifact_digest,safe_relative
from v9_rebuild import electroverse as ev
TITLE="V9 Electroverse renewal"
JOB="electroverse-cycle"
ARTIFACT="tcc-v9-electroverse-cycle-state"

def identity(run,workflow,repository):
    return (run.get("workflow_id")==workflow and run.get("head_branch")=="main"
            and run.get("event")=="schedule" and run.get("display_title")==TITLE
            and run.get("repository",{}).get("id")==repository and run.get("run_attempt")==1)

def all_items(get,path,key):
    rows=[];seen=set();total=None
    for page in range(1,21):
        data=get(path+("" if page==1 else "&page="+str(page)))
        if total is None:total=data["total_count"]
        require(data["total_count"]==total,"cycle_listing_changed")
        batch=data[key]
        for row in batch:
            require(row["id"] not in seen,"cycle_listing_duplicate")
            seen.add(row["id"]);rows.append(row)
        if len(rows)==total:return rows
        require(len(rows)<total and len(batch)==100,"cycle_listing_incomplete")
    raise ValueError("cycle_listing_limit")

def latest(current,workflow,repository,cutoff,get,*,job=JOB,artifact=ARTIFACT):
    require(identity(current,workflow,repository),"current_cycle_identity")
    seen=set()
    last_number=current["run_number"]
    for page in range(1,21):
        data=get(f"actions/workflows/{workflow}/runs?branch=main&event=schedule&per_page=100&page={page}")
        runs=data["workflow_runs"]
        for run in runs:
            rid=run["id"];n=run["run_number"]
            require(rid not in seen,"cycle_duplicate_run");seen.add(rid)
            if n>=current["run_number"]:continue
            require(n<last_number,"cycle_history_order");last_number=n
            if run["created_at"]<cutoff:return None
            if run.get("display_title")!=TITLE:continue
            require(identity(run,workflow,repository) and run["status"]=="completed","prior_cycle_identity")
            jobs=all_items(get,f"actions/runs/{rid}/jobs?per_page=100","jobs")
            match=[j for j in jobs if j["name"]==job]
            require(len(match)==1,"cycle_job_identity")
            j=match[0]
            require(j["run_id"]==rid and j["head_sha"]==run["head_sha"] and j["status"]=="completed","cycle_job_provenance")
            if j["conclusion"]!="success":
                require(j["conclusion"] in ("failure","cancelled","timed_out","skipped"),"cycle_job_conclusion")
                continue
            data=all_items(get,f"actions/runs/{rid}/artifacts?per_page=100","artifacts")
            matches=[a for a in data if a["name"]==artifact]
            require(len(matches)==1 and not matches[0]["expired"],"cycle_state_unavailable")
            a=matches[0];o=a["workflow_run"]
            require(o["id"]==rid and o["head_sha"]==run["head_sha"] and o["head_branch"]=="main" and o["repository_id"]==repository,"cycle_artifact_origin")
            return run,j,a
        if len(runs)<100:return None
    raise ValueError("cycle_history_limit")

def describe(root,*,chunk_size=ev.CHUNK_SIZE):
    require(not root.is_symlink() and not any(p.is_symlink() for p in root.rglob("*")),"cycle_symlink")
    sid,state,d=validate_baseline(root/"baseline")
    pending=root/"pending";p=None
    if pending.exists():
        r=read(pending/"checkpoint.json");mode=r["mode"]
        require(r==checkpoint_proof(pending/"state",mode,d,chunk_size=chunk_size),"cycle_checkpoint_integrity")
        ensure_no_rewind(state,pending/"state")
        p={"mode":mode,"artifactSetSha256":r["artifactSetSha256"]}
    return {"schemaVersion":1,"baselineSource":sid,"baselineSetSha256":d,"pending":p}

def validate(root,*,chunk_size=ev.CHUNK_SIZE):
    manifest=read(root/"cycle.json")
    require(manifest==describe(root,chunk_size=chunk_size),"cycle_manifest")
    require({p.name for p in root.iterdir()}==({"cycle.json","baseline","pending"} if manifest["pending"] else {"cycle.json","baseline"}),"cycle_extra_entries")
    return manifest

def retain(out,prior_baseline,result_dir,result,*,chunk_size=ev.CHUNK_SIZE):
    require(not out.exists(),"cycle_new_state")
    _,old,d=validate_baseline(prior_baseline)
    require(result["parentSetSha256"]==d,"cycle_parent")
    out.mkdir(parents=True)
    if result["status"]=="checkpoint":
        shutil.copytree(prior_baseline,out/"baseline")
        shutil.copytree(result_dir/"retained",out/"pending")
    elif result["status"]=="complete":
        _,new,new_d=validate_baseline(result_dir/"collection")
        require(new_d==result["artifactSetSha256"],"cycle_result_set")
        require(read(result_dir/"collection/manifest.json")["parentSetSha256"]==d,"cycle_parent")
        ensure_no_rewind(old,new)
        shutil.copytree(result_dir/"collection",out/"baseline")
    else:raise ValueError("cycle_result_status")
    write(out/"cycle.json",describe(out,chunk_size=chunk_size))
    return validate(out,chunk_size=chunk_size)

def restore(selected,out,get,*,chunk_size=ev.CHUNK_SIZE,validator=None):
    run,job,a=selected
    raw=get("actions/artifacts/"+str(a["id"])+"/zip",binary=True)
    require(a["digest"]=="sha256:"+hashlib.sha256(raw).hexdigest() and len(raw)==a["size_in_bytes"],"cycle_zip_integrity")
    require(not out.exists(),"cycle_new_state")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        require(z.testzip() is None and len(names)==len(set(names)) and not any(stat.S_ISLNK(i.external_attr>>16) or i.is_dir() for i in z.infolist()),"cycle_zip_structure")
        require(sum(i.file_size for i in z.infolist())<=2_000_000_000,"cycle_zip_size")
        for name in names:
            p=out/safe_relative(name);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(name))
    return validator(out) if validator is not None else validate(out,chunk_size=chunk_size)

def requested_phase(root,request,*,chunk_size=ev.CHUNK_SIZE):
    m=validate(root,chunk_size=chunk_size)
    return choose_phase(request,m["pending"]["mode"] if m["pending"] else None)

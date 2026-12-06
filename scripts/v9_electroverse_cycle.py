#!/usr/bin/env python3
"""One Electroverse generation at a time; status is optional, never tariff admission."""
from __future__ import annotations
import json,os,shutil,subprocess,re,sys
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_verified_renewal_inputs import require,verified_state,seal
from v9_rebuild.orchestrator import read_sources,artifact_digest,run_isolated_process
from v9_rebuild import electroverse as ev,electroverse_status as status,electroverse_overlay as overlay
from v9_rebuild.electroverse_renewal import timestamp
S={s["id"]:s for s in read_sources()}
FULL="FR:electroverse_full";DAILY="FR:electroverse_daily";STATUS="FR:electroverse_status";OVERLAY="FR:electroverse_overlay"
def read(p):return json.loads(Path(p).read_bytes())
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n")
def mapped(state):
    ids=[str(r["electroverseLocationPk"]) for r in ev.read_json(state/ev.MAPPING)["mappings"]]
    require(len(ids)==len(set(ids)),"duplicate_mapping")
    return set(ids)
def checked(state):
    p=state/ev.CACHE/"checked-at.json"
    return ev.read_json(p)["checkedAt"] if p.is_file() else {}
def validate_baseline(bundle):
    m=read(bundle/"manifest.json");require(len(m["sources"])==1,"one_tariff_generation")
    sid=m["sources"][0]["source"];require(sid in (FULL,DAILY),"tariff_source")
    row=m["sources"][0];spec=S[sid]
    # PR #373 changed the adapter fingerprint without changing the existing
    # last-good daily tariff archive. Accept only the verified transition from
    # scheduled run 47475575155 (artifact 15913638215); do not rewrite it.
    if (sid==DAILY
            and spec["manifest_sha256"]=="6f59065b19737c0fce070cba4cbe41b9f4e3145ce772eb67f1c9bb3f3eb42bb1"
            and row.get("manifest_sha256")=="2c4c82a4bca47b153677b792678310044cc45f1c2762cf832863b352ddb935ed"
            and row.get("artifact_set_sha256")=="0c0cc56ccfdcd23ba0743df1c560e015c94622ee09a9aeec1864971ecfb7d55a"):
        spec={**spec,"manifest_sha256":row["manifest_sha256"]}
    state=verified_state(bundle,spec);ev.validate_state(state)
    require(not (state/ev.LEDGER).exists(),"pending_baseline")
    return sid,state,artifact_digest(state)[0]
def choose_phase(request,pending_mode):
    require(request in ("full","daily","status"),"phase")
    if pending_mode is not None:
        require(pending_mode in ("full","daily"),"checkpoint_mode")
        return pending_mode
    return request
def checkpoint_proof(state,mode,parent_digest,*,chunk_size=ev.CHUNK_SIZE):
    ev.validate_state(state,require_complete=False)
    require(not any(p.is_symlink() for p in state.rglob("*")),"checkpoint_symlink")
    ledger=state/ev.LEDGER
    if ledger.exists():
        r=ev.read_json(ledger);require(r.get("mode")==mode,"checkpoint_mode")
        done=r.get("completed");pending=r.get("pending");ids=mapped(state)
        require(isinstance(done,list) and done==list(range(0,len(done)*chunk_size,chunk_size)),"checkpoint_offsets")
        if mode=="daily":require(not done,"daily_checkpoint_already_complete")
        if pending is not None:
            pks=pending.get("pks");require(isinstance(pks,list) and len(pks)==len(set(pks)),"pending_identity")
            require(pending.get("offset")==len(done)*chunk_size,"pending_offset")
            if mode=="full":require(set(pks)<=ids,"pending_outside_mapping")
        require(bool(done) or pending is not None,"empty_cursor")
    else:
        # A failed daily inventory selector can retain its tile evidence before a cursor exists.
        require(mode=="daily" and (state/ev.REPORTS/"daily-delta.json").is_file(),"checkpoint_no_cursor")
    d,files=artifact_digest(state)
    return {"schemaVersion":1,"mode":mode,"parentSetSha256":parent_digest,"artifactSetSha256":d,"files":files}
def restore_checkpoint(bundle,destination,mode,parent_digest,*,chunk_size=ev.CHUNK_SIZE):
    p=read(bundle/"checkpoint.json");state=bundle/"state"
    require(p==checkpoint_proof(state,mode,parent_digest,chunk_size=chunk_size),"checkpoint_integrity")
    shutil.copytree(state,destination)
def ensure_no_rewind(old,new):
    a=checked(old);b=checked(new);ids=mapped(new)
    require(all(pk in b and timestamp(b[pk])>=timestamp(when) for pk,when in a.items() if pk in ids),"checked_at_rewind")
def tariff_step(out,baseline,request,*,pending=None,runner=run_isolated_process,chunk_size=ev.CHUNK_SIZE,full_budget=1800):
    require(not out.exists(),"new_generation_required")
    _,source,parent_digest=validate_baseline(baseline)
    prior=read(pending/"checkpoint.json") if pending else None
    mode=choose_phase(request,prior["mode"] if prior else None)
    require(mode in ("daily","full"),"tariff_phase_required")
    out.mkdir(parents=True);stage=out/"staged"
    if pending:restore_checkpoint(pending,stage,mode,parent_digest,chunk_size=chunk_size)
    # The previously approved adapter keeps its own 429/backoff and retry rules.
    # Limit every child process; do not extend the historical orchestrator budget.
    def bounded(command,**kwargs):
        kwargs["timeout"]=min(kwargs.get("timeout",2400),2400)
        return runner(command,**kwargs)
    try:
        ev.run(stage,mode,source=source,runner=bounded,chunk_size=chunk_size,
               max_chunks=1 if mode=="full" else None,
               window_budget_seconds=full_budget if mode=="full" else None)
    except (ev.IncompleteCollection,ev.WindowBudgetReached,subprocess.TimeoutExpired) as e:
        ev.recover_window(stage)
        proof=checkpoint_proof(stage,mode,parent_digest,chunk_size=chunk_size)
        keep=out/"retained";keep.mkdir();stage.rename(keep/"state");write(keep/"checkpoint.json",proof)
        return {"status":"checkpoint","mode":mode,"reason":type(e).__name__,"parentSetSha256":parent_digest,"checkpointSetSha256":proof["artifactSetSha256"],"publication":False}
    ev.validate_state(stage)
    require(not (stage/ev.LEDGER).exists(),"complete_has_cursor")
    ensure_no_rewind(source,stage)
    if mode=="full":
        require(mapped(source)==mapped(stage),"full_mapping_changed")
        old=checked(source);new=checked(stage)
        require(all(pk in new and (pk not in old or timestamp(new[pk])>timestamp(old[pk])) for pk in mapped(stage)),"full_coverage_not_new")
    else:ev.validate_daily_inventory(stage)
    sid=FULL if mode=="full" else DAILY
    collection=out/"collection";collection.mkdir();r=seal(collection,S[sid],stage,parent_sha=parent_digest)
    return {"status":"complete","mode":mode,"source":sid,"parentSetSha256":parent_digest,"artifactSetSha256":r["artifact_set_sha256"],"publication":False}
def status_step(out,baseline,*,pending=None,runner=run_isolated_process):
    require(not out.exists(),"new_status_generation_required")
    _,source,parent_digest=validate_baseline(baseline);fingerprint=status.cache_fingerprint(source)
    out.mkdir(parents=True);stage=out/"staged"
    if pending:
        p=read(pending/"checkpoint.json");state=pending/"state";v=status.validate_partial(state);d,fs=artifact_digest(state)
        require(p=={"parentSetSha256":parent_digest,"fingerprint":fingerprint,"artifactSetSha256":d,"files":fs} and v["fingerprint"]==fingerprint,"status_checkpoint_parent")
        shutil.copytree(state,stage)
    def bounded(command,**kwargs):
        kwargs["timeout"]=min(kwargs.get("timeout",2400),2400)
        return runner(command,**kwargs)
    try:status.run(stage,source=source,runner=bounded)
    except (status.IncompleteStatus,subprocess.TimeoutExpired) as e:
        v=status.validate_partial(stage);require(v["fingerprint"]==fingerprint,"status_parent_changed")
        d,fs=artifact_digest(stage);keep=out/"retained";keep.mkdir();stage.rename(keep/"state")
        write(keep/"checkpoint.json",{"parentSetSha256":parent_digest,"fingerprint":fingerprint,"artifactSetSha256":d,"files":fs})
        return {"status":"checkpoint","source":STATUS,"parentSetSha256":parent_digest,"fingerprint":fingerprint,"verifiedLocations":v["verified_locations"],"reason":type(e).__name__,"publication":False}
    status.validate_complete(stage,require_fresh_parts=False)
    require(status.cache_fingerprint(stage)==fingerprint,"status_parent_changed")
    collection=out/"collection";collection.mkdir();r=seal(collection,S[STATUS],stage,parent_sha=parent_digest)
    return {"status":"complete","source":STATUS,"parentSetSha256":parent_digest,"artifactSetSha256":r["artifact_set_sha256"],"publication":False}
def overlay_step(out,baseline,*,status_bundle=None,runner=run_isolated_process):
    require(not out.exists(),"new_overlay_generation_required")
    _,source,parent_digest=validate_baseline(baseline);status_source=None;rejected=False
    if status_bundle is not None:
        try:
            status_source=verified_state(status_bundle,S[STATUS]);status.validate_complete(status_source,require_fresh_parts=False)
        except (ValueError,OSError,RuntimeError,KeyError,TypeError):
            rejected=True;status_source=None
    out.mkdir(parents=True);stage=out/"staged"
    # No supplier credentials in the overlay subprocess, even when called from a tariff job.
    def offline_runner(command,**kwargs):
        env={k:v for k,v in (kwargs.get("env") or os.environ).items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|SUBSCRIPTION_KEY",k,re.I)}
        return runner(command,**{**kwargs,"env":env})
    overlay.run(stage,source=source,status_source=status_source,status_input_rejected=rejected,runner=offline_runner)
    m=overlay.validate_output(stage);selection=read(stage/overlay.STATUS_SELECTION)
    collection=out/"collection";collection.mkdir();r=seal(collection,S[OVERLAY],stage,parent_sha=parent_digest)
    return {"status":"complete","source":OVERLAY,"parentSetSha256":parent_digest,"artifactSetSha256":r["artifact_set_sha256"],"offers":sum(x["count"] for x in m["tiles"]),"optionalStatus":selection,"publication":False}

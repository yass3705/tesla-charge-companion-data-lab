#!/usr/bin/env python3
"""Scheduled Electroverse entrypoint, no public promotion or supplier discovery."""
import argparse,os,shutil,subprocess,sys
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_verified_renewal_inputs import require,seal
from scripts.v9_electroverse_cycle import S,DAILY,validate_baseline,tariff_step,overlay_step,write
from v9_rebuild.electroverse_renewal import timestamp
from scripts import v9_electroverse_cycle_history as hist
from scripts import v9_electroverse_status_history as sh
from v9_rebuild import electroverse as ev
from v9_rebuild.orchestrator import artifact_digest,run_isolated_process

WORKFLOW=425938005
CUTOFF="2026-11-30T12:44:03Z"
DAILY_CRON="47 22 * * *"
FULL_CRON="17 0 * * 0"
STATUS_CRON="47 12 * * *"
STATUS_JOB="electroverse-status-cycle"
STATUS_ARTIFACT="tcc-v9-electroverse-status-state"
def request(cron):
    require(cron in (DAILY_CRON,FULL_CRON,STATUS_CRON),"electroverse_cron")
    return {DAILY_CRON:"daily",FULL_CRON:"full",STATUS_CRON:"status"}[cron]

def bootstrap(out):
    out.mkdir(parents=True);stage=out/"staged";stage.mkdir()
    r=restore_receipt(S[DAILY]["evidence"],stage)
    require(r["sourceId"]==DAILY and r["technicalValidation"]=="PASS","tariff_bootstrap_receipt")
    ev.validate_state(stage)
    require(artifact_digest(stage)[0]==r["artifactSetSha256"],"tariff_bootstrap_set")
    seal(out,S[DAILY],stage,parent_sha=None)
    return out

def clean_runner(command,**kwargs):
    env=dict(kwargs.pop("env",None) or os.environ)
    env.pop("GH_TOKEN",None);env.pop("GITHUB_TOKEN",None)
    return run_isolated_process(command,env=env,**kwargs)

def provider_prejoin_cooldown(baseline, now):
    _,source,_=validate_baseline(baseline)
    path=source/ev.INVENTORY/"france-prejoin-details.json"
    if not path.is_file():return None
    d=ev.read_json(path)
    require(d.get("scope")=="provider_evse_detail_before_irve" and d.get("publication") is False,
            "prejoin_scope")
    until=d.get("providerCooldownUntil")
    return until if until and timestamp(until)>now else None

def tariff_advance(out,mode,*,previous=None,initial=None,runner=clean_runner,chunk_size=ev.CHUNK_SIZE,now=None):
    require(mode in ("daily","full"),"tariff_schedule_only")
    require(not out.exists(),"new_scheduled_output")
    out.mkdir(parents=True)
    if previous is not None:
        m=hist.validate(previous,chunk_size=chunk_size);baseline=previous/"baseline"
        pending=previous/"pending" if m["pending"] else None
        until=provider_prejoin_cooldown(baseline,now or datetime.now(timezone.utc))
        if until:
            retained=out/"state";shutil.copytree(previous,retained)
            state=hist.validate(retained,chunk_size=chunk_size)
            r={"phase":mode,"status":"deferred","reason":"provider_prejoin_retry_after",
              "resumeNotBeforeUtc":until,"state":state,"publication":False}
            write(out/"result.json",r)
            return r,state
    else:
        require(initial is not None,"signed_initial_required");baseline=initial;pending=None
    r=tariff_step(out/"attempt",baseline,mode,pending=pending,runner=runner,chunk_size=chunk_size)
    state=hist.retain(out/"state",baseline,out/"attempt",r,chunk_size=chunk_size)
    if r["status"]=="complete":shutil.copytree(out/"attempt/collection",out/"collection")
    write(out/"result.json",{"phase":r["mode"],"status":r["status"],"state":state,"publication":False,
        "tariffRefreshScope":"existing_nationally_mapped_locations",
        "providerInventoryScope":"before_irve"})
    return r,state

def status_advance(out,tariff,*,previous=None,runner=clean_runner,chunk_size=ev.CHUNK_SIZE):
    require(not out.exists(),"new_scheduled_output")
    out.mkdir(parents=True)
    if previous is not None:sh.validate(previous)
    t=hist.validate(tariff,chunk_size=chunk_size) if tariff else None
    # Status does not add provider calls while tariff refresh is pending.
    cooldown=provider_prejoin_cooldown(tariff/"baseline",datetime.now(timezone.utc)) if t else None
    if not t or t["pending"] or cooldown:
        state=out/"state"
        if previous is not None:shutil.copytree(previous,state)
        else:
            state.mkdir();write(state/"status-history.json",sh.describe(state))
        reason="provider_prejoin_retry_after" if cooldown else ("tariff_pending" if t else "tariff_not_yet_scheduled")
        result={"status":"deferred","reason":reason,"state":sh.validate(state),"publication":False}
    else:
        m=sh.advance(out/"attempt",tariff/"baseline",previous=previous,runner=runner)
        shutil.copytree(out/"attempt/history",out/"state")
        if m["pending"] is None:shutil.copytree(out/"state/last-good",out/"collection")
        result={"status":"checkpoint" if m["pending"] else "complete","state":m,"publication":False}
    write(out/"result.json",result)
    return result

def previous(current,out,*,statuses=False,get=gh):
    args={"job":STATUS_JOB,"artifact":STATUS_ARTIFACT} if statuses else {}
    selected=hist.latest(current,WORKFLOW,REPO_ID,CUTOFF,get,**args)
    if selected is None:return None
    hist.restore(selected,out,get,validator=sh.validate if statuses else None)
    return out

def optional_previous(current,out):
    try:return previous(current,out,statuses=True),None
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,subprocess.SubprocessError):return None,"optional_status_history_unavailable"

def main():
    p=argparse.ArgumentParser();p.add_argument("--cron",required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule","scheduled_main_only")
    require(not a.out.exists() and a.out.resolve()!=ROOT and ROOT not in a.out.resolve().parents,"new_workdir")
    current=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
    require(hist.identity(current,WORKFLOW,REPO_ID) and current["head_sha"]==os.environ["GITHUB_SHA"],"current_run_provenance")
    mode=request(a.cron);a.out.mkdir(parents=True)
    t=previous(current,a.out/"prior-tariff")
    if mode=="status":
        s=previous(current,a.out/"prior-status",statuses=True)
        status_advance(a.out/"result",t,previous=s)
    else:
        initial=bootstrap(a.out/"initial") if t is None else None
        tariff_advance(a.out/"result",mode,previous=t,initial=initial)
if __name__=="__main__":main()

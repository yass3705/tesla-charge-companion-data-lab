#!/usr/bin/env python3
"""One reviewed, source-scoped recovery of the pre-provider FR failures on 23 December."""
import argparse,json,os,subprocess
from pathlib import Path
from scripts import v9_fixed_core_scheduled as f
from scripts.v9_residual_renewals import belib_advance
from scripts.v9_verified_renewal_inputs import require,fixed_continuation
from scripts.v9_electroverse_cycle_history import all_items
from scripts.v9_global_closure import gh,REPO_ID
from v9_rebuild.orchestrator import read_sources

FAILED_RUN=51332321825
FAILED_HEAD="4e8133a579cc57d456a344230723e9cca354a03d"
RECOVERY_WORKFLOW="fr-fixed-recovery-20261223.yml"
RECOVERY_PATH=".github/workflows/"+RECOVERY_WORKFLOW
TITLE="FR fixed tariffs recovery 20261223"
JOBS={"FR:fixed_tariff_core":158582438039,"FR:fixed_tariff_watch":158582438200,"FR:belib":158582437537}

def current_identity(run):
    return (run.get("head_branch")=="main" and run.get("event")=="workflow_dispatch"
            and run.get("path")==RECOVERY_PATH and run.get("display_title")==TITLE
            and run.get("repository",{}).get("id")==REPO_ID and run.get("run_attempt")==1
            and run.get("status") in {"queued","in_progress"})

def validate_failed(get=gh):
    run=get(f"actions/runs/{FAILED_RUN}")
    require(f.identity(run) and run["id"]==FAILED_RUN and run["head_sha"]==FAILED_HEAD
            and run["status"]=="completed" and run["conclusion"]=="failure","recovery_failed_run_identity")
    jobs=all_items(get,f"actions/runs/{FAILED_RUN}/jobs?per_page=100","jobs")
    arts=all_items(get,f"actions/runs/{FAILED_RUN}/artifacts?per_page=100","artifacts")
    for sid,jid in JOBS.items():
        match=[j for j in jobs if j["name"]==f.job_name(sid)]
        require(len(match)==1,"recovery_failed_job_identity")
        j=match[0]
        require((j["id"],j["run_id"],j["head_sha"],j["status"],j["conclusion"])==
                (jid,FAILED_RUN,FAILED_HEAD,"completed","failure"),"recovery_failed_job_provenance")
        require(not any(a["name"]==f.artifact_name(sid) for a in arts),"recovery_failed_job_already_produced")
        # Previous reviewed logs proved prior_run_identity before the provider.
        # This scheduled job's renewal step failed; no upload succeeded.
        steps=[s for s in j.get("steps",[]) if s["name"]=="Renew from last verified generation"]
        require(len(steps)==1 and steps[0]["conclusion"]=="failure","recovery_failed_step")
    return run

def no_newer_fixed_schedule(previous,get=gh):
    seen=set()
    for page in range(1,21):
        data=get(f"actions/workflows/{f.WORKFLOW}/runs?branch=main&event=schedule&per_page=100&page={page}")
        rows=data["workflow_runs"]
        for run in rows:
            require(run["id"] not in seen,"recovery_history_duplicate")
            seen.add(run["id"])
            if run["id"]==previous["id"]:
                require(run["head_sha"]==FAILED_HEAD,"recovery_schedule_head")
                return
            if run["run_number"]<=previous["run_number"]:
                raise ValueError("recovery_failed_schedule_not_visible")
            if run.get("display_title")==f.TITLE:
                raise ValueError("recovery_newer_fixed_schedule")
        if len(rows)<100:
            break
    raise ValueError("recovery_failed_schedule_not_visible")

def no_other_recovery(current,get=gh):
    listed=get(f"actions/workflows/{RECOVERY_WORKFLOW}/runs?branch=main&event=workflow_dispatch&per_page=100")
    runs=listed["workflow_runs"]
    require(listed["total_count"]==len(runs)==1 and runs[0]["id"]==current["id"]
            and current_identity(runs[0]),"recovery_already_attempted_or_history_incomplete")

def execute(sid,out,*,get=gh):
    require(sid in JOBS,"recovery_source")
    require(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
            and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","recovery_context")
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    require(event.get("inputs",{}).get("failed_schedule")==str(FAILED_RUN),"recovery_reviewed_input")
    current=get("actions/runs/"+os.environ["GITHUB_RUN_ID"])
    require(current_identity(current) and current["head_sha"]==os.environ["GITHUB_SHA"],"recovery_current_identity")
    previous=validate_failed(get)
    no_other_recovery(current,get)
    no_newer_fixed_schedule(previous,get)
    require(not out.exists() and out.resolve()!=f.ROOT and f.ROOT not in out.resolve().parents,"new_workdir")
    spec=next(s for s in read_sources() if s["id"]==sid)
    out.mkdir();parent=out/"parent";collection=out/"collection"
    prior=f.latest(previous,sid,get)
    require(prior is not None,"recovery_requires_verified_parent")
    proof=f.restore(prior,parent,spec,get)
    # Re-check queue after the historical ZIP validation, before any provider I/O.
    no_other_recovery(current,get);no_newer_fixed_schedule(previous,get)
    os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
    if sid=="FR:belib":
        result=belib_advance(collection,parent)
    else:
        row,_=fixed_continuation(collection,spec,f.MOD[sid],parent,subprocess.run)
        result={"source":sid,"status":"ok","artifactSetSha256":row["artifact_set_sha256"]}
    receipt={"source":sid,"recoveryRunId":current["id"],"recoveryHead":current["head_sha"],
             "failedScheduleRunId":FAILED_RUN,"parent":proof,"result":result,"publication":False}
    (out/"renewal-proof.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print(json.dumps({"source":sid,"status":"ok","artifactSetSha256":result["artifactSetSha256"],"publication":False}))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",choices=sorted(JOBS),required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    execute(args.source,args.out)

if __name__=="__main__":main()

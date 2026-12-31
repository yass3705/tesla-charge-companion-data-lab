"""Verify the earlier native attempt before one daily open-data call.
No provider access; only GitHub-native run/artifact provenance. Hold on uncertainty.
"""
import datetime as dt
import email.utils
import json
import os
import pathlib
import subprocess
import tempfile
from de_mobidata_wirelane_collect import utc, require, native_origin, sha
REPO="yass3705/tesla-charge-companion-data-lab"
WORKFLOW="de-mobidata-wirelane-daily.yml"
ARTIFACT="mobidata-wirelane-native-1"

def allowed(receipt, t):
    require(receipt.get("schema")=="tcc/mobidata-wirelane-native-acquisition/v1","unknown_previous_receipt")
    prev=utc(receipt["retrievalEndedAt"])
    require(prev<=t,"future_receipt")
    # Daily snapshot; leave room for small schedule jitter on successful runs.
    if receipt.get("complete") is True:
        return (t-prev).total_seconds()>=23*3600
    # Failed attempt never replaces the previous complete data. A rate/refusal is
    # distinct; unknown, malformed or nontemporary refusals require review.
    reqs=receipt.get("requests") or []
    if not reqs:return False
    last=reqs[-1]
    status=last.get("status")
    if status in (429,500,502,503,504):
        delay=last.get("retryAfter")
        if delay is None: return (t-prev).total_seconds()>=24*3600
        try:
            cutoff=prev+dt.timedelta(seconds=int(delay)) if delay.isascii() and delay.isdigit() else email.utils.parsedate_to_datetime(delay)
            require(cutoff.tzinfo is not None,"retry_after_timezone")
        except Exception:return False
        return t>=cutoff and (t-prev).total_seconds()>=24*3600
    if status is None:
        return (t-prev).total_seconds()>=24*3600
    return False

def gh_json(args):
    p=subprocess.run(["gh","api",*args],check=True,capture_output=True,timeout=35)
    return json.loads(p.stdout)

def check():
    origin=native_origin()
    # The retained local opening proof ended 24 Dec at 10:22:46 UTC.
    # Do not mistake it for a native run or repeat it within the daily cadence.
    require(dt.datetime.now(dt.timezone.utc)>=utc("2026-12-25T10:22:46.524566+00:00"),"opening_snapshot_cooldown")
    runs=gh_json([f"repos/{REPO}/actions/workflows/{WORKFLOW}/runs?branch=main&per_page=50"])
    current=int(origin["GITHUB_RUN_ID"])
    visible=[r for r in runs["workflow_runs"] if r["event"] in ("schedule","workflow_dispatch")]
    require(any(r["id"]==current for r in visible),"current_run_not_visible")
    require(not any(r["id"]!=current and r["status"]!="completed" for r in visible),"another_scheduled_run")
    current_row=next(r for r in visible if r["id"]==current)
    require(current_row["run_attempt"]==1 and current_row["head_sha"]==origin["GITHUB_SHA"],"current_run_identity")
    for run in visible:
        if run["id"]==current:continue
        require(run["run_attempt"]==1 and run["head_branch"]=="main","previous_run_identity")
        require(run["id"]<current,"unexpected_newer_run")
        artifacts=gh_json([f"repos/{REPO}/actions/runs/{run['id']}/artifacts?per_page=100"])
        require(artifacts["total_count"]==len(artifacts["artifacts"]),"artifact_list_incomplete")
        match=[a for a in artifacts["artifacts"] if a["name"]==ARTIFACT and not a["expired"]]
        require(len(match)==1,"previous_native_evidence_unavailable")
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["gh","run","download",str(run["id"]),"--repo",REPO,"--name",ARTIFACT,"--dir",d],
                           check=True,timeout=120,capture_output=True)
            root=pathlib.Path(d)
            p=root/"raw"/"receipt.json"
            if p.exists():
                rec=json.loads(p.read_bytes())
                previous=rec["origin"]
                require(previous["GITHUB_RUN_ID"]==str(run["id"]) and previous["GITHUB_SHA"]==run["head_sha"]
                        and previous["GITHUB_RUN_ATTEMPT"]=="1","receipt_run_binding")
                require(allowed(rec,dt.datetime.now(dt.timezone.utc)),"cooldown_or_refusal")
                return
            hold=json.loads((root/"preflight.json").read_bytes())
            require(hold["runId"]==str(run["id"]) and hold.get("state")=="held","previous_attempt_unknown")
            # No provider call in held preflight. Look back to the last actual attempt.
    require(runs["total_count"]==len(runs["workflow_runs"]),"previous_history_incomplete")

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True,type=pathlib.Path)
    args=parser.parse_args()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    state={"runId":os.environ.get("GITHUB_RUN_ID"),"state":"held"}
    try:
        check()
        state["state"]="allowed"
    finally:
        args.out.write_text(json.dumps(state,indent=2))
    require(state["state"]=="allowed","preflight_held")

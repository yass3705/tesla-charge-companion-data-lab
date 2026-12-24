"""Seed one existing GitHub timer from a verified REVE wait, without supplier calls."""
import os
import time
from datetime import datetime, timedelta, timezone
from reve_cadence_shadow import ACTIVE, WORKFLOW, payload, timestamp, visible_runs, report_for
from reve_chain import advancing, bound_runs, queue_rearm, require_timer, state_now, successor

TIMER_WORKFLOW = 446960601

def title(parent):
    return f"REVE timer after #{parent}"

def complete(path, *, read=None, pause=time.sleep, attempts=3):
    # GitHub's run listing can be briefly inconsistent while runs change state.
    # Only this read is repeated; a listing that stays incomplete is still refused.
    for i in range(attempts):
        value = (read or payload)(path)
        rows = value["workflow_runs"]
        if value["total_count"] == len(rows) and len({r["id"] for r in rows}) == len(rows):
            return rows
        if i+1 < attempts:
            pause(4)
    raise ValueError("REVE queue or history incomplete")

def timers(parent):
    return complete(f"actions/workflows/{TIMER_WORKFLOW}/runs?branch=main&event=workflow_dispatch&created=%3E%3D{parent['created_at']}&per_page=100")

def can_seed(parent):
    for status in sorted(ACTIVE):
        if complete(f"actions/workflows/{TIMER_WORKFLOW}/runs?branch=main&status={status}&per_page=100"):
            return False
    return not any(r.get("display_title") in (title(parent["id"]), "REVE GitHub handoff", None, "")
                   for r in timers(parent))

def first_timer(parent, run_id):
    runs = timers(parent)
    own = [r for r in runs if r["id"] == run_id and r["display_title"] == title(parent["id"])]
    if not own:
        return False
    rank = own[0]["run_number"]
    return not any(r["run_number"] < rank and r.get("display_title") in
                   (title(parent["id"]), "REVE GitHub handoff", None, "") for r in runs)

def exact_collection(parent):
    rows = bound_runs(parent)
    for status in sorted(ACTIVE):
        for run in complete(f"actions/workflows/{WORKFLOW}/runs?branch=main&status={status}&per_page=100"):
            if run.get("display_title") in (None, "", "V9 REVE bounded stream"):
                raise ValueError("REVE collection appeared or is not identifiable")
            if run.get("display_title") != "V9 scheduled collections":
                # Named non-REVE workflows are already checked by bound_runs.
                continue
            response = payload(f"actions/runs/{run['id']}/jobs?per_page=100")
            jobs = response["jobs"]
            actual = [j for j in jobs if j["name"] == "reve"]
            if response["total_count"] != len(jobs) or len(actual) != 1 or (
                actual[0]["status"],actual[0]["conclusion"]) != ("completed","skipped"):
                raise ValueError("Generic collection cannot be excluded from REVE")
    return rows

def seed_wait(state, *, now=lambda: datetime.now(timezone.utc), exact_parent=exact_collection,
              current_state=state_now, history_ok=can_seed, ensure_timer=require_timer,
              advanced_from=successor, report=report_for, seed=queue_rearm):
    parent = state.get("run")
    if state.get("decision") != "wait" or not advancing(state, parent):
        return "not_waiting_for_verified_parent"
    if timestamp(state["eligibleAt"]) > now() + timedelta(minutes=62):
        return "provider_wait_exceeds_timer"
    rows = exact_parent(parent)
    if not rows or rows[0]["id"] != parent:
        return "parent_changed"
    rec, _ = report(rows[0])
    prior = rec.get("parentRunId")
    if type(prior) is not int or advanced_from(prior) != parent:
        return "no_verified_page_advance"
    ensure_timer()
    if not history_ok(rows[0]):
        return "timer_already_present"
    # Check again under the controller's existing shared dispatch lock.
    # An ambiguous POST is never retried; the destination admits only its first run.
    if current_state() != state or not exact_parent(parent) or not history_ok(rows[0]):
        return "state_changed"
    seed(parent)
    return "timer_requested"

def admit_this_timer(parent):
    run_id = int(os.environ["GITHUB_RUN_ID"])
    rows = visible_runs()
    return bool(rows and rows[0]["id"] == parent and first_timer(rows[0], run_id))

def arm_after(parent, *, find=successor, observe=state_now, arm=seed_wait, pause=time.sleep, attempts=17):
    # The collector started with GITHUB_TOKEN may not emit a downstream workflow_run.
    # Watch its authenticated checkpoint within this controller's shared lock.
    # The first verified archive took longer than the old ~56s observation window.
    for i in range(attempts):
        child = find(parent)
        if child is not None:
            current = observe()
            if current.get("run") != child or current.get("decision") != "wait":
                return "new_state_not_waiting"
            return arm(current)
        if i+1 < attempts:
            pause(8)
    return "new_checkpoint_not_verified_yet"

"""One dispatch at most per trusted, eligible REVE window. No supplier secret."""
import json
import os
from pathlib import Path
import subprocess
from datetime import datetime, timezone
from reve_cadence_shadow import ACTIVE, REPO, WORKFLOW, decide, report_for, visible_runs

def advance(*, apply, runs=visible_runs, report=report_for,
            now=lambda: datetime.now(timezone.utc), dispatch=None):
    if apply and dispatch is None:
        raise ValueError("A dispatcher is required in live mode")
    state = decide(runs(), now(), report)
    if state["decision"] != "eligible":
        return state
    if not apply:
        return dict(state, dispatched=False)
    # Refresh after ZIP and quota verification. A new relevant execution invalidates the decision.
    current = runs()
    if not current or current[0]["id"] != state["run"] or any(r["status"] in ACTIVE for r in current):
        return dict(state, decision="superseded", dispatched=False)
    # Single request. Timeout/transport ambiguity must not cause a retry in this process.
    dispatch()
    return dict(state, decision="dispatch_accepted", dispatched=True)

def send():
    request = {"ref": "main", "inputs": {"reve_stream": True}}
    subprocess.run(["gh", "api", "--method", "POST", f"repos/{REPO}/actions/workflows/{WORKFLOW}/dispatches", "--input", "-"],
                   input=json.dumps(request), text=True, check=True,
                   stdout=subprocess.DEVNULL, timeout=20)

def allowed_context(environ, event=None):
    if (environ.get("GITHUB_REPOSITORY"), environ.get("GITHUB_REF"),
        environ.get("GITHUB_RUN_ATTEMPT")) != (REPO, "refs/heads/main", "1"):
        return False
    origin = environ.get("GITHUB_EVENT_NAME")
    if origin == "schedule":
        return True
    if origin == "workflow_dispatch":  # the hourly timer of this repository, never a person
        return environ.get("GITHUB_ACTOR_ID") == "41898282"
    if origin == "push":
        return isinstance(event, dict) and (event.get("repository") or {}).get("id") == 1339783323 and (
            event.get("ref"), event.get("after"), event.get("deleted")
        ) == ("refs/heads/main", environ.get("GITHUB_SHA"), False) and bool(environ.get("GITHUB_SHA"))
    if origin != "workflow_run" or not isinstance(event, dict):
        return False
    parent = event.get("workflow_run") or {}
    return (
        (event.get("action") == "in_progress" and parent.get("event") == "schedule" or
         event.get("action") == "completed" and parent.get("event") in {"schedule", "workflow_dispatch"} and
         parent.get("display_title") == "V9 REVE bounded stream" and parent.get("conclusion") == "success")
        and (event.get("repository") or {}).get("id") == 1339783323
        and parent.get("workflow_id") == WORKFLOW
        and parent.get("head_branch") == "main"
        and parent.get("run_attempt") == 1
        and (parent.get("repository") or {}).get("id") == 1339783323
        and (parent.get("head_repository") or {}).get("id") == 1339783323
    )

if __name__ == '__main__':
    live = os.environ.get("REVE_DISPATCH_MODE") == "auto"
    if live:
        event = (json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
                 if os.environ.get("GITHUB_EVENT_NAME") in {"workflow_run", "push"} else None)
        if not allowed_context(os.environ, event):
            raise SystemExit("REVE dispatch refuses this execution context")
    bootstrap = live and os.getenv("GITHUB_EVENT_NAME") == "push"
    if bootstrap:
        from reve_wait_seed import can_seed, exact_collection
        history = visible_runs()
        parent = history[0]["id"]
        # The installation event cannot launch alongside an existing timer.
        if not can_seed(history[0]):
            print(json.dumps({"decision": "timer_already_present"}))
            raise SystemExit(0)
        output = advance(apply=True, runs=lambda: exact_collection(parent), dispatch=send)
    else:
        output = advance(apply=live, dispatch=send)
    if live and os.getenv("REVE_ARM_FROM_WAIT") == "true":
        if output["decision"] == "wait":
            from reve_wait_seed import seed_wait
            output["timer"] = seed_wait(output)
        if output["decision"] == "dispatch_accepted":
            from reve_wait_seed import arm_after
            print(json.dumps(output, sort_keys=True), flush=True)
            print(json.dumps({"decision": "follow_accepted_dispatch", "timer": arm_after(output["run"])}))
            raise SystemExit(0)
    print(json.dumps(output, sort_keys=True))

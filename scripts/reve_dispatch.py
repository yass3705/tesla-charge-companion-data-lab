"""One dispatch at most per trusted, eligible REVE window. No supplier secret."""
import json
import os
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

if __name__ == '__main__':
    live = os.environ.get("REVE_DISPATCH_MODE") == "auto"
    if live and (os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_REF"),
                 os.environ.get("GITHUB_EVENT_NAME"), os.environ.get("GITHUB_RUN_ATTEMPT")) != (REPO, "refs/heads/main", "schedule", "1"):
        raise SystemExit("REVE dispatch refuses this execution context")
    output = advance(apply=live, dispatch=send)
    print(json.dumps(output, sort_keys=True))

"""GitHub-owned REVE handoff: only a verified advancing parent may arm a timer."""
import json
import os
from pathlib import Path
from datetime import datetime, timezone
from reve_cadence_shadow import REPO, WORKFLOW, TITLE, decide, payload, report_for, visible_runs
from reve_dispatch import advance, send

REPO_ID = 1339783323
ENVIRONMENT = "reve-cadence-delay"

def parent_id(event):
    run = event.get("workflow_run") or {}
    if (
        event.get("action") != "completed"
        or (event.get("repository") or {}).get("id") != REPO_ID
        or (run.get("repository") or {}).get("id") != REPO_ID
        or (run.get("head_repository") or {}).get("id") != REPO_ID
        or run.get("workflow_id") != WORKFLOW
        or run.get("head_branch") != "main"
        or run.get("display_title") != TITLE
        or run.get("event") not in {"schedule", "workflow_dispatch"}
        or run.get("run_attempt") != 1
        or run.get("conclusion") != "success"
        or type(run.get("id")) is not int
    ):
        return None
    return run["id"]

def valid_timer(environment):
    rules = (environment or {}).get("protection_rules") or []
    return (len(rules) == 1 and rules[0].get("type") == "wait_timer"
            and rules[0].get("wait_timer") == 62)

def advancing(state, parent):
    return (type(parent) is int and parent > 0 and state.get("run") == parent
            and state.get("decision") in {"wait", "eligible"}
            and state.get("state") == "partial"
            and type(state.get("requestsSucceeded")) is int
            and state["requestsSucceeded"] > 0)

def state_now():
    return decide(visible_runs(), datetime.now(timezone.utc), report_for)

def bound_runs(parent):
    # Inspect all five upstream queues; unrelated scheduled collectors have separate locks.
    for status in ("requested", "waiting", "pending", "queued", "in_progress"):
        q = payload(f"actions/workflows/{WORKFLOW}/runs?branch=main&status={status}&per_page=100")
        if (q["total_count"] != len(q["workflow_runs"]) or
                any(r.get("display_title") in (None, "", TITLE) for r in q["workflow_runs"])):
            raise ValueError("Collection queue busy or incomplete")
    runs = visible_runs()
    if not runs or runs[0]["id"] != parent:
        raise ValueError("REVE parent has been superseded")
    return runs

def seed_parent(actor_id, event):
    value = (event.get("inputs") or {}).get("expected_parent")
    if (str(actor_id) == "302232195" and
            (event.get("repository") or {}).get("id") == REPO_ID
            and isinstance(value, str) and value.isascii() and value.isdecimal()
            and 1 <= len(value) <= 16 and int(value) > 0):
        return int(value)
    return None

def live_parent():
    if (os.getenv("GITHUB_REPOSITORY"), os.getenv("GITHUB_REF"),
        os.getenv("GITHUB_RUN_ATTEMPT")) != (REPO, "refs/heads/main", "1"):
        raise ValueError("Unexpected workflow context")
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    match os.getenv("GITHUB_EVENT_NAME"):
        case "workflow_run":
            return parent_id(event)
        case "workflow_dispatch":
            return seed_parent(os.getenv("GITHUB_ACTOR_ID"), event)
        case _:
            raise ValueError("Unexpected workflow event")

def require_timer():
    if not valid_timer(payload(f"environments/{ENVIRONMENT}")):
        raise ValueError("REVE environment must have an exact 62-minute wait timer")

def main(mode):
    state = state_now()
    if mode == "observe":
        require_timer()
        print("Verified GitHub environment wait timer: 62 minutes")
        print(json.dumps(state, sort_keys=True))
        return
    parent = live_parent()
    if not advancing(state, parent):
        print(json.dumps({"decision": "no_handoff", "reason": state["decision"]}))
        return
    if mode == "arm":
        require_timer()
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("armed=true", file=out)
        print(json.dumps({"decision": "armed", "parent": parent,
                          "eligibleAt": state["eligibleAt"]}))
        return
    if mode == "dispatch":
        # A longer supplier cool-down is not a reason to run early.
        require_timer()
        result = advance(apply=True, runs=lambda: bound_runs(parent), dispatch=send)
        print(json.dumps(result, sort_keys=True))
        if result["decision"] not in {"dispatch_accepted", "active", "superseded"}:
            print(f"::warning::REVE handoff did not dispatch: {result['decision']}")
        return
    raise ValueError("Unknown mode")

if __name__ == "__main__":
    import sys
    main(sys.argv[1])

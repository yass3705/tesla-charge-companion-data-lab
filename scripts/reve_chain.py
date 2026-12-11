"""GitHub-owned REVE handoff: only a verified advancing parent may arm a timer."""
import json
import os
import subprocess
import time
from pathlib import Path
from datetime import datetime, timezone
from reve_cadence_shadow import ACTIVE, REPO, WORKFLOW, TITLE, decide, payload, report_for, visible_runs
from reve_dispatch import advance, send

REPO_ID = 1339783323
ENVIRONMENT = "reve-cadence-delay"
CHAIN = "reve-durable-chain.yml"
BOT_ID = "41898282"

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

def exact_quota_noop(head, parent, *, runs=visible_runs, report=report_for):
    """Prove a single scheduled successor updated only receipt time, not collection."""
    history = runs()
    if (len(history) < 2 or history[0]["id"] != head or history[1]["id"] != parent
            or any(r["status"] in ACTIVE for r in history)):
        return False
    latest, previous = history[:2]
    if ((latest["event"], latest["status"], latest["conclusion"]) !=
            ("schedule", "completed", "success")
            or (previous["status"], previous["conclusion"]) != ("completed", "success")):
        return False
    receipt, log = report(latest)
    prior, plog = report(previous)
    if not (receipt["state"] == prior["state"] == "partial"
            and receipt.get("parentRunId") == parent
            and receipt.get("parentGeneration") == prior["generation"]
            and type(plog["requestsSucceeded"]) is int and plog["requestsSucceeded"] > 0
            and type(log["requestsAttempted"]) is int and log["requestsAttempted"] == 0
            and type(log["requestsSucceeded"]) is int and log["requestsSucceeded"] == 0
            and log["requests"] == [] and log["plan"] == []
            and log["note"] == "Waiting for REVE Retry-After or hourly quota"):
        return False
    expected = {k:v for k,v in plog["stateAfter"].items() if k != "updatedAt"}
    observed = {k:v for k,v in log["stateAfter"].items() if k != "updatedAt"}
    return expected == observed and observed["complete"] is False


def timer_state(parent, *, observe=None, probe=exact_quota_noop, sleep=time.sleep, polls=8):
    """Give a briefly active native job time to seal an unchanged receipt."""
    if observe is None:
        observe = state_now
    for attempt in range(polls):
        state = observe()
        if state["decision"] != "active":
            head = state.get("run")
            if advancing(state, parent):
                return state, parent
            if (state["decision"] in {"wait", "eligible"} and state.get("state") == "partial"
                    and type(head) is int and type(parent) is int and head != parent
                    and state.get("requestsSucceeded") == 0 and probe(head, parent)):
                return state, head
            return state, None
        if attempt + 1 < polls:
            sleep(8)
    return state, None


def state_now():
    return decide(visible_runs(), datetime.now(timezone.utc), report_for)

class SupersededParent(ValueError):
    pass

class CollectionQueueUnavailable(ValueError):
    pass

def bound_runs(parent):
    # Inspect all five upstream queues; unrelated scheduled collectors have separate locks.
    for status in ("requested", "waiting", "pending", "queued", "in_progress"):
        q = payload(f"actions/workflows/{WORKFLOW}/runs?branch=main&status={status}&per_page=100")
        if (q["total_count"] != len(q["workflow_runs"]) or
                any(r.get("display_title") in (None, "", TITLE) for r in q["workflow_runs"])):
            raise CollectionQueueUnavailable(f"Collection queue busy or incomplete: {status}")
    runs = visible_runs()
    if not runs or runs[0]["id"] != parent:
        raise SupersededParent("REVE parent has been superseded")
    return runs

def seed_parent(actor_id, event):
    value = (event.get("inputs") or {}).get("expected_parent")
    if (str(actor_id) in {"302232195", BOT_ID} and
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
    if os.getenv("GITHUB_EVENT_NAME") != "workflow_dispatch":
        raise ValueError("Unexpected workflow event")
    return seed_parent(os.getenv("GITHUB_ACTOR_ID"), event)

def queue_rearm(parent):
    request = {"ref": "main", "inputs": {"expected_parent": str(parent)}}
    subprocess.run(["gh", "api", "--method", "POST",
                    f"repos/{REPO}/actions/workflows/{CHAIN}/dispatches", "--input", "-"],
                   input=json.dumps(request), text=True, check=True,
                   stdout=subprocess.DEVNULL, timeout=20)

def successor(parent, *, runs=visible_runs, report=report_for):
    history = runs()
    if any(r["status"] in ACTIVE for r in history):
        return None
    if not history or history[0]["id"] == parent:
        return None
    after = history[0]
    prior = next((r for r in history if r["id"] == parent), None)
    if prior is None or after["status"] != "completed" or after["conclusion"] != "success":
        return None
    receipt, log = report(after)
    before, old_log = report(prior)
    if not (receipt["state"] == "partial" and log["requestsSucceeded"] > 0 and
            receipt.get("parentRunId") == parent and
            receipt.get("parentGeneration") == before["generation"]):
        return None
    newer = log["stateAfter"]
    older = old_log["stateAfter"]
    keys = ("tariffPagesCollected", "statusPagesCollected")
    before_pages = [set(older[key]) for key in keys]
    after_pages = [set(newer[key]) for key in keys]
    return (after["id"] if newer["complete"] is False
            and all(a <= b for a, b in zip(before_pages, after_pages))
            and any(a < b for a, b in zip(before_pages, after_pages)) else None)

def rearm_after(parent, *, polls=1, find=successor, sleep=time.sleep, rearm=queue_rearm):
    for attempt in range(polls):
        child = find(parent)
        if child is not None:
            rearm(child)  # Only one request; transport ambiguity never triggers a retry.
            return {"decision": "rearm_accepted", "parent": parent, "child": child}
        if attempt + 1 < polls:
            sleep(8)
    return {"decision": "rearm_unverified", "parent": parent}

def handoff(parent, *, polls=6, run=advance, queue=bound_runs, dispatch=send,
            follow=rearm_after, emit=print, sleep=time.sleep):
    # A queue ambiguity is a read-only retry; an ambiguous dispatch is never retried.
    for attempt in range(polls):
        try:
            result = run(apply=True, runs=lambda: queue(parent), dispatch=dispatch)
        except SupersededParent:
            return follow(parent, polls=12)
        except CollectionQueueUnavailable as exc:
            emit(json.dumps({"decision": "queue_retry", "attempt": attempt + 1,
                             "parent": parent, "reason": str(exc)}))
            if attempt + 1 < polls:
                sleep(8)
            continue
        emit(json.dumps(result, sort_keys=True))
        if result["decision"] in {"dispatch_accepted", "superseded", "active"}:
            return follow(parent, polls=12)
        return result
    return follow(parent, polls=8)


def require_timer():
    if not valid_timer(payload(f"environments/{ENVIRONMENT}")):
        raise ValueError("REVE environment must have an exact 62-minute wait timer")

def main(mode):
    if mode == "observe":
        state = state_now()
        require_timer()
        print("Verified GitHub environment wait timer: 62 minutes")
        print(json.dumps(state, sort_keys=True))
        return
    parent = live_parent()
    state, effective = timer_state(parent)
    if mode == "dispatch" and effective is None and type(parent) is int and state.get("run") != parent:
        require_timer()
        print(json.dumps(rearm_after(parent, polls=12), sort_keys=True))
        return
    if effective is None:
        print(json.dumps({"decision": "no_handoff", "reason": state["decision"]}))
        return
    if mode == "arm":
        require_timer()
        from reve_wait_seed import admit_this_timer
        if not admit_this_timer(parent):
            print(json.dumps({"decision": "no_handoff", "reason": "duplicate_or_unverified_timer"}))
            return
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("armed=true", file=out)
        print(json.dumps({"decision": "armed", "parent": parent,
                          "checkpoint": effective, "eligibleAt": state["eligibleAt"]}))
        return
    if mode == "dispatch":
        # A longer supplier cool-down is not a reason to run early.
        require_timer()
        result = handoff(effective)
        print(json.dumps(result, sort_keys=True))
        if result["decision"] not in {"rearm_accepted", "wait"}:
            print(f"::warning::REVE handoff did not rearm: {result['decision']}")
        return
    raise ValueError("Unknown mode")

if __name__ == "__main__":
    import sys
    main(sys.argv[1])

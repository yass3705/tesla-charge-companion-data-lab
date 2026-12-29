"""GitHub-owned REVE handoff: only a verified advancing parent may arm a timer."""
import json
import os
import subprocess
import time
from pathlib import Path
from datetime import datetime, timezone
from reve_cadence_shadow import ACTIVE, REPO, WORKFLOW, TITLE, decide, payload, report_for, visible_runs, reve_job_succeeded, inherited_wait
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

def successor(parent, *, runs=visible_runs, report=report_for, job_ok=reve_job_succeeded):
    history = runs()
    if any(r["status"] in ACTIVE for r in history):
        return None
    if not history or history[0]["id"] == parent:
        return None
    after = history[0]
    prior = next((r for r in history if r["id"] == parent), None)
    if prior is None or after["status"] != "completed" or not job_ok(after):
        return None
    receipt, log = report(after)
    before, old_log = report(prior)
    # A reading that found the quota closed may stand between the two: it called nothing and hands the
    # same pages on. Each one is proved, or the child is refused.
    link = receipt
    for i, row in enumerate(history[1:], 1):
        if link.get("parentRunId") == parent:
            break
        if row["id"] != link.get("parentRunId") or row["status"] != "completed" or not job_ok(row):
            return None
        middle, middle_log = report(row)
        if link.get("parentGeneration") != middle["generation"] or not inherited_wait(history[i:], middle, middle_log, report, job_ok):
            return None
        link = middle
    if not (receipt["state"] == "partial" and log["requestsSucceeded"] > 0 and
            link.get("parentRunId") == parent and
            link.get("parentGeneration") == before["generation"]):
        return None
    newer = log["stateAfter"]
    older = old_log["stateAfter"]
    keys = ("tariffPagesCollected", "statusPagesCollected")
    # A fresh cycle is a verified forward transition although its pagination
    # restarts. Apply the exception only to an authenticated archive with a
    # new run-scoped cycle ID and an exact old checkpoint parent.
    from reve_cycle_lifecycle import START_PARENT, START_GENERATION
    bootstrap = (parent, before["generation"]) == (START_PARENT, START_GENERATION)
    terminal = before.get("cycleId") is not None and (
        older.get("complete") is True or older.get("reconciliationRequired") is True)
    if (receipt.get("cycleId") == after["id"] and receipt.get("cycleId") != before.get("cycleId")
            and (bootstrap or terminal) and newer.get("complete") is False
            and all(isinstance(newer.get(key), list) and newer[key]
                    and newer[key] == list(range(1, len(newer[key])+1)) for key in keys)
            and log.get("requestsAttempted") == log["requestsSucceeded"]
            == sum(len(newer[key]) for key in keys) <= 5
            and isinstance(log.get("requests"), list)
            and all(isinstance(item, dict) and item.get("status") == 200 and type(item.get("page")) is int
                    and item.get("stream") in {"tariffs", "status"} for item in log["requests"])
            and sorted((item["stream"], item["page"]) for item in log["requests"])
            == sorted((stream, page) for stream, key in zip(("tariffs", "status"), keys) for page in newer[key])):
        return after["id"]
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


def eligible_inherited_wait(parent, *, runs=visible_runs, report=report_for,
                            job_ok=reve_job_succeeded, now=lambda: datetime.now(timezone.utc)):
    """Find an eligible unchanged checkpoint descended from this already armed timer."""
    rows = runs()
    if not rows or any(r["status"] in ACTIVE for r in rows):
        return None
    latest = rows[0]
    if latest["id"] == parent:
        return None
    # Reuse the same verified ZIP receipts in each lineage and cadence check.
    cache = {}
    def get(row):
        if row["id"] not in cache:
            cache[row["id"]] = report(row)
        return cache[row["id"]]
    for i, row in enumerate(rows):
        if row.get("status") != "completed" or not job_ok(row):
            return None
        receipt, log = get(row)
        if row["id"] == parent:
            if i == 0 or receipt.get("state") != "partial" or type(log.get("requestsSucceeded")) is not int or log["requestsSucceeded"] <= 0:
                return None
            decision = decide(rows, now(), get, job_ok=job_ok)
            if (decision.get("decision"), decision.get("run"), decision.get("requestsSucceeded")) == ("eligible", latest["id"], 0):
                return latest["id"]
            return None
        if receipt.get("state") not in {"partial", "quota"} or not inherited_wait(rows[i:], receipt, log, get, job_ok):
            return None
    return None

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
    if mode == "dispatch" and type(parent) is int and state.get("run") != parent:
        require_timer()
        inherited = eligible_inherited_wait(parent)
        result = handoff(inherited) if inherited is not None else rearm_after(parent, polls=12)
        print(json.dumps(result, sort_keys=True))
        return
    if not advancing(state, parent):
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
                          "eligibleAt": state["eligibleAt"]}))
        return
    if mode == "dispatch":
        # A longer supplier cool-down is not a reason to run early.
        require_timer()
        result = handoff(parent)
        print(json.dumps(result, sort_keys=True))
        if result["decision"] not in {"rearm_accepted", "wait"}:
            print(f"::warning::REVE handoff did not rearm: {result['decision']}")
        return
    raise ValueError("Unknown mode")

if __name__ == "__main__":
    import sys
    main(sys.argv[1])

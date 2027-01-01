"""REVE scheduler eligibility; never contacts the supplier."""
import gzip
import hashlib
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.reve_transient_retry import admission
from datetime import datetime, timedelta, timezone

REPO = "yass3705/tesla-charge-companion-data-lab"
WORKFLOW = 425938005
TITLE = "V9 REVE bounded stream"
NAME = "tcc-v9-REVE-generation"
ACTIVE = {"requested", "waiting", "pending", "queued", "in_progress"}


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp without timezone")
    return dt


def visible_runs():
    result = payload(f"actions/workflows/{WORKFLOW}/runs?branch=main&per_page=100")
    runs = [r for r in result["workflow_runs"] if r["display_title"] == TITLE]
    if not runs or any(r["workflow_id"] != WORKFLOW or r["head_branch"] != "main"
                           or r["repository"]["full_name"] != REPO or r["run_attempt"] != 1
                           or r["event"] not in {"schedule", "workflow_dispatch"} for r in runs):
        raise ValueError("REVE workflow history unavailable or unexpected")
    return sorted(runs, key=lambda r:r["run_number"], reverse=True)


def api(path):
    return subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"], timeout=20)


def payload(path):
    return json.loads(api(path))


def report_for(run):
    result = payload(f"actions/runs/{run['id']}/artifacts?per_page=100")
    if result["total_count"] != len(result["artifacts"]):
        raise ValueError("artifact list incomplete")
    items = [a for a in result["artifacts"] if a["name"] == NAME]
    if len(items) != 1 or items[0]["expired"]:
        raise ValueError("latest checkpoint absent or expired")
    a = items[0]
    parent = a["workflow_run"]
    if (parent["id"], parent["head_sha"], parent["head_branch"]) != (run["id"], run["head_sha"], "main"):
        raise ValueError("artifact origin differs")
    content = api(f"actions/artifacts/{a['id']}/zip")
    return validate_zip(content, a["size_in_bytes"], a["digest"], run)


def validate_zip(content, size, digest, run):
    if len(content) != size or digest != "sha256:" + hashlib.sha256(content).hexdigest():
        raise ValueError("checkpoint ZIP integrity")
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        if len(z.namelist()) != len(set(z.namelist())) or z.testzip() is not None:
            raise ValueError("checkpoint ZIP duplicate or CRC")
        rec = json.loads(z.read("receipt.json"))
        pointer = json.loads(z.read("current.json"))
        gen = pointer["generation"]
        if not re.fullmatch(r"[a-f0-9]{64}", gen):
            raise ValueError("invalid generation")
        if (rec["runId"], rec["head"], rec["generation"], rec["source"], rec["published"]) != (run["id"], run["head_sha"], gen, "ES:reve_stream", False):
            raise ValueError("checkpoint receipt mismatch")
        if hashlib.sha256(json.dumps(pointer["sha256"], sort_keys=True).encode()).hexdigest() != gen:
            raise ValueError("generation manifest mismatch")
        for f, sha in pointer["sha256"].items():
            if "/" in f or "\\" in f or f in {"", ".", ".."} or hashlib.sha256(z.read(f"generations/{gen}/{f}")).hexdigest() != sha:
                raise ValueError("checkpoint inner digest mismatch")
        name = "tariff_status_stream_last_run.json"
        if name not in pointer["sha256"]:
            raise ValueError("checkpoint report absent")
        report = json.loads(z.read(f"generations/{gen}/{name}"))
        stores = ("reve_connector_tariffs_raw.json.gz", "reve_operational_status_raw.json.gz")
        report["_verifiedStoreDigests"] = {n: hashlib.sha256(gzip.decompress(z.read(f"generations/{gen}/{n}"))).hexdigest()
                                            for n in stores if n in pointer["sha256"]}
    return rec, report


def reve_job_succeeded(run, get=payload):
    """Recognize the sole reviewed sibling failure without trusting overall green/red."""
    if run.get("conclusion") == "success":
        return True
    if (run.get("conclusion"), run.get("status"), run.get("event"), run.get("display_title"),
            run.get("head_branch"), run.get("workflow_id"), run.get("run_attempt"),
            (run.get("repository") or {}).get("id")) != (
            "failure", "completed", "schedule", TITLE, "main", WORKFLOW, 1, 1339783323):
        return False
    listing = get(f"actions/runs/{run['id']}/attempts/1/jobs?per_page=100")
    jobs = listing["jobs"]
    if (listing["total_count"] != len(jobs) or len({j["id"] for j in jobs}) != len(jobs)
            or any(j.get("status") != "completed" for j in jobs)
            or sorted(j.get("name") for j in jobs if j.get("conclusion") == "failure")
                != ["prepare-import-inputs"]):
        return False
    reve = [j for j in jobs if j.get("name") == "reve"]
    if len(reve) != 1 or reve[0].get("conclusion") != "success":
        return False
    steps = reve[0].get("steps", [])
    required = ("Install and test the pinned REVE diagnostic", "Advance only verified REVE pages",
                "Preserve verified generation for resumption")
    return all([(s.get("status"), s.get("conclusion")) for s in steps if s.get("name") == name]
               == [("completed", "success")] for name in required)


def inherited_wait(runs, receipt, report, get_report, job_ok):
    """Prove that a zero-call receipt is only a continuation of its parent."""
    if (report.get("mode") != "collect"
            or report.get("note") != "Waiting for REVE Retry-After or hourly quota"
            or report.get("requests") != [] or report.get("requestsAttempted") != 0
            or report.get("requestsSucceeded") != 0 or report.get("stoppedAfterError")):
        return False
    if len(runs) < 2:
        return False
    previous = runs[1]
    if previous.get("id") != receipt.get("parentRunId") or not job_ok(previous):
        return False
    old_receipt, old_report = get_report(previous)
    if (receipt.get("parentGeneration") != old_receipt.get("generation")
            or type(receipt.get("cycleId")) is not int or receipt["cycleId"] != old_receipt.get("cycleId")
            or old_receipt.get("state") not in {"partial", "quota"}):
        return False
    current_store = report.get("_verifiedStoreDigests", {})
    if len(current_store) != 2 or current_store != old_report.get("_verifiedStoreDigests"):
        return False
    state = report["stateAfter"]
    older = old_report["stateAfter"]
    return {k:v for k,v in state.items() if k != "updatedAt"} == {
        k:v for k,v in older.items() if k != "updatedAt"
    }


def cause(receipt, report):
    """What stopped the collection, for a person to read: numbers and our own words only, never an answer's text."""
    last = (report.get("requests") or [{}])[-1]
    error = last.get("error")
    kind = {k: error[k] for k in ("transportExitCode", "type") if k in error} if isinstance(error, dict) else str(error or "")[:80]
    return {"retryOf":receipt.get("retryOf"), "retries":receipt.get("retries"), "attempted":report.get("requestsAttempted"),
            "succeeded":report.get("requestsSucceeded"), "stream":last.get("stream"), "page":last.get("page"),
            "status":last.get("status"), "error":kind, "generatedAt":report.get("generatedAt")}


def decide(runs, now, get_report, *, job_ok=reve_job_succeeded):
    if now >= datetime(2027, 9, 3, tzinfo=timezone.utc) - timedelta(minutes=20):
        return {"decision":"provider_key_window_ended"}
    if not runs:
        raise ValueError("no prior REVE checkpoint")
    if any(r["status"] in ACTIVE for r in runs):
        return {"decision":"active"}
    r = runs[0]
    if r["status"] != "completed":
        raise ValueError("latest run status unknown")
    rec, rel = get_report(r)
    from reve_cycle_lifecycle import decision as cycle_decision
    phase = cycle_decision(rec, r, rel.get("stateAfter") or {}, now)
    if phase == "restart":
        return {"decision":"eligible", "run":r["id"]}
    # The verified archive still has the old cursor when a pre-fix worker
    # rejected an empty page. Recognize this narrow, proved contraction.
    state = rel.get("stateAfter") or {}
    if (job_ok(r) and rec["state"] == "partial"
            and state.get("complete") is False
            and state.get("reconciliationRequired") is True):
        return {"decision":"coverage_reconciliation_required", "run":r["id"]}
    if rec["state"] == "supplier_error" and r["conclusion"] == "failure":
        requests = rel.get("requests") or []
        if rel.get("requestsAttempted") == 1 and len(requests) == 1:
            request = requests[0]
            headers = request.get("headers") or {}
            page = request.get("page")
            if (request.get("stream") == "status" and request.get("status") == 200
                    and request.get("error") == "empty page before known end"
                    and type(page) is int and page > 1
                    and state.get("nextStatusPage") == state.get("statusTotalPages") == page
                    and state.get("statusPagesCollected") == list(range(1, page))
                    and str(headers.get("total-pages")) == str(page - 1)
                    and str(headers.get("total-count","")).isdigit()
                    and (int(headers["total-count"]) + 99) // 100 == page - 1):
                return {"decision":"coverage_reconciliation_required", "run":r["id"]}
    if rec["state"] == "supplier_error":
        known = {row["id"]: row for row in runs}
        try:
            decision, origin = admission(r, rec, lambda number: (known[number], *get_report(known[number])), now)
        except KeyError:
            return {"decision":"blocked", "run":r["id"], "cause":"an earlier run or its receipt is missing"}
        if decision.kind == "blocked":
            return {"decision":"blocked", "run":r["id"], "cause":cause(rec, rel)}
        # "eligible" starts one reading, whose worker checks the same proofs again before it asks.
        return {"decision": "eligible" if decision.kind == "retry" else "wait_transient_retry",
                "run": r["id"], "retryOf": origin["run"], "retries": origin["retries"], "eligibleAt": decision.retry_at.isoformat(),
                "failedStream": decision.cursor[0], "failedPage": decision.cursor[1]}
    if not job_ok(r):
        return {"decision":"blocked", "run":r["id"]}
    state = rel["stateAfter"]
    if rec["state"] in {"complete","already_complete"} and state["complete"] is True:
        return {"decision":"complete_requires_new_cycle", "run":r["id"]}
    if rec["state"] not in {"partial","quota"} or state["complete"] is not False:
        raise ValueError("unknown checkpoint state")
    quota = state["quotaUntil"]
    if not quota:
        raise ValueError("expected hourly quota not reported")
    until = max(timestamp(quota), timestamp(state["cooldownUntil"]) if state.get("cooldownUntil") else timestamp(quota))
    if rel.get("requestsAttempted") == 0:
        if not inherited_wait(runs, rec, rel, get_report, job_ok):
            return {"decision":"blocked", "run":r["id"]}
    else:
        until = max(until, timestamp(r["created_at"]) + timedelta(hours=1))
    return {"decision":"eligible" if now>=until else "wait", "eligibleAt":until.isoformat(), "run":r["id"],
            "tariffPages":len(state["tariffPagesCollected"]),"statusPages":len(state["statusPagesCollected"]),
            "requestsSucceeded":rel["requestsSucceeded"],"state":rec["state"]}


if __name__ == "__main__":
    try:
        print(json.dumps(decide(visible_runs(), datetime.now(timezone.utc), report_for), sort_keys=True))
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, zipfile.BadZipFile):
        print('REVE: cannot establish a trusted scheduling decision', file=sys.stderr)
        sys.exit(1)

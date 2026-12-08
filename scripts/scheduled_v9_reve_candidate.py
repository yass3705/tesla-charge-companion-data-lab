"""Advance the archived REVE cursor once and retain a verified, isolated generation."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from v9_rebuild.orchestrator import artifact_digest, read_sources, run_batch, safe_relative
from v9_rebuild.reve_stream import DATA, FILES, save_checkpoint, seed_archived_checkpoint, validate_checkpoint

from scripts.reve_rollover import eligible_for_promotion, prepare_rollover
from scripts.reve_transient_retry import plan as plan_retry

REPO = "yass3705/tesla-charge-companion-data-lab"
WORKFLOW = 425938005
TITLE = "V9 REVE bounded stream"
NAME = "tcc-v9-REVE-generation"
LAST_GOOD = "tcc-v9-REVE-last-complete"
ID = "ES:reve_stream"


def api(path):
    return subprocess.check_output(["gh", "api", f"repos/{REPO}/" + path])


def read(path):
    return json.loads(path.read_bytes())


def previous_run(current, get=api):
    """Never skip a failed or expired generation in favor of older pages."""
    for page in range(1, 11):
        runs = json.loads(get(f"actions/workflows/{WORKFLOW}/runs?branch=main&per_page=100&page={page}"))["workflow_runs"]
        for run in runs:
            if run["run_number"] >= current["run_number"] or run["display_title"] != TITLE:
                continue
            if (run["status"] != "completed" or run["event"] not in {"schedule", "workflow_dispatch"}
                    or run["workflow_id"] != WORKFLOW or run["head_branch"] != "main"
                    or run["repository"]["full_name"] != REPO):
                raise ValueError("Previous REVE execution cannot be trusted")
            return run
        if len(runs) < 100:
            return None
    raise ValueError("REVE history incomplete; refusing to rewind")


def restore(run, checkpoint, get=api, *, name=NAME):
    if name not in {NAME, LAST_GOOD}:
        raise ValueError("Invalid REVE artifact class")
    artifacts = json.loads(get(f"actions/runs/{run['id']}/artifacts?per_page=100"))["artifacts"]
    matches = [a for a in artifacts if a["name"] == name]
    if len(matches) != 1 or matches[0]["expired"]:
        raise ValueError("Previous REVE checkpoint unavailable; refusing to rewind")
    a = matches[0]
    parent = a["workflow_run"]
    if parent["id"] != run["id"] or parent["head_sha"] != run["head_sha"] or parent["head_branch"] != "main":
        raise ValueError("Previous REVE checkpoint origin mismatch")
    raw = get(f"actions/artifacts/{a['id']}/zip")
    if a["digest"] != "sha256:" + hashlib.sha256(raw).hexdigest() or len(raw) != a["size_in_bytes"]:
        raise ValueError("REVE checkpoint ZIP integrity mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or any(stat.S_ISLNK(i.external_attr >> 16) for i in z.infolist()):
            raise ValueError("Invalid REVE checkpoint ZIP")
        receipt = json.loads(z.read("receipt.json"))
        pointer = json.loads(z.read("current.json"))
        generation = pointer["generation"]
        expected = {"current.json", "receipt.json"} | {f"generations/{generation}/{f}" for f in FILES}
        if (set(names) != expected or receipt["runId"] != run["id"] or receipt["head"] != run["head_sha"]
                or receipt["generation"] != generation or receipt["source"] != ID):
            raise ValueError("Previous REVE generation provenance mismatch")
        for name in sorted(expected - {"receipt.json"}):
            target = checkpoint / safe_relative(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(name))
    folder = validate_checkpoint(checkpoint)
    if folder is None or folder.name != generation:
        raise ValueError("REVE state missing")
    if receipt["state"] not in {"partial", "quota", "supplier_error", "complete", "already_complete"}:
        raise ValueError("Unknown previous REVE state")
    return receipt


def mirror(folder, target, current, anchor):
    # Re-seal the complete snapshot in the current GitHub run. The origin fields
    # continue to identify the actual completion; this is not a new renewal.
    save_checkpoint(folder, target)
    (target / "receipt.json").write_text(json.dumps({
        "source": ID, "runId": current["id"], "head": current["head_sha"],
        "state": "complete", "generation": folder.name, "lastComplete": anchor,
        "published": False,
    }, indent=2) + "\n")


def collect(out, *, clock=lambda: datetime.now(timezone.utc)):
    if out.exists() or out.resolve() == ROOT or ROOT in out.resolve().parents:
        raise ValueError("New isolated REVE working directory required")
    current = json.loads(api("actions/runs/" + os.environ["GITHUB_RUN_ID"]))
    if (current["head_sha"] != os.environ["GITHUB_SHA"] or current["workflow_id"] != WORKFLOW
            or current["repository"]["full_name"] != REPO or current["head_branch"] != "main"
            or current["display_title"] != TITLE or current["run_attempt"] != 1):
        raise ValueError("Untrusted REVE execution or duplicate run attempt")
    out.mkdir()
    work = out / "work"
    checkpoint = work / "checkpoints/ES_reve_stream"
    restored = out / "restored-active"
    last_good = out / "last-good-input"
    prior = previous_run(current)
    prior_receipt = restore(prior, restored) if prior else None
    prior_active = seed_archived_checkpoint(restored)
    if prior_active is None:
        raise ValueError("Initial REVE checkpoint unavailable")
    before = read(prior_active / FILES[0])
    anchor = prior_receipt.get("lastComplete") if prior_receipt else None
    if anchor is not None:
        if (not isinstance(anchor, dict) or set(anchor) != {"runId", "generation"}
                or type(anchor["runId"]) is not int or anchor["runId"] > prior["id"]):
            raise ValueError("Malformed REVE completion anchor")
        old = restore(prior, last_good, name=LAST_GOOD)
        folder = eligible_for_promotion(last_good)
        if old.get("lastComplete") != anchor or folder.name != anchor["generation"]:
            raise ValueError("REVE last-complete anchor mismatch")
    elif before["complete"]:
        if not prior:
            raise ValueError("Unattributed complete REVE generation")
        eligible_for_promotion(restored)
        save_checkpoint(prior_active, last_good)
        anchor = {"runId": prior["id"], "generation": prior_active.name}
    os.environ.pop("GH_TOKEN", None)
    retry_of = prior_receipt.get("retryOf") if prior_receipt else None
    if retry_of is not None and (type(retry_of) is not int or not 0 < retry_of < prior["id"]):
        raise ValueError("Invalid REVE bounded retry marker")
    prior_error = prior_receipt is not None and prior_receipt["state"] == "supplier_error"
    retry = (plan_retry(prior_receipt, read(prior_active / FILES[3]), prior, clock())
             if prior_error and prior_receipt.get("retryPolicy") == "one_transient_v1" else None)
    if retry is not None and retry.kind == "wait":
        raise RuntimeError("REVE retry not eligible; original verified checkpoint remains authoritative")
    if prior_error and (retry is None or retry.kind != "retry"):
        state_folder, status = prior_active, "supplier_error"
        retry_capable = False
    else:
        if prior_error:
            retry_of = prior["id"]
        retry_capable = False
        if not before["complete"]:
            save_checkpoint(prior_active, checkpoint)
            start = validate_checkpoint(checkpoint)
        else:
            if not anchor or anchor["generation"] != prior_active.name:
                raise ValueError("Complete active state disagrees with last-good anchor")
            start = prepare_rollover(last_good, checkpoint, clock())
        if start is None:
            state_folder, status = prior_active, "already_complete"
        else:
            initial = read(start / FILES[0])
            now = clock()
            waits = [datetime.fromisoformat(initial[k].replace("Z", "+00:00"))
                     for k in ("quotaUntil", "cooldownUntil") if initial.get(k)]
            if waits and max(waits) > now:
                state_folder, status = start, "quota"
            else:
                spec = next(s for s in read_sources() if s["id"] == ID)
                batch = run_batch([spec], work, attempts=1, workers=1)
                if batch["status"] == "complete":
                    row = batch["sources"][0]
                    state = work.joinpath(*safe_relative(row["artifact"]).parts[:3])
                    if artifact_digest(state) != (row["artifact_set_sha256"], row["files"]):
                        raise ValueError("Complete REVE object integrity mismatch")
                    save_checkpoint(state / DATA, checkpoint)
                state_folder = validate_checkpoint(checkpoint)
                if not state_folder or state_folder.name == start.name:
                    raise ValueError("No new verified generation after requested collector execution")
                report = read(state_folder / FILES[3])
                if retry is not None and retry.kind == "retry":
                    stream, page = retry.cursor
                    attempts = [item["page"] for item in report["requests"] if item["stream"] == stream]
                    if (attempts and attempts[0] != page or not attempts and
                            (not report.get("stoppedAfterError") or report["requests"][-1]["status"] != 429)):
                        raise ValueError("REVE retry did not attempt the preserved failed cursor")
                if report.get("stoppedAfterError"):
                    status = "quota" if report["requests"][-1]["status"] == 429 else "supplier_error"
                    retry_capable = status == "supplier_error" and retry_of is None
                else:
                    status = "complete" if report["stateAfter"]["complete"] else "partial"
                    if report["requestsSucceeded"] > 0:
                        retry_of = None
                if (status == "complete") != (batch["status"] == "complete"):
                    raise ValueError("Collector and checkpoint completion disagree")
    if status == "complete":
        candidate = eligible_for_promotion(checkpoint)
        if candidate.name != state_folder.name:
            raise ValueError("Promotion candidate differs from the active checkpoint")
        anchor = {"runId": current["id"], "generation": candidate.name}
        mirror(candidate, out / "retained-last-complete", current, anchor)
    elif anchor is not None:
        mirror(eligible_for_promotion(last_good), out / "retained-last-complete", current, anchor)
    target = out / "retained"
    save_checkpoint(state_folder, target)
    (target / "receipt.json").write_text(json.dumps({
        "source": ID, "runId": current["id"], "head": current["head_sha"], "state": status,
        "parentRunId": prior["id"] if prior else None, "parentGeneration": prior_active.name,
        "generation": state_folder.name, "lastComplete": anchor, "published": False,
        **({"retryOf": retry_of} if retry_of is not None else {}),
        **({"retryPolicy": "one_transient_v1"} if retry_capable else {}),
    }, indent=2) + "\n")
    if status == "supplier_error":
        raise RuntimeError("Supplier batch failed; verified generation retained")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    collect(parser.parse_args().out)

#!/usr/bin/env python3
"""Read-only E55C scheduled parent selection; never rewind a valid generation."""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import os
import hashlib
import io
import json
from pathlib import Path
import stat
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.restore_v9_reviewed_seeds import api, restore, REPO, REPO_ID
from v9_rebuild.orchestrator import artifact_digest, safe_relative, validated_dependency
from v9_rebuild.electric55_chain import BASE, FINAL, PRIOR, PROVENANCE, REPORT, digest

WORKFLOW = 425938005
TITLE = "V9 Electric 55 renewal"
JOB = "electric55-renewal"
NAME = "tcc-v9-collection-FR_electric55_chain"
SOURCE = "FR:electric55_chain"
MODULE = "electric55_chain"
FILES = {str(p) for p in (BASE, FINAL, PRIOR, PROVENANCE, REPORT)}
SEED = 15273375355
HISTORY = "2026-11-28"
RETENTION_DAYS = 30
WINDOW_DAYS = 7

def read_api(get, path):
    return json.loads(get(path))

def origin(run):
    return (run.get("workflow_id") == WORKFLOW
            and run.get("head_branch") == "main"
            and run.get("event") == "schedule"
            and run.get("repository", {}).get("id") == REPO_ID
            and run.get("repository", {}).get("full_name") == REPO
            and run.get("head_repository", {}).get("id") == REPO_ID
            and run.get("display_title") == TITLE
            and run.get("run_attempt") == 1
            and isinstance(run.get("head_sha"), str)
            and len(run["head_sha"]) == 40
            and all(c in "0123456789abcdef" for c in run["head_sha"]))

def run_day(run):
    return date.fromisoformat(run["created_at"][:10])

def history_windows(current):
    today = run_day(current)
    first = date.fromisoformat(HISTORY)
    if today < first:
        raise ValueError("Current E55C run predates initial seed")
    earliest = max(first, today - timedelta(days=RETENTION_DAYS))
    stop = today
    while stop >= earliest:
        start = max(earliest, stop - timedelta(days=WINDOW_DAYS - 1))
        yield start, stop
        stop = start - timedelta(days=1)

def window_runs(start, stop, get=api):
    """Retrieve a bounded, complete UTC-date slice below GitHub's 1000 cap."""
    if start > stop or (stop - start).days >= WINDOW_DAYS:
        raise ValueError("Invalid E55C history window")
    rows = []
    seen = set()
    total = None
    for page in range(1, 11):
        data = read_api(get, f"actions/workflows/{WORKFLOW}/runs?branch=main&event=schedule&created={start.isoformat()}..{stop.isoformat()}&per_page=100&page={page}")
        count = data["total_count"]
        if type(count) is not int or count < 0 or count > 1000 or (total is not None and count != total):
            raise ValueError("E55C history changed or exceeds API window")
        total = count
        batch = data["workflow_runs"]
        if len(batch) > 100:
            raise ValueError("Unexpected E55C page size")
        for run in batch:
            if run["id"] in seen or not start <= run_day(run) <= stop:
                raise ValueError("E55C history duplicate or outside requested dates")
            seen.add(run["id"])
            rows.append(run)
        if len(seen) == total:
            return rows
        if len(batch) < 100 or len(seen) > total:
            raise ValueError("Incomplete E55C history")
    raise ValueError("E55C history incomplete; refusing to rewind")

def previous_runs(current, get=api):
    """Search recent retained history, newest first; stop on first valid parent."""
    if not origin(current):
        raise ValueError("Untrusted E55C scheduled run")
    seen = set()
    for index, (start, stop) in enumerate(history_windows(current)):
        rows = window_runs(start, stop, get)
        if index == 0 and not any(run["id"] == current["id"] for run in rows):
            raise ValueError("Current E55C run missing from history")
        candidates = []
        for run in rows:
            if run["id"] in seen:
                raise ValueError("E55C history duplicate between windows")
            seen.add(run["id"])
            if run["run_number"] < current["run_number"] and run["display_title"] == TITLE:
                if not origin(run) or run["status"] != "completed":
                    raise ValueError("Earlier E55C run origin or status invalid")
                candidates.append(run)
        yield from sorted(candidates, key=lambda x: x["run_number"], reverse=True)

def choose_previous(runs, get=api):
    """Skip explicit failed jobs only; an invalid successful ZIP must fail closed."""
    skipped = []
    for run in runs:
        result = read_api(get, f"actions/runs/{run['id']}/jobs?per_page=100")
        if result["total_count"] != len(result["jobs"]):
            raise ValueError("Incomplete E55C job list")
        jobs = [j for j in result["jobs"] if j["name"] == JOB]
        if len(jobs) != 1 or jobs[0]["status"] != "completed":
            raise ValueError("Expected completed E55C job missing")
        job = jobs[0]
        if job.get("run_id") != run["id"] or job.get("head_sha") != run["head_sha"]:
            raise ValueError("E55C job origin mismatch")
        result = read_api(get, f"actions/runs/{run['id']}/artifacts?per_page=100")
        if result["total_count"] != len(result["artifacts"]):
            raise ValueError("Incomplete E55C artifact list")
        matches = [a for a in result["artifacts"] if a["name"] == NAME]
        if job["conclusion"] == "failure" and not matches:
            skipped.append(run["id"])
            continue
        if job["conclusion"] != "success" or len(matches) != 1:
            raise ValueError("E55C prior job or package ambiguous")
        artifact = matches[0]
        if artifact["expired"]:
            raise ValueError("Newest successful E55C artifact expired; refusing to rewind")
        parent = artifact["workflow_run"]
        if (parent["id"] != run["id"] or parent["repository_id"] != REPO_ID
                or parent["head_repository_id"] != REPO_ID
                or parent["head_sha"] != run["head_sha"] or parent["head_branch"] != "main"):
            raise ValueError("E55C artifact origin mismatch")
        return (run, job, artifact), skipped
    return None, skipped

def restore_scheduled(selected, out, get=api):
    run, job, art = selected
    raw = get(f"actions/artifacts/{art['id']}/zip")
    zip_sha = hashlib.sha256(raw).hexdigest()
    if len(raw) != art["size_in_bytes"] or art["digest"] != "sha256:" + zip_sha:
        raise ValueError("E55C ZIP integrity mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        if (len(names) != len(set(names)) or z.testzip() is not None
                or any(stat.S_ISLNK(i.external_attr >> 16) for i in z.infolist())):
            raise ValueError("Invalid E55C ZIP structure")
        manifest = json.loads(z.read("manifest.json"))
        if manifest["schema_version"] != 1 or manifest["status"] != "complete" or len(manifest["sources"]) != 1:
            raise ValueError("E55C package incomplete")
        row = manifest["sources"][0]
        if (row["source"] != SOURCE or row["module"] != MODULE or row["status"] != "ok"
                or len(row["files"]) != len(FILES) or {f["path"] for f in row["files"]} != FILES):
            raise ValueError("E55C manifest source/files invalid")
        set_sha = row["artifact_set_sha256"]
        if len(set_sha) != 64 or any(c not in "0123456789abcdef" for c in set_sha):
            raise ValueError("E55C set SHA invalid")
        prefix = f"objects/FR_electric55_chain/{set_sha}/"
        expected = {"manifest.json"} | {prefix + f for f in FILES}
        if set(names) != expected or row["artifact"] != prefix + str(FINAL):
            raise ValueError("E55C manifest/ZIP entries differ")
        h = hashlib.sha256()
        for f in sorted(row["files"], key=lambda f: f["path"]):
            data = z.read(prefix + f["path"])
            if len(data) != f["bytes"] or hashlib.sha256(data).hexdigest() != f["sha256"]:
                raise ValueError("E55C file integrity mismatch")
            h.update(f["path"].encode() + b"\0" + f["sha256"].encode("ascii") + b"\n")
        if h.hexdigest() != set_sha:
            raise ValueError("E55C set integrity mismatch")
        for name in sorted(expected):
            target = out / safe_relative(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(name))
    state = validated_dependency(out, SOURCE, MODULE)
    if artifact_digest(state) != (set_sha, row["files"]):
        raise ValueError("E55C restored set differs")
    return {"source": SOURCE, "runId": run["id"], "jobId": job["id"],
            "artifactId": art["id"], "artifactZipSha256": zip_sha,
            "artifactSetSha256": set_sha, "finalSha256": digest(state / FINAL),
            "status": "PASS", "supplierRequests": 0}

def restore_latest(current, out, get=api):
    out = out.resolve()
    if out.exists() or out == ROOT or ROOT in out.parents:
        raise ValueError("New isolated E55C dependency directory required")
    selected, skipped = choose_previous(previous_runs(current, get), get)
    if selected:
        receipt = restore_scheduled(selected, out, get)
        receipt["selection"] = "latest_successful_scheduled"
    else:
        if run_day(current) > date.fromisoformat(HISTORY) + timedelta(days=RETENTION_DAYS):
            raise ValueError("No retained E55C success; refusing to rewind to initial seed")
        receipt = restore("e55c", out, get)
        if receipt["artifactId"] != SEED:
            raise ValueError("Unexpected E55C initial seed")
        receipt["selection"] = "reviewed_initial_seed"
        receipt["finalSha256"] = digest(validated_dependency(out, SOURCE, MODULE) / FINAL)
    receipt["skippedFailedRunIds"] = skipped
    return receipt

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    current = read_api(api, f"actions/runs/{args.run_id}")
    if (current["id"] != args.run_id or current["head_sha"] != os.environ.get("GITHUB_SHA")
            or os.environ.get("GITHUB_RUN_ID") != str(args.run_id)
            or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"):
        raise ValueError("E55C current run identity mismatch")
    print(json.dumps(restore_latest(current, args.out), sort_keys=True))

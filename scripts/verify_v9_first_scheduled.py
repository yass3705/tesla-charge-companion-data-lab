"""Read-only receipt for the first scheduled matrix job after a cadence change."""
import argparse
import json
import subprocess
from pathlib import Path

from verify_v9_source_handoff import REPO, scheduled_direct_job_name, verify
from scripts.check_v9_neutralized_main import reviewed_scheduled_source

WORKFLOW = 425938005


def api_pages(path):
    pages = subprocess.check_output([
        "gh", "api", "--paginate", "--slurp", f"repos/{REPO}/actions/{path}",
    ])
    return json.loads(pages)


def first_run(source, head, since, *, additional_heads=()):
    if not reviewed_scheduled_source(source, head, WORKFLOW, "schedule"):
        raise ValueError("Unreviewed source and schedule")
    names = {sha: scheduled_direct_job_name(source, sha) for sha in (head, *additional_heads)
             if reviewed_scheduled_source(source, sha, WORKFLOW, "schedule")}
    path = f"workflows/{WORKFLOW}/runs?event=schedule&branch=main&created=%3E%3D{since}&per_page=100"
    runs = sorted((r for page in api_pages(path) for r in page["workflow_runs"]),
                  key=lambda r: (r["created_at"], r["id"]))
    for run in runs:
        if run["head_sha"] not in names or run["event"] != "schedule" or run["head_branch"] != "main":
            continue
        jobs = [j for page in api_pages(f"runs/{run['id']}/jobs?filter=all&per_page=100")
                for j in page["jobs"] if j["name"] == names[run["head_sha"]] and j.get("conclusion") != "skipped"]
        if jobs:
            job = min(jobs, key=lambda j: j["id"])
            return run, job
        if run["status"] != "completed":
            break  # Matrix expansion may still be pending.
    return None


def observe(source, head, since, out, *, additional_heads=()):
    selected = first_run(source, head, since, additional_heads=additional_heads)
    if not selected:
        return {"status": "awaiting_schedule"}
    run, job = selected
    record = {"runId": run["id"], "jobId": job["id"], "source": source}
    if run["status"] != "completed":
        return dict(record, status="awaiting_completion")
    if job["conclusion"] != "success":
        return dict(record, status="first_job_failed", conclusion=job["conclusion"])
    receipt = verify(run["id"], source, "tcc-v9-collection-" + source.replace(":", "_"),
                     run["head_sha"], out, reuse_archive=(out / "artifact.zip").exists())
    if receipt["jobId"] != job["id"]:
        raise ValueError("First attempt differs from verified artifact job")
    return dict(record, status="verified", artifactId=receipt["artifactId"],
                artifactZipSha256=receipt["artifactZipSha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--additional-head", action="append", default=[])
    parser.add_argument("--since", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(observe(args.source, args.head, args.since, args.out, additional_heads=args.additional_head)))

"""GitHub-native Electroverse provider-first relay. Refuse ambiguous states."""
import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path
try:
    from .ev_provider_next_plan import FRANCE, SEED, from_zip, next_plan
except ImportError:
    from ev_provider_next_plan import FRANCE, SEED, from_zip, next_plan

REPO = "yass3705/tesla-charge-companion-data-lab"
BRANCH = "qualify/v9-ev-provider-first-20261206"
WORKER = 442921998
RELAY = 450518950
ARCHIVE = 15982589327
QUEUES = ("in_progress", "queued", "pending", "waiting", "requested")
MIN_GAP = dt.timedelta(minutes=15)

def gh(path, *, query=(), body=None):
    cmd = ["gh", "api", f"repos/{REPO}/{path}", "-H", "Cache-Control: no-cache", *query]
    if body is not None:
        cmd.extend(["--input", "-"])
    args = {"input": json.dumps(body).encode()} if body is not None else {}
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **args)
    if result.returncode:
        # Never copy unsanitized provider or GitHub error bodies into logs.
        stderr = result.stderr.decode(errors="replace").lower()
        match = re.search(r"\bhttp (\d{3})\b", stderr)
        code = match.group(1) if match else "unknown"
        reason = "unclassified"
        for fragment, label in (
            ("refusing to allow", "ref_write_rejected"),
            ("repository rule violations", "repository_rules"),
            ("resource not accessible by integration", "integration_permission"),
            ("reference update failed", "ref_update_failed"),
        ):
            if fragment in stderr:
                reason = label
                break
        raise RuntimeError(f"github_operation_unconfirmed: http={code}, reason={reason}")
    return result.stdout

def get(path, **kw):
    return json.loads(gh(path, **kw))

def listed(path, key):
    obj = get(path)
    rows = obj.get(key)
    if not isinstance(rows, list) or obj.get("total_count") != len(rows):
        raise ValueError("github_partial_listing")
    return rows

def worker_is_busy(states):
    for rows in states:
        for run in rows:
            # Relay runs share one Actions concurrency group and never collect data themselves.
            if run.get("workflow_id") == RELAY and run.get("head_branch") == "main":
                continue
            if run.get("head_branch") == BRANCH or (
                "electroverse" in (run.get("display_title") or "").lower()
                and "dry run" not in (run.get("display_title") or "").lower()
                and run.get("head_branch") != "qualify/v9-ev-auto-dry-20261212"
            ):
                return True
            if run.get("workflow_id") == 425938005:
                # The shared Data Lab workflow can collect from the same supplier.
                return True
    return False

def busy():
    return worker_is_busy([listed(f"actions/runs?status={s}&per_page=100", "workflow_runs") for s in QUEUES])

def get_head():
    return get(f"git/ref/heads/{BRANCH}")["object"]["sha"]

def check_run(run, head, now):
    if (run.get("head_sha") != head or run.get("head_branch") != BRANCH or run.get("workflow_id") != WORKER
        or run.get("event") not in {"push", "workflow_dispatch"} or run.get("run_attempt") != 1
        or run.get("status") != "completed" or run.get("conclusion") != "success"):
        raise ValueError("parent_not_verified")
    # Use completion not creation. There is no catch-up burst.
    end = dt.datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
    return now >= end + MIN_GAP

def pin_archive(rows, run, name):
    hits = [a for a in rows if a.get("name") == name]
    if len(hits) != 1:
        raise ValueError("archive_not_unique")
    a = hits[0]
    meta = a.get("workflow_run") or {}
    if a.get("expired") is not False or meta.get("id") != run["id"] or meta.get("head_sha") != run["head_sha"] or meta.get("head_branch") != run["head_branch"]:
        raise ValueError("archive_wrong_lineage")
    sha = (a.get("digest") or "").removeprefix("sha256:")
    if not re.fullmatch(r"[a-f0-9]{64}", sha):
        raise ValueError("archive_missing_hash")
    return a["id"], sha

def same_head_runs(head):
    return [r for r in listed(f"actions/runs?head_sha={head}&per_page=100", "workflow_runs")
            if r.get("workflow_id") == WORKER and r.get("head_branch") == BRANCH]

def sole_run(head):
    rows = same_head_runs(head)
    if len(rows) != 1:
        raise ValueError("parent_run_absent_or_ambiguous")
    return rows[0]

def update_plan(head, plan):
    file = f"config/ev-provider-plans/{plan['segmentId']}.json"
    tree = get(f"git/commits/{head}")["tree"]["sha"]
    contents = json.dumps(plan, separators=(",", ":"))+"\n"
    blob = get("git/blobs", body={"encoding":"utf-8","content":contents})["sha"]
    new_tree = get("git/trees", body={"base_tree":tree,"tree":[{"path":file,"mode":"100644","type":"blob","sha":blob}]})["sha"]
    commit = get("git/commits", body={"message":f"Electroverse: verified automatic plan {plan['segmentId']}",
                                     "tree":new_tree,"parents":[head]})["sha"]
    if get_head()!=head or busy():
        raise ValueError("lease_or_queue_changed")
    get(f"git/refs/heads/{BRANCH}", query=("-X","PATCH"), body={"sha":commit,"force":False})
    # Explicit dispatch is needed: the GitHub App job token does not fire push listeners.
    # No retry on an unconfirmed response. The new head is left for verified recovery.
    if get_head()!=commit or busy() or same_head_runs(commit):
        raise ValueError("launch_not_isolated_or_already_created")
    gh(f"actions/workflows/{WORKER}/dispatches", body={
        "ref":BRANCH, "inputs":{"expected_head":commit,
        "plan_sha":hashlib.sha256(contents.encode()).hexdigest()}})
    print(json.dumps({"decision":"dispatch_accepted", "segment":plan["segmentId"], "head":commit}))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--geo", type=Path, required=True)
    parser.add_argument("--checked-out", required=True)
    parser.add_argument("--seed-zip", type=Path)
    parser.add_argument("--enable", action="store_true")
    parser.add_argument("--pilot-until")
    parser.add_argument("--min-parent-segment",type=int)
    parser.add_argument("--max-child-segment",type=int)
    args = parser.parse_args()
    if args.enable:
        if not (args.pilot_until and args.min_parent_segment == 163 and args.max_child_segment == 165):
            raise ValueError("pilot_window_required")
        now=dt.datetime.now(dt.timezone.utc)
        until=dt.datetime.fromisoformat(args.pilot_until.replace("Z","+00:00"))
        plans=sorted(p for p in (args.config / "ev-provider-plans").glob("*.json")
                     if re.fullmatch(r"[0-9]{3}\.json", p.name))
        if not plans or now >= until or not args.min_parent_segment <= int(plans[-1].stem) < args.max_child_segment:
            print('{"decision":"outside_pilot_window"}')
            return
    head = get_head()
    if args.checked_out != head:
        raise ValueError("stale_checkout")
    if busy():
        print('{"decision":"occupied"}')
        return
    run = sole_run(head)
    if not check_run(run, head, dt.datetime.now(dt.timezone.utc)):
        print('{"decision":"waiting_operating_gap"}')
        return
    a, digest = pin_archive(listed(f"actions/runs/{run['id']}/artifacts?per_page=100","artifacts"), run,
                            "ev-provider-sealed-checkpoint")
    if hashlib.sha256(args.geo.read_bytes()).hexdigest() != FRANCE:
        raise ValueError("country_boundary_hash")
    with tempfile.TemporaryDirectory() as d:
        parent = Path(d)/"parent.zip"
        parent.write_bytes(gh(f"actions/artifacts/{a}/zip"))
        seed=args.seed_zip
        if seed is None:
            seed=Path(d)/"inventory.zip"
            seed.write_bytes(gh(f"actions/artifacts/{ARCHIVE}/zip"))
        archive_proof=from_zip(seed, SEED, "proof.json")
        if (archive_proof.get("status") != "tiles_verified" or archive_proof.get("verifiedTiles") != 568
            or archive_proof.get("halt") is not None or archive_proof.get("publication") is not False):
            raise ValueError("inventory_not_admitted")
        plan=next_plan(from_zip(seed, SEED, "inventory-v2.json"),json.loads(args.geo.read_bytes()),
                       args.config,from_zip(parent,digest,"proof.json"),
                       {"artifactId":a,"runId":run["id"],"headSha":head,"sha256":digest})
    if not args.enable:
        print(json.dumps({"decision":"verified_no_dispatch","segment":plan["segmentId"],"sites":200,"maxCalls":40}))
        return
    update_plan(head,plan)

if __name__ == "__main__":
    main()

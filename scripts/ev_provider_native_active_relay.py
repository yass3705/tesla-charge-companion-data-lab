"""GitHub-native Electroverse provider-first relay. Refuse ambiguous states."""
import argparse
import base64
import datetime as dt
import hashlib
import json
import re
import subprocess
import tempfile
import time
import os
from pathlib import Path
try:
    from .ev_provider_next_plan import FRANCE, SEED, all_planned, from_zip, next_plan
except ImportError:
    from ev_provider_next_plan import FRANCE, SEED, all_planned, from_zip, next_plan

REPO = "yass3705/tesla-charge-companion-data-lab"
BRANCH = "qualify/v9-ev-provider-first-20261206"
WORKER = 442921998
RELAY = 450518950
RELAY_BRANCH = "qualify/electroverse-private-restore-20261212"
ACTIVE = {"queued", "in_progress", "pending", "waiting", "requested"}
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
    for attempt in range(4):
        obj = get(path)
        rows = obj.get(key)
        if isinstance(rows, list) and obj.get("total_count") == len(rows):
            return rows
        if attempt < 3:
            time.sleep(2 * (attempt + 1))
    raise ValueError("github_partial_listing:" + path.split("?", 1)[0])

def worker_is_busy(states):
    for rows in states:
        for run in rows:
            workflow = run.get("workflow_id")
            branch = run.get("head_branch")
            if workflow == RELAY and branch in {"main", "qualify/electroverse-private-restore-20261212"}:
                continue
            if branch == BRANCH or ("electroverse" in (run.get("display_title") or "").lower()
                                    and branch not in {"qualify/electroverse-private-restore-20261212",
                                                       "qualify/electroverse-relay-write-20261212",
                                                       "qualify/v9-ev-auto-dry-20261212"}):
                return True
            if workflow == 425938005:
                jobs = listed(f"actions/runs/{run['id']}/jobs?per_page=100", "jobs")
                ev = [j for j in jobs if j.get("name") == "electroverse-cycle"]
                if len(ev) != 1 or ev[0].get("conclusion") != "skipped":
                    return True
    return False

def busy():
    return worker_is_busy([listed(f"actions/runs?status={s}&per_page=100", "workflow_runs") for s in QUEUES])

def get_head():
    return get(f"git/ref/heads/{BRANCH}")["object"]["sha"]

def parent_ready_at(run, head):
    if (run.get("head_sha") != head or run.get("head_branch") != BRANCH or run.get("workflow_id") != WORKER
        or run.get("event") not in {"push", "workflow_dispatch"} or run.get("run_attempt") != 1
        or run.get("status") != "completed" or run.get("conclusion") != "success"):
        raise ValueError("parent_not_verified")
    # Use completion not creation. There is no catch-up burst.
    end = dt.datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
    return end + MIN_GAP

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

def await_exact_parent(head, source_run):
    deadline = time.monotonic() + 390
    while True:
        if get_head() != head:
            raise ValueError("parent_head_changed")
        run = sole_run(head)
        if run["id"] != source_run or run.get("run_attempt") != 1:
            raise ValueError("parent_not_verified")
        if run["status"] not in ACTIVE:
            return run
        if time.monotonic() >= deadline:
            raise TimeoutError("exact_parent_still_active")
        time.sleep(10)

def arm_successor(head, prior_id):
    deadline = time.monotonic() + 40
    while True:
        if get_head() != head:
            raise ValueError("new_worker_head_changed")
        rows = same_head_runs(head)
        if rows:
            if len(rows) != 1:
                raise ValueError("new_worker_ambiguous")
            worker = rows[0]
            if (worker.get("event") != "workflow_dispatch"
                or (worker.get("actor") or {}).get("login") != "github-actions[bot]"
                or worker.get("run_attempt") != 1 or worker["id"] == prior_id
                or (worker["status"] not in ACTIVE and worker.get("conclusion") != "success")):
                raise ValueError("new_native_worker_not_confirmed")
            break
        if time.monotonic() >= deadline:
            raise TimeoutError("new_native_worker_not_visible")
        time.sleep(3)
    # Explicit dispatch works with GITHUB_TOKEN. The successor checks the
    # actual completion, verifies the receipt, and enforces the minimum gap.
    gh(f"actions/workflows/{RELAY}/dispatches", query=("-X","POST"), body={
        "ref": RELAY_BRANCH, "inputs": {"source_run": str(worker["id"]), "mode": "live"}})
    print(json.dumps({"decision":"successor_armed","workerRun":worker["id"],"head":head}))

def update_plan(head, plan):
    file = f"config/ev-provider-plans/{plan['segmentId']}.json"
    contents = json.dumps(plan, separators=(",", ":"))+"\n"
    if get_head()!=head or busy():
        raise ValueError("lease_or_queue_changed")
    query = """mutation($repo:String!,$branch:String!,$old:GitObjectID!,$path:String!,$data:Base64String!,$message:String!){
      createCommitOnBranch(input:{branch:{repositoryNameWithOwner:$repo,branchName:$branch},
        expectedHeadOid:$old,message:{headline:$message},fileChanges:{additions:[{path:$path,contents:$data}]}}){commit{oid}}
    }"""
    body = {"query":query,"variables":{"repo":REPO,"branch":BRANCH,"old":head,"path":file,
            "data":base64.b64encode(contents.encode()).decode(),"message":f"Electroverse: verified automatic plan {plan['segmentId']}"}}
    p = subprocess.run(["gh","api","graphql","--input","-"],input=json.dumps(body).encode(),capture_output=True,timeout=25)
    if p.returncode:
        # Never retry a mutation whose acceptance is uncertain.
        raise RuntimeError("native_plan_commit_not_confirmed")
    commit = json.loads(p.stdout)["data"]["createCommitOnBranch"]["commit"]["oid"]
    if not re.fullmatch(r"[a-f0-9]{40}",commit):
        raise ValueError("unexpected_native_commit")
    detail = get(f"commits/{commit}")
    files = detail.get("files",[])
    if [x.get("sha") for x in detail.get("parents",[])] != [head] or len(files)!=1 or files[0].get("filename")!=file or files[0].get("status")!="added":
        raise ValueError("native_commit_diff_unconfirmed")
    if get_head()!=commit or busy() or same_head_runs(commit):
        raise ValueError("launch_not_isolated_or_already_created")
    gh(f"actions/workflows/{WORKER}/dispatches",query=("-X","POST"),body={
        "ref":BRANCH, "inputs":{"expected_head":commit,
        "plan_sha":hashlib.sha256(contents.encode()).hexdigest()}})
    print(json.dumps({"decision":"dispatch_accepted", "segment":plan["segmentId"], "head":commit, "parentRun":plan["parent"]["runId"]}), flush=True)
    arm_successor(commit, plan["parent"]["runId"])

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--geo", type=Path, required=True)
    parser.add_argument("--checked-out", required=True)
    parser.add_argument("--seed-zip", type=Path, required=True)
    parser.add_argument("--enable", action="store_true")
    parser.add_argument("--expected-parent", type=int, default=0)
    args = parser.parse_args()
    head = get_head()
    if args.checked_out != head:
        raise ValueError("stale_checkout")
    if args.enable and args.expected_parent:
        run = sole_run(head)
        if run["id"] != args.expected_parent:
            print('{"decision":"superseded_event"}')
            return
        run = await_exact_parent(head, args.expected_parent)
    else:
        if busy():
            print('{"decision":"occupied"}')
            return
        run = sole_run(head)
    ready = parent_ready_at(run, head)
    delay = (ready - dt.datetime.now(dt.timezone.utc)).total_seconds()
    if delay > MIN_GAP.total_seconds() + 5:
        raise ValueError("unexpected_parent_completion_time")
    if args.enable and delay > 0:
        time.sleep(delay + 1)
    if get_head() != head or busy() or sole_run(head)["id"] != run["id"]:
        print('{"decision":"superseded_or_occupied"}')
        return
    a, digest = pin_archive(listed(f"actions/runs/{run['id']}/artifacts?per_page=100","artifacts"), run,
                            "ev-provider-sealed-checkpoint")
    if hashlib.sha256(args.geo.read_bytes()).hexdigest() != FRANCE:
        raise ValueError("country_boundary_hash")
    with tempfile.TemporaryDirectory() as d:
        parent = Path(d)/"parent.zip"
        parent.write_bytes(gh(f"actions/artifacts/{a}/zip"))
        seed=args.seed_zip
        archive_proof=from_zip(seed, SEED, "proof.json")
        if (archive_proof.get("status") != "tiles_verified" or archive_proof.get("verifiedTiles") != 568
            or archive_proof.get("halt") is not None or archive_proof.get("publication") is not False):
            raise ValueError("inventory_not_admitted")
        try:
            plan=next_plan(from_zip(seed, SEED, "inventory-v2.json"),json.loads(args.geo.read_bytes()),
                           args.config,from_zip(parent,digest,"proof.json"),
                           {"artifactId":a,"runId":run["id"],"headSha":head,"sha256":digest})
        except ValueError as error:
            if str(error) != "no_fresh_france_candidates":
                raise
            print(json.dumps({"decision":"no_new_sites_in_pinned_france_inventory",
                              "parentRun":run["id"], "globalComplete":False}), flush=True)
            return
    if not args.enable:
        sites=len(all_planned(plan))
        print(json.dumps({"decision":"verified_no_dispatch","segment":plan["segmentId"],
                          "sites":sites,"maxCalls":(sites+4)//5}))
        return
    update_plan(head,plan)

if __name__ == "__main__":
    main()

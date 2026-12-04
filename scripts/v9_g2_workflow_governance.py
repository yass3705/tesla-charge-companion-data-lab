"""Exact workflow scope gate for the reviewed reconstruction and scheduled main."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

from scripts.check_v9_neutralized_main import BASE, BACKUP, NEUTRALIZED, PILOT_REMOVED
from scripts.v9_g2_bounded_receipts import git_at
from scripts.v9_g2_handoff_resolution import EVIDENCE, require

REVIEW = EVIDENCE / "g2-global-closure/workflow-governance-20261204.json"
REVIEW_SHA = "d97e18e22bda87843b528bea303ba7df202a70769626ac1010e6c6f63dbb98ff"
WORKFLOWS = ".github/workflows"
ARCHIVED_WRITERS = "migration/v9/completed-continuations-20261128"
SHARED = {
    "v9-check.yml": ["pull_request", "workflow_dispatch"],
    "v9-collect.yml": ["workflow_dispatch"],
}
SCHEDULE = "v9-scheduled.yml"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def tree_blobs(root: Path, ref: str, directory: str) -> dict[str, str]:
    result = {}
    for row in git_at(root, "ls-tree", "-r", ref, directory).splitlines():
        metadata, name = row.split("\t", 1)
        if name.endswith((".yml", ".yaml")):
            result[name.removeprefix(directory.rstrip("/") + "/")] = metadata
    return result


def reviewed_setup(root: Path) -> dict:
    raw = (root / REVIEW).read_bytes()
    require(digest(raw) == REVIEW_SHA, "the exact workflow review")
    checked = json.loads(raw)
    require(checked["schemaVersion"] == 1 and checked["branch"] == "rebuild/v9-20261020", "the reviewed workflow branch")
    return checked


def branch_roles(root: Path, checked: dict) -> dict:
    directory = root / WORKFLOWS
    actual = {f.name: f for f in directory.iterdir() if f.name.endswith((".yml", ".yaml"))}
    rows = {r["name"]: r for r in checked["branchWorkflows"]}
    require(len(rows) == len(checked["branchWorkflows"]) and set(rows) == set(actual), "the exact branch workflow inventory")
    for name, row in rows.items():
        path = actual[name]
        require(not path.is_symlink() and path.is_file() and digest(path.read_bytes()) == row["sha256"],
                f"the reviewed workflow bytes for {name}")
        require(name.startswith("v9-"), "a legacy-free branch workflow name")
        if name in SHARED:
            require(row["role"] == "shared_read_only" and row["events"] == SHARED[name] and row["exactRequest"] is None,
                    f"the shared read-only role for {name}")
        else:
            approved = ["push", "workflow_dispatch"] if name == "v9-tariff-restoration-pilot.yml" else ["push"]
            require(row["role"] == "bounded_qualification" and row["events"] == approved
                    and re.fullmatch(r"(?:migration/v9/|docs/v9-rebuild/evidence/renewal-20261128/)[a-zA-Z0-9._/-]+\.json",
                                     row["exactRequest"])
                    and ".." not in Path(row["exactRequest"]).parts,
                    f"the exact branch-only qualification request for {name}")
    writers = checked["archivedWriters"]
    require(set(writers) == {"v9-g2-qualified-receipt-closeout.yml", "v9-g2-residual-receipt-closeout.yml"},
            "the archived temporary writer set")
    for name, sha in writers.items():
        path = root / ARCHIVED_WRITERS / (name + ".archive")
        require(name not in actual and not path.is_symlink() and digest(path.read_bytes()) == sha,
                f"archived, byte-exact writer {name}")
    return {"sharedBranchWorkflows": len(SHARED), "boundedBranchQualifications": len(rows) - len(SHARED),
            "archivedTemporaryWriters": len(writers)}


def verify(root: Path) -> dict:
    checked = reviewed_setup(root)
    result = branch_roles(root, checked)
    main = checked["main"]
    current = git_at(root, "rev-parse", "origin/main")
    require(current == main["head"], "the reviewed main head (fetch and review any new changes)")
    require(git_at(root, "rev-list", "--parents", "-n", "1", NEUTRALIZED).split() == [NEUTRALIZED, BASE]
            and git_at(root, "rev-list", "--parents", "-n", "1", PILOT_REMOVED).split() == [PILOT_REMOVED, NEUTRALIZED],
            "the original neutralization and pilot teardown ancestry")
    git_at(root, "merge-base", "--is-ancestor", PILOT_REMOVED, current)
    original = tree_blobs(root, BASE, WORKFLOWS)
    archived = tree_blobs(root, current, BACKUP)
    active = tree_blobs(root, current, WORKFLOWS)
    require(len(original) == 1207 and original == archived, "the exact legacy archive and modes")
    require(set(active) == {SCHEDULE} and main["workflowId"] == 425938005
            and main["name"] == SCHEDULE and active[SCHEDULE] == f"100644 blob {main['blob']}"
            and git_at(root, "diff", "--name-only", PILOT_REMOVED, current).splitlines() == [f"{WORKFLOWS}/{SCHEDULE}"],
            "the sole approved main workflow and unchanged non-workflow paths")
    blob = subprocess.check_output(["git", "show", f"{current}:{WORKFLOWS}/{SCHEDULE}"], cwd=root, stderr=subprocess.PIPE)
    require(digest(blob) == main["sha256"] and main["cronCount"] == 39, "the reviewed main schedule bytes")
    return {**result, "archivedLegacyYamlExact": len(original), "scheduledMainWorkflows": 1,
            "checkedMain": current, "mainChangedByGate": False}

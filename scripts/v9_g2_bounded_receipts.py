"""Verify narrow historical branch receipts without inventing repo-wide Actions settings."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

from scripts.v9_g2_handoff_resolution import EVIDENCE, evidence, require

AUDIT = "g2-global-closure/receipt-byte-audit-20261204.json"
UK = "UK:validated_open_feeds"
UK_PARENT = "g2-uk-chargy-46286562029.json"
UK_PARENT_SHA = "e3ebd1f2f65cba1c949409e3952e049d1705c336a2bc57dbe28169b66632951b"
ELECTROVERSE = "FR:electroverse_overlay"
READ_ONLY = {"contents": "read", "actions": "read"}
MAIN_PIN = "9b8182beaf63d4e6e8c0e17c468ec09a3ef695fb"
BORROWED_GUARD_TYPES = {"g0_zip", "g0_pass_in_job_log", "asserted_main_pin_in_job_log"}
FIELDS = ("artifactZipBytes", "artifactZipSha256", "artifactSetSha256", "artifactId",
          "runHeadSha", "runId", "jobId", "acquisitionKind")


def git_at(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=root, text=True, stderr=subprocess.PIPE).strip()


def audit(root: Path) -> dict:
    checked = evidence(root, AUDIT)
    proofs = checked["bytesVerified"]
    guards = checked["runGovernance"]
    require(checked["schemaVersion"] == 1 and checked["supplierCalls"] == 0
            and checked["publication"] is False
            and len(proofs) == 15 and len(guards) == 7
            and len({g["runId"] for g in guards}) == 7
            and {r["runId"] for r in proofs.values()} == {g["runId"] for g in guards},
            "the independent bounded receipt audit")
    return checked


def prove(root: Path, checked: dict, spec: dict, receipt: dict) -> str | None:
    # Old pilot and scheduled proofs go through their original separate predicate.
    # An explicit old state is never ignored to force the alternate route.
    sid = spec["id"]
    row = checked["bytesVerified"].get(sid)
    if row is None or "actionsEnabledAfter" in receipt or "activeWorkflowIdsAfter" in receipt:
        return None
    if row["evidencePath"] != spec.get("evidence") or receipt["sourceId"] != sid:
        return None
    path = root / row["evidencePath"]
    if not path.is_relative_to(root / EVIDENCE):
        return None
    if hashlib.sha256(path.read_bytes()).hexdigest() != row["evidenceSha256"]:
        return None
    if not all(receipt.get(key) == row[key] for key in FIELDS) or len(receipt["files"]) != row["fileCount"]:
        return None
    candidates = [g for g in checked["runGovernance"] if g["runId"] == row["runId"]]
    if len(candidates) != 1:
        return None
    guard = candidates[0]
    ref, workflow = row["runHeadSha"], guard["workflowPath"]
    if (guard["permissions"] != READ_ONLY or guard["attempt"] != 1
            or guard["workflowId"] != receipt["workflowId"] or guard["branch"] != receipt["runBranch"]
            or guard["event"] != receipt["event"] or receipt["event"] != "push"
            or receipt["runBranch"] != "rebuild/v9-20261020"
            or not re.fullmatch(r"[a-f0-9]{40}", ref)
            or not re.fullmatch(r"\.github/workflows/v9-g2-[a-z0-9-]+\.yml", workflow)):
        return None
    try:
        # Match the actual historical workflow tree, not the current workflow or
        # a matching filename on another ref. Require it to be in this history.
        git_at(root, "merge-base", "--is-ancestor", ref, "HEAD")
        if git_at(root, "rev-parse", f"{ref}:{workflow}") != guard["workflowBlobSha"]:
            return None
    except subprocess.CalledProcessError:
        return None

    if sid == UK:
        if (row["acquisitionKind"] != "verified_multi_run_composite"
                or receipt["sourceEvidence"] != str(EVIDENCE / UK_PARENT)
                or receipt["supplierCalls"] != 0 or receipt["freshAcquisition"] is not False
                or receipt["renewalQualified"] is not False
                or guard["guardKind"] != "not_observed_in_job"):
            return None
        raw_parent = (root / EVIDENCE / UK_PARENT).read_bytes()
        if hashlib.sha256(raw_parent).hexdigest() != UK_PARENT_SHA:
            return None
        parent = json.loads(raw_parent)
        if ((receipt["sourceRun"], receipt["sourceArtifact"], receipt["sourceZipSha256"])
                != (parent["runId"], parent["artifactId"], parent["zipSha256"])
                or parent["artifactSetSha256"] != row["artifactSetSha256"]
                or parent["files"] != receipt["files"]):
            return None
        return "bounded_read_only_composite_requalified_offline"

    if guard["guardKind"] not in BORROWED_GUARD_TYPES or guard.get("mainSha") != MAIN_PIN:
        return None
    if sid == ELECTROVERSE:
        if (row["acquisitionKind"] != "verified_dependency_offline_build"
                or receipt["contentAudit"]["supplierCalls"] != 0):
            return None
        return "bounded_read_only_dependency_build"
    if row["acquisitionKind"] != "source_execution":
        return None
    return "bounded_read_only_historical_source_job"


def reconcile_historical_plan(root: Path, checked: dict, sources: list[dict]) -> dict:
    """Keep the original plan and every unassigned historic failure accountable."""
    path = root / EVIDENCE / "g2-global-closure/global-plan.json"
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == "e4124c13416eab94fb9d52284cf0be03b88aa3163ada04e4490d292a864b6858",
            "the original global plan")
    plan = json.loads(raw)
    planned = {(r["sourceId"], r["module"]) for r in plan["sources"]}
    registered = {(r["id"], r["module"]) for r in sources}
    require(len(sources) == len({s["id"] for s in sources}) == len(planned) == plan["registered"] == len(plan["sources"]) == 135
            and planned == registered, "the full registered source and module inventory")
    old_incidents = {(r["runId"], r["jobId"]) for r in plan["unassignedIncidents"] if not r["sourceIds"]}
    facts = checked["unassignedIncidentDiagnostics"]
    require(len(facts) == len(old_incidents) == 6
            and {(r["runId"], r["jobId"]) for r in facts} == old_incidents
            and all(r["historicalConclusion"] == "failure" and r["sourceIds"] == []
                    and r["recoveredByThisCheck"] is False and r["reasonKind"] for r in facts),
            "all six historical infrastructure/runtime diagnostics")
    return {"scopeMatched": len(planned), "unassignedFailuresDiagnosed": len(facts),
            "supplierFailuresInferred": 0}

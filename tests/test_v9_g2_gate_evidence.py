"""Regression coverage for review pins, workflow boundaries and historical scopes."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.v9_g2_bounded_receipts import audit, prove, reconcile_historical_plan
from scripts.v9_g2_workflow_governance import ARCHIVED_WRITERS, WORKFLOWS, branch_roles, digest

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {r["id"]: r for r in json.loads((ROOT / "v9_rebuild/sources.json").read_bytes())["sources"]}


class HistoricalReceiptTests(unittest.TestCase):
    def setUp(self):
        self.spec = SOURCES["FR:alize_toulouse"]
        self.receipt = json.loads((ROOT / self.spec["evidence"]).read_bytes())
        self.checked = audit(ROOT)
        self.guard = next(g for g in self.checked["runGovernance"] if g["runId"] == self.receipt["runId"])

    def test_original_diagnostics_preserved_and_complete(self):
        rows = list(SOURCES.values())
        self.assertEqual(reconcile_historical_plan(ROOT, self.checked, rows)["unassignedFailuresDiagnosed"], 6)
        with self.assertRaisesRegex(ValueError, "full registered source and module inventory"):
            reconcile_historical_plan(ROOT, self.checked, rows[:-1])

    def test_exact_ref_and_blob_required(self):
        with patch("scripts.v9_g2_bounded_receipts.git_at", side_effect=["", self.guard["workflowBlobSha"]]) as git:
            self.assertEqual(prove(ROOT, self.checked, self.spec, self.receipt), "bounded_read_only_historical_source_job")
            self.assertEqual(git.call_count, 2)
        with patch("scripts.v9_g2_bounded_receipts.git_at", side_effect=["", "wrong"]):
            self.assertIsNone(prove(ROOT, self.checked, self.spec, self.receipt))

    def test_do_not_synthesize_or_override_old_actions_state(self):
        changed = dict(self.receipt, actionsEnabledAfter=True)
        self.assertIsNone(prove(ROOT, self.checked, self.spec, changed))
        changed = dict(self.receipt, artifactId=123)
        self.assertIsNone(prove(ROOT, self.checked, self.spec, changed))

    def test_does_not_accept_broad_or_unguarded_source_job(self):
        unsafe = deepcopy(self.checked)
        guard = next(g for g in unsafe["runGovernance"] if g["runId"] == self.receipt["runId"])
        guard["permissions"]["contents"] = "write"
        self.assertIsNone(prove(ROOT, unsafe, self.spec, self.receipt))

    def test_uk_offline_composite_not_live_collection(self):
        spec = SOURCES["UK:validated_open_feeds"]
        receipt = json.loads((ROOT / spec["evidence"]).read_bytes())
        guard = next(g for g in self.checked["runGovernance"] if g["runId"] == receipt["runId"])
        with patch("scripts.v9_g2_bounded_receipts.git_at", side_effect=["", guard["workflowBlobSha"]]):
            self.assertEqual(prove(ROOT, self.checked, spec, receipt), "bounded_read_only_composite_requalified_offline")


class BranchRolesTests(unittest.TestCase):
    def setUp(self):
        self.context = tempfile.TemporaryDirectory()
        self.addCleanup(self.context.cleanup)
        self.root = Path(self.context.name)
        self.active = self.root / WORKFLOWS
        self.active.mkdir(parents=True)
        archive = self.root / ARCHIVED_WRITERS
        archive.mkdir(parents=True)
        writer_names = ["v9-g2-qualified-receipt-closeout.yml", "v9-g2-residual-receipt-closeout.yml"]
        styles = {"v9-check.yml": ["pull_request", "workflow_dispatch"], "v9-collect.yml": ["workflow_dispatch"],
                  "v9-g2-fixture.yml": ["push"]}
        raw = b"reviewed workflow bytes"
        self.review = {"branchWorkflows": [], "archivedWriters": {}}
        for name, events in styles.items():
            (self.active / name).write_bytes(raw)
            scoped = name == "v9-g2-fixture.yml"
            self.review["branchWorkflows"].append({"name": name, "sha256": digest(raw), "events": events,
                "role": "bounded_qualification" if scoped else "shared_read_only",
                "exactRequest": "migration/v9/example-request.json" if scoped else None})
        for name in writer_names:
            (archive / (name + ".archive")).write_bytes(raw)
            self.review["archivedWriters"][name] = digest(raw)

    def test_a_known_read_only_layout(self):
        self.assertEqual(branch_roles(self.root, self.review)["boundedBranchQualifications"], 1)

    def test_reject_added_workflow_even_with_v9_name(self):
        (self.active / "v9-unreviewed.yaml").write_text("push: anything")
        with self.assertRaisesRegex(ValueError, "exact branch workflow inventory"):
            branch_roles(self.root, self.review)

    def test_reject_changed_bytes_or_request_glob(self):
        (self.active / "v9-g2-fixture.yml").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "reviewed workflow bytes"):
            branch_roles(self.root, self.review)
        (self.active / "v9-g2-fixture.yml").write_bytes(b"reviewed workflow bytes")
        self.review["branchWorkflows"][-1]["exactRequest"] = "migration/v9/*.json"
        with self.assertRaisesRegex(ValueError, "exact branch-only qualification request"):
            branch_roles(self.root, self.review)


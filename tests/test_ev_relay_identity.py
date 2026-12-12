import datetime as dt
import unittest
from scripts.ev_relay_identity import BRANCH, COLLECTOR_WORKFLOW, GAP, PILOT_UNTIL, Handoff, admit_execution

class GateTests(unittest.TestCase):
    def setUp(self):
        self.now = PILOT_UNTIL - dt.timedelta(hours=1)
        self.t = Handoff(164, 16301, "a"*64, "b"*64)
        self.parent = dict(id=16301, zip_sha="a"*64, segment=163, branch=BRANCH, workflow_id=COLLECTOR_WORKFLOW,
                           run_attempt=1, status="completed", conclusion="success",
                           receipt_verified=True, completed_at=self.now-GAP)
        self.worker = dict(id=42, title=self.t.title(), workflow_id=COLLECTOR_WORKFLOW, branch=BRANCH, status="in_progress",
                           event="workflow_dispatch", actor="github-actions[bot]", run_attempt=1)
    def check(self, rows=None, total=None, **kw):
        rows = [self.worker] if rows is None else rows
        return admit_execution(self.t, rows, len(rows) if total is None else total, 42,
                               kw.pop("now", self.now), self.parent, **kw)
    def test_exact_bot_attempt(self):
        self.assertEqual(self.check(), self.t.title())
    def test_no_retry_with_different_plan_or_failed_attempt(self):
        other = self.worker | dict(id=43, title=Handoff(164,16301,"a"*64,"c"*64).title(), status="completed")
        with self.assertRaisesRegex(ValueError, "duplicate_or_missing_attempt"):
            self.check([self.worker,other])
    def test_incomplete_or_duplicate_listing(self):
        for rows,total in [([self.worker],2),([self.worker,self.worker],2)]:
            with self.assertRaisesRegex(ValueError, "incomplete_run_listing"):
                self.check(rows,total)
    def test_manual_or_rerun_refused(self):
        for change in (dict(actor="human"),dict(run_attempt=2),dict(event="push")):
            with self.assertRaisesRegex(ValueError, "worker_not_verified"):
                self.check([self.worker | change])
    def test_active_shared_collector(self):
        row = dict(id=66, workflow_id=425938005, status="queued", branch="main")
        with self.assertRaisesRegex(ValueError, "collector_occupied"):
            self.check([self.worker,row])
    def test_cutoff_gap_and_cooldown(self):
        with self.assertRaisesRegex(ValueError, "pilot_expired"):
            self.check(now=PILOT_UNTIL)
        with self.assertRaisesRegex(ValueError, "operating_gap_or_cooldown"):
            self.check(now=self.now-dt.timedelta(seconds=1))
        with self.assertRaisesRegex(ValueError, "operating_gap_or_cooldown"):
            self.check(cooldown_until=self.now+dt.timedelta(seconds=1))
    def test_parent_integrity_required(self):
        self.parent["receipt_verified"] = False
        with self.assertRaisesRegex(ValueError, "parent_not_verified"):
            self.check()

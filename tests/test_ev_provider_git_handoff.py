import datetime as dt
import unittest
from unittest.mock import patch
from scripts import ev_provider_git_handoff as handoff

class RelayTests(unittest.TestCase):
    def setUp(self):
        self.head = "a"*40
        self.run = dict(id=29, head_sha=self.head, head_branch=handoff.BRANCH, workflow_id=handoff.WORKER,
                        status="completed", conclusion="success",event="push",run_attempt=1,
                        updated_at="2026-12-11T23:00:00Z")
        self.now=dt.datetime(2026,12,11,23,15,tzinfo=dt.timezone.utc)
        self.archive = dict(id=42, name="sealed", expired=False,digest="sha256:"+"b"*64,
                            workflow_run=dict(id=29,head_sha=self.head,head_branch=handoff.BRANCH))

    def test_wait_until_gap(self):
        self.assertFalse(handoff.check_run(self.run,self.head,self.now-dt.timedelta(seconds=1)))
        self.assertTrue(handoff.check_run(self.run,self.head,self.now))
    def test_fail_for_wrong_branch_status_attempt_or_sha(self):
        for k,bad in [("head_branch","main"),("conclusion","failure"),("run_attempt",2),("head_sha","b"*40)]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                handoff.check_run({**self.run,k:bad},self.head,self.now)
    def test_verified_unique_archive_only(self):
        self.assertEqual(handoff.pin_archive([self.archive],self.run,"sealed"),(42,"b"*64))
        for rows in ([self.archive,self.archive],[{**self.archive,"expired":True}],
                     [{**self.archive,"workflow_run":{"id":40}}]):
            with self.assertRaises(ValueError):
                handoff.pin_archive(rows,self.run,"sealed")
    def test_any_real_relevant_queue_blocks(self):
        for row in ({"head_branch":handoff.BRANCH},{"display_title":"Electroverse weekly"},{"workflow_id":425938005}):
            self.assertTrue(handoff.worker_is_busy([[],[row],[]]))
        self.assertFalse(handoff.worker_is_busy([[{"head_branch":"main","display_title":"REVE lots"}]]))
    def test_ambiguous_github_list_blocks(self):
        with patch.object(handoff,"get",return_value={"total_count":2,"workflow_runs":[{}]}):
            with self.assertRaisesRegex(ValueError,"partial_listing"):
                handoff.listed("actions/runs","workflow_runs")
    def test_double_launch_suppressed(self):
        with patch.object(handoff,"same_head_runs",return_value=[self.run,self.run]):
            with self.assertRaisesRegex(ValueError,"absent_or_ambiguous"):
                handoff.sole_run(self.head)

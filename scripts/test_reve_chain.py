import copy
import unittest
from unittest.mock import patch
from reve_chain import parent_id, valid_timer, advancing, bound_runs

class ChainTests(unittest.TestCase):
    def setUp(self):
        repo = {"id": 1339783323}
        self.event = {"action": "completed", "repository": repo,
                      "workflow_run": {"id": 99, "repository": repo, "head_repository": repo,
                       "workflow_id": 425938005, "head_branch": "main",
                       "display_title": "V9 REVE bounded stream", "event": "workflow_dispatch",
                       "run_attempt": 1, "conclusion": "success"}}

    def test_exact_parent(self):
        self.assertEqual(parent_id(self.event), 99)
        for key, wrong in {"head_repository": {"id": 1}, "workflow_id": 33,
                           "head_branch": "qualify", "display_title": "Electroverse",
                           "event": "pull_request", "run_attempt": 2,
                           "conclusion": "failure", "id": "99"}.items():
            with self.subTest(key=key):
                event = copy.deepcopy(self.event)
                event["workflow_run"][key] = wrong
                self.assertIsNone(parent_id(event))

    def test_timer_missing_or_changed_fails_closed(self):
        self.assertFalse(valid_timer(None))
        self.assertFalse(valid_timer({"protection_rules": []}))
        for minute in [5, 60, 61, 63]:
            self.assertFalse(valid_timer({"protection_rules": [{"type": "wait_timer", "wait_timer": minute}]}))
        self.assertTrue(valid_timer({"protection_rules": [{"type": "wait_timer", "wait_timer": 62}]}))

    def test_only_real_progress_arms(self):
        state = {"run": 99, "decision": "wait", "state": "partial", "requestsSucceeded": 5}
        self.assertTrue(advancing(state, 99))
        self.assertTrue(advancing(dict(state, decision="eligible"), 99))
        self.assertFalse(advancing(dict(state, requestsSucceeded=0), 99))
        self.assertFalse(advancing(dict(state, state="quota"), 99))
        self.assertFalse(advancing(dict(state, decision="blocked"), 99))
        self.assertFalse(advancing(state, 100))

    def test_parent_changes_between_checks(self):
        with patch("reve_chain.visible_runs", side_effect=[[{"id": 99}], [{"id": 100}]]):
            self.assertEqual(bound_runs(99), [{"id": 99}])
            with self.assertRaises(ValueError):
                bound_runs(99)

if __name__ == "__main__":
    unittest.main()

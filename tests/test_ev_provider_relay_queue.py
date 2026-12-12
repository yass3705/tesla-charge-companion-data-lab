import unittest
from scripts.ev_provider_git_handoff import BRANCH, RELAY, WORKER, worker_is_busy

class QueueTests(unittest.TestCase):
    def test_self_and_serialized_relay_do_not_reserve_supplier(self):
        relay = {"workflow_id":RELAY, "head_branch":"main", "display_title":"Electroverse provider-first GitHub relay"}
        self.assertFalse(worker_is_busy([[relay], [relay]]))
        self.assertTrue(worker_is_busy([[relay], [{"workflow_id":WORKER, "head_branch":BRANCH}]]))

    def test_shared_schedule_remains_a_blocker(self):
        self.assertTrue(worker_is_busy([[], [{"workflow_id":425938005}]]))

    def test_other_electroverse_remains_a_blocker(self):
        self.assertTrue(worker_is_busy([[{"workflow_id":123, "head_branch":"main", "display_title":"V9 Electroverse renewal"}]]))

    def test_non_main_relay_is_not_exempt(self):
        self.assertTrue(worker_is_busy([[{"workflow_id":RELAY, "head_branch":"test", "display_title":"Electroverse relay"}]]))

import unittest
from scripts.restore_v9_reviewed_dependency import reviewed_origin
from scripts.check_v9_neutralized_main import FX_INSTALLED


class TrustedParent(unittest.TestCase):
    def test_main_requires_verified_job_source_event_and_version(self):
        parent = dict(id=1, head_sha=FX_INSTALLED, head_branch="main")
        receipt = dict(runId=1, runHeadSha=FX_INSTALLED, runBranch="main", event="schedule",
                       jobConclusion="success", workflowId=425938005)
        self.assertTrue(reviewed_origin("GL:fx", receipt, parent))
        for change in ({"runId": 2}, {"event": "push"}, {"jobConclusion": "failure"},
                       {"workflowId": 1}, {"runBranch": "rebuild/v9-20261020"}):
            self.assertFalse(reviewed_origin("GL:fx", dict(receipt, **change), parent))
        self.assertFalse(reviewed_origin("FR:driveco_evse", receipt, parent))
        del receipt["runBranch"]
        self.assertFalse(reviewed_origin("GL:fx", receipt, parent))
        self.assertTrue(reviewed_origin("GL:fx", receipt, dict(parent, head_branch="rebuild/v9-20261020")))

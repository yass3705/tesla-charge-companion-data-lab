import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_v9_first_scheduled import first_run, observe
from scripts.check_v9_neutralized_main import DRIVECO_INSTALLED


class FirstScheduled(unittest.TestCase):
    source = "FR:driveco_evse"
    since = "2026-11-28T13:42:25Z"

    def run_row(self, run_id):
        return dict(id=run_id, created_at=f"2026-11-29T{run_id:02}:00:00Z", status="completed",
                    event="schedule", head_branch="main", head_sha=DRIVECO_INSTALLED)

    def test_first_failure_survives_later_success(self):
        jobs = [dict(id=3, name="direct-evidence (FR:driveco_evse, FR_driveco_evse, 5eef8ea281734f08a320f6b50571d89e323949f4)", conclusion="failure"),
                dict(id=4, name="direct-evidence (FR:driveco_evse, FR_driveco_evse, 5eef8ea281734f08a320f6b50571d89e323949f4)", conclusion="success")]
        responses = [[dict(workflow_runs=[self.run_row(2), self.run_row(1)])], [dict(jobs=jobs)]]
        with patch("verify_v9_first_scheduled.api_pages", side_effect=responses):
            result = observe(self.source, DRIVECO_INSTALLED, self.since, Path("/unused"))
        self.assertEqual((result["status"], result["runId"], result["jobId"]), ("first_job_failed", 1, 3))

    def test_unexpanded_matrix_waits(self):
        run = dict(self.run_row(1), status="queued")
        with patch("verify_v9_first_scheduled.api_pages", side_effect=[[dict(workflow_runs=[run])], [dict(jobs=[])]]):
            self.assertIsNone(first_run(self.source, DRIVECO_INSTALLED, self.since))

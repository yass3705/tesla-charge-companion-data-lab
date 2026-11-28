"""Offline guards for E55C scheduled last-good selection (no supplier requests)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import restore_v9_electric55_latest as s

def run(n, **extra):
    return {"id": n, "run_number": n, "run_attempt": 1, "workflow_id": s.WORKFLOW,
            "head_branch": "main", "event": "schedule", "repository": {"id": s.REPO_ID, "full_name": s.REPO},
            "head_repository": {"id": s.REPO_ID}, "display_title": s.TITLE,
            "head_sha": "a"*40, "status": "completed", **extra}

def job(n, conclusion="success"):
    return {"id": n+100, "run_id": n, "head_sha": "a"*40, "name": s.JOB,
            "status": "completed", "conclusion": conclusion}

def artifact(n, **extra):
    return {"id": n+200, "name": s.NAME, "expired": False, "workflow_run":
            {"id": n, "head_sha": "a"*40, "head_branch": "main",
             "repository_id": s.REPO_ID, "head_repository_id": s.REPO_ID}, **extra}

def endpoint(rows):
    def get(path):
        value = rows[path]
        return value if isinstance(value, bytes) else json.dumps(value).encode()
    return get

def data(jobs, artifacts):
    return {"jobs": jobs, "total_count": len(jobs)}, {"artifacts": artifacts, "total_count": len(artifacts)}

def history_path():
    return f"actions/workflows/{s.WORKFLOW}/runs?branch=main&event=schedule&created=%3E%3D{s.HISTORY}&per_page=100&page=1"

def previous_get(*entries):
    rows = {}
    for n, jobs, artifacts in entries:
        rows[f"actions/runs/{n}/jobs?per_page=100"], rows[f"actions/runs/{n}/artifacts?per_page=100"] = data(jobs, artifacts)
    return endpoint(rows)

class LatestE55C(unittest.TestCase):
    def test_select_latest_success_skip_explicit_failure(self):
        selected, skipped = s.choose_previous([run(3), run(2), run(1)],
            previous_get((3, [job(3, "failure")], []), (2, [job(2)], [artifact(2)])))
        self.assertEqual(selected[2]["id"], 202)
        self.assertEqual(skipped, [3])

    def test_failed_job_with_collection_is_ambiguous(self):
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            s.choose_previous([run(2)], previous_get((2, [job(2,"failure")], [artifact(2)])))

    def test_expired_latest_never_falls_back(self):
        with self.assertRaisesRegex(ValueError, "expired"):
            s.choose_previous([run(2),run(1)], previous_get((2,[job(2)],[artifact(2,expired=True)])))

    def test_missing_success_never_falls_back(self):
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            s.choose_previous([run(2),run(1)], previous_get((2,[job(2)],[])))

    def test_wrong_artifact_origin(self):
        bad = artifact(2)
        bad["workflow_run"]["head_sha"] = "b"*40
        with self.assertRaisesRegex(ValueError, "origin"):
            s.choose_previous([run(2)], previous_get((2,[job(2)],[bad])))

    def test_wrong_job_origin(self):
        bad = job(2)
        bad["head_sha"] = "b"*40
        with self.assertRaisesRegex(ValueError, "origin"):
            s.choose_previous([run(2)], previous_get((2,[bad],[artifact(2)])))

    def test_history_current_and_order(self):
        rows = [run(3),run(1),run(4,display_title="Other"),run(2)]
        get = endpoint({history_path():{"total_count":4,"workflow_runs":rows}})
        self.assertEqual([x["id"] for x in s.previous_runs(run(3),get)], [2,1])

    def test_history_incomplete_or_wrong_attempt(self):
        for rows, count in [([run(3)],2),([run(3),run(2,run_attempt=2)],2),([run(2)],1)]:
            with self.assertRaises(ValueError):
                s.previous_runs(run(3),endpoint({history_path():{"total_count":count,"workflow_runs":rows}}))

    def test_bad_zip_does_not_restore(self):
        a = artifact(2,size_in_bytes=3,digest="sha256:"+"0"*64)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"prior"
            with self.assertRaisesRegex(ValueError,"ZIP integrity"):
                s.restore_scheduled((run(2),job(2),a),out,endpoint({"actions/artifacts/202/zip":b"bad"}))
            self.assertFalse(out.exists())

    def test_initial_seed_only_if_no_successful_run(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(s,"restore",return_value={"artifactId":s.SEED}) as seed, \
             patch.object(s,"validated_dependency",return_value=Path(tmp)), patch.object(s,"digest",return_value="a"*64):
            out=Path(tmp)/"prior"
            result=s.restore_latest(run(3),out,endpoint({history_path():{"total_count":1,"workflow_runs":[run(3)]}}))
            self.assertEqual(result["selection"],"reviewed_initial_seed")
            seed.assert_called_once()

if __name__ == "__main__":
    unittest.main()

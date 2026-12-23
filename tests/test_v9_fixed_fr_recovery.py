import copy
import os
import unittest
from unittest.mock import patch
from scripts import v9_fixed_fr_recovery as r

FAILED={"id":r.FAILED_RUN,"head_sha":r.FAILED_HEAD,"workflow_id":r.f.WORKFLOW,"head_branch":"main",
        "event":"schedule","display_title":r.f.TITLE,"repository":{"id":r.REPO_ID},"run_attempt":1,
        "status":"completed","conclusion":"failure","run_number":1021}
CURRENT={"id":123,"head_branch":"main","event":"workflow_dispatch","path":r.RECOVERY_PATH,
         "display_title":r.TITLE,"repository":{"id":r.REPO_ID},"run_attempt":1,"status":"in_progress"}
JOBS=[{"id":jid,"run_id":r.FAILED_RUN,"head_sha":r.FAILED_HEAD,"status":"completed","conclusion":"failure",
       "name":r.f.job_name(sid),"steps":[{"name":"Renew from last verified generation","conclusion":"failure"}]}
      for sid,jid in r.JOBS.items()]

class Recovery(unittest.TestCase):
    def setUp(self):
        self.failed=copy.deepcopy(FAILED)
        self.jobs=copy.deepcopy(JOBS)
        self.artifacts=[]
        self.schedule=[dict(FAILED)]
        self.manual=[dict(CURRENT)]
    def get(self,path):
        if path==f"actions/runs/{r.FAILED_RUN}":return self.failed
        if path.endswith("/jobs?per_page=100"):return {"total_count":len(self.jobs),"jobs":self.jobs}
        if path.endswith("/artifacts?per_page=100"):return {"total_count":len(self.artifacts),"artifacts":self.artifacts}
        if "event=schedule" in path:return {"workflow_runs":self.schedule}
        if "event=workflow_dispatch" in path:return {"total_count":len(self.manual),"workflow_runs":self.manual}
        raise AssertionError(path)
    def test_exact_failure(self):
        self.assertEqual(r.validate_failed(self.get)["id"],r.FAILED_RUN)
    def test_wrong_failed_sha(self):
        self.failed["head_sha"]="a"*40
        with self.assertRaisesRegex(ValueError,"recovery_failed_run_identity"):r.validate_failed(self.get)
    def test_successful_or_wrong_source_job_rejected(self):
        self.jobs[0]["conclusion"]="success"
        with self.assertRaisesRegex(ValueError,"recovery_failed_job_provenance"):r.validate_failed(self.get)
    def test_existing_completed_collection_rejected(self):
        self.artifacts=[{"id":3,"name":r.f.artifact_name("FR:belib")}]
        with self.assertRaisesRegex(ValueError,"recovery_failed_job_already_produced"):r.validate_failed(self.get)
    def test_newer_scheduled_run_rejected(self):
        self.schedule.insert(0,dict(FAILED,id=999,run_number=1022,status="in_progress"))
        with self.assertRaisesRegex(ValueError,"recovery_newer_fixed_schedule"):r.no_newer_fixed_schedule(FAILED,self.get)
    def test_other_titles_do_not_interfere(self):
        self.schedule.insert(0,dict(FAILED,id=999,run_number=1022,display_title="V9 REVE bounded stream"))
        r.no_newer_fixed_schedule(FAILED,self.get)
    def test_history_missing_rejected(self):
        self.schedule=[]
        with self.assertRaisesRegex(ValueError,"recovery_failed_schedule_not_visible"):r.no_newer_fixed_schedule(FAILED,self.get)
    def test_duplicate_recovery_rejected(self):
        self.manual.append(dict(CURRENT,id=999,status="completed"))
        with self.assertRaisesRegex(ValueError,"recovery_already_attempted"):r.no_other_recovery(CURRENT,self.get)
    def test_single_manual_allowed(self):r.no_other_recovery(CURRENT,self.get)
    def test_identity_does_not_allow_rerun_or_wrong_workflow(self):
        self.assertTrue(r.current_identity(CURRENT))
        for bad in [dict(CURRENT,run_attempt=2),dict(CURRENT,path=".github/workflows/v9-scheduled.yml"),
                    dict(CURRENT,event="schedule"),dict(CURRENT,head_branch="other")]:
            self.assertFalse(r.current_identity(bad))
    def test_no_provider_without_context(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaisesRegex(ValueError,"recovery_context"):
                r.execute("FR:belib",None,get=lambda path: self.fail("unexpected network"))

if __name__=="__main__":unittest.main()

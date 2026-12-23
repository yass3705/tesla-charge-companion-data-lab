import copy
import unittest
from scripts import v9_fixed_core_scheduled as f

SID="FR:fixed_tariff_core"
NAME=f.artifact_name(SID)
SHA="a"*64
CURRENT={"id":5,"run_number":5,"run_attempt":1,"workflow_id":f.WORKFLOW,"head_branch":"main",
         "event":"schedule","display_title":f.TITLE,"repository":{"id":f.REPO_ID},
         "status":"completed","head_sha":"c"*40,"created_at":"2026-12-23T00:00:00Z"}
RUN=dict(CURRENT,id=4,run_number=4,run_attempt=2,created_at="2026-12-03T00:00:00Z")
JOB={"id":81,"run_id":4,"head_sha":RUN["head_sha"],"name":f.job_name(SID),"run_attempt":2,
     "status":"completed","conclusion":"success","steps":[{"name":"Retain verified generation","status":"completed","conclusion":"success"}]}
ART={"id":91,"name":NAME,"expired":False,"digest":"sha256:"+SHA,"size_in_bytes":123,
     "workflow_run":{"id":4,"repository_id":f.REPO_ID,"head_sha":RUN["head_sha"],"head_branch":"main"}}
LOG=(f"t SHA256 digest of uploaded artifact zip is {SHA}\n"
     "t Finalizing artifact upload\n"
     f"t Artifact {NAME}.zip successfully finalized. Artifact ID 91\n"
     f"t Artifact {NAME} has been successfully uploaded! Final size is 123 bytes. Artifact ID is 91\n").encode()

class History(unittest.TestCase):
    def setUp(self):
        self.run=copy.deepcopy(RUN)
        self.jobs={2:[copy.deepcopy(JOB)],1:[dict(JOB,id=80,run_attempt=1,conclusion="failure")]}
        self.arts=[copy.deepcopy(ART)]
        self.logs={81:LOG,80:LOG}
    def get(self,path,*,binary=False):
        if "/runs?branch=main&" in path:
            return {"workflow_runs":[CURRENT,self.run]}
        if "/attempts/" in path:
            attempt=int(path.split("/attempts/")[1].split("/")[0])
            rows=self.jobs[attempt]
            return {"total_count":len(rows),"jobs":rows}
        if path.endswith("/jobs?per_page=100"):
            return {"total_count":len(self.jobs[1]),"jobs":self.jobs[1]}
        if "/artifacts?" in path:
            return {"total_count":len(self.arts),"artifacts":self.arts}
        if path.endswith("/logs"):
            return self.logs[int(path.split("/")[2])]
        raise AssertionError(path)
    def test_exact_attempt_and_upload(self):
        self.assertEqual(f.latest(CURRENT,SID,self.get)[1]["id"],81)
    def test_previous_success_when_retry_failed(self):
        self.jobs[2][0]["conclusion"]="failure"
        self.jobs[1][0].update(conclusion="success")
        self.assertEqual(f.latest(CURRENT,SID,self.get)[1]["id"],80)
    def test_retry_omits_successful_sibling(self):
        self.jobs[2]=[]
        self.jobs[1][0].update(conclusion="success")
        self.assertEqual(f.latest(CURRENT,SID,self.get)[1]["id"],80)
    def test_failure_only_allows_older_history(self):
        self.jobs[2][0]["conclusion"]="failure"
        self.assertIsNone(f.latest(CURRENT,SID,self.get))
    def test_wrong_attempt_rejected(self):
        self.jobs[2][0]["run_attempt"]=1
        with self.assertRaisesRegex(ValueError,"source_job_attempt"):f.latest(CURRENT,SID,self.get)
    def test_wrong_origin_rejected(self):
        self.jobs[2][0]["head_sha"]="d"*40
        with self.assertRaisesRegex(ValueError,"source_job_provenance"):f.latest(CURRENT,SID,self.get)
    def test_wrong_artifact_id_rejected(self):
        self.arts[0]["id"]=92
        with self.assertRaisesRegex(ValueError,"retry_artifact_upload_proof"):f.latest(CURRENT,SID,self.get)
    def test_wrong_digest_rejected(self):
        self.arts[0]["digest"]="sha256:"+"b"*64
        with self.assertRaisesRegex(ValueError,"retry_artifact_upload_proof"):f.latest(CURRENT,SID,self.get)
    def test_no_upload_step_rejected(self):
        self.jobs[2][0]["steps"]=[]
        with self.assertRaisesRegex(ValueError,"retry_upload_step"):f.latest(CURRENT,SID,self.get)
    def test_non_success_artifact_rejected(self):
        self.arts[0]["expired"]=True
        with self.assertRaisesRegex(ValueError,"last_good_unavailable"):f.latest(CURRENT,SID,self.get)
    def test_duplicate_artifacts_rejected(self):
        self.arts.append(dict(ART,id=92))
        with self.assertRaisesRegex(ValueError,"last_good_unavailable"):f.latest(CURRENT,SID,self.get)
    def test_wrong_log_sequence_rejected(self):
        self.logs[81]=LOG.replace(b"Finalizing artifact upload",b"unrelated step")
        with self.assertRaisesRegex(ValueError,"retry_artifact_upload_proof"):f.latest(CURRENT,SID,self.get)
    def test_rerun_current_not_allowed(self):
        with self.assertRaisesRegex(ValueError,"current_run_identity"):f.latest(dict(CURRENT,run_attempt=2),SID,self.get)
    def test_incomplete_prior_not_skipped(self):
        self.run["status"]="in_progress"
        with self.assertRaisesRegex(ValueError,"prior_run_identity"):f.latest(CURRENT,SID,self.get)
    def test_exact_reviewed_anchor_without_log_permission(self):
        run=dict(RUN,id=47041317903,head_sha="a34c4da87534d39bd112fc8ea1d4a11161cf27d8")
        j=dict(JOB,id=146999019682,run_id=run["id"],head_sha=run["head_sha"])
        a=dict(ART,id=15687669464,digest="sha256:81dbaf5f5e02774abbd8ca30c5fad0761660aa0a0b6b43499923b22fef206649",size_in_bytes=10168)
        def no_log(*args,**kwargs):raise AssertionError("historical log not requested")
        f.verify_rerun_artifact(run,j,a,SID,no_log)
        a["id"]+=1
        with self.assertRaisesRegex(ValueError,"reviewed_rerun_anchor_mismatch"):
            f.verify_rerun_artifact(run,j,a,SID,no_log)
    def test_first_attempt_unchanged(self):
        self.run["run_attempt"]=1
        self.jobs[1][0].update(conclusion="success")
        self.logs={}
        self.assertEqual(f.latest(CURRENT,SID,self.get)[1]["id"],80)

if __name__=="__main__":unittest.main()

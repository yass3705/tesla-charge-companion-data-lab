import hashlib,io,json,sys,unittest,zipfile
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import v9_ionity_cooldown as c
NOW=datetime(2026,12,23,15,tzinfo=timezone.utc)
def receipt(reason="provider_rate_limited",until="2026-12-24T15:00:00+00:00"):
    rows=[{"country":"FR","status":"failed","reason":reason,"retryAfterUntil":until}]+[{"country":x,"status":"not_attempted_shared_provider_stop"} for x in ("IT","DE","GB")]
    return {"schemaVersion":1,"source":"FR:ionity_direct_family","status":"partial_review_only","publication":False,"checkedAt":"2026-12-23T12:00:00+00:00","countries":rows}
def run(id):
    return {"id":id,"repository":{"id":c.REPO_ID},"head_branch":"main","path":".github/workflows/v9-scheduled.yml","workflow_id":425938005,"run_attempt":1,"event":"schedule","status":"completed","head_sha":"a"*40}
class CooldownTests(unittest.TestCase):
    def test_wait(self):
        self.assertEqual(c.decision(receipt(),NOW),"retry_after_pending")
        self.assertEqual(c.decision(receipt(until="2026-12-23T14:00:00+00:00"),NOW),"allowed")
    def test_refusal_and_unknown_window(self):
        self.assertEqual(c.decision(receipt("provider_refused",None),NOW),"provider_refused_review_required")
        self.assertEqual(c.decision(receipt(until=None),NOW),"rate_limit_no_window_review_required")
        self.assertEqual(c.decision(receipt(until="unbounded_review_required"),NOW),"retry_after_unbounded")
    def test_no_prior_and_replayed_verified_archive(self):
        self.assertEqual(c.check(run(2),lambda *_args,**_kw:{"artifacts":[],"total_count":0},NOW),"allowed")
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:z.writestr("receipt.json",json.dumps(receipt()))
        raw=b.getvalue()
        artifact={"name":c.ART,"id":18,"workflow_run":{"id":1,"head_branch":"main","head_sha":"a"*40,"repository_id":c.REPO_ID},"created_at":"2026-12-23T12:00:01Z","expired":False,"size_in_bytes":len(raw),"digest":"sha256:"+hashlib.sha256(raw).hexdigest()}
        job={"name":c.JOB,"run_id":1,"head_sha":"a"*40,"status":"completed","conclusion":"failure","steps":[{"name":c.STEP,"conclusion":"success"}]}
        def get(path,**kw):
            if path.startswith("actions/artifacts?"):return {"artifacts":[artifact],"total_count":1}
            if path=="actions/runs/1":return run(1)
            if path.startswith("actions/runs/1/attempts/1/jobs"):return {"jobs":[job],"total_count":1}
            if path=="actions/artifacts/18/zip":return raw
            raise AssertionError(path)
        self.assertEqual(c.check(run(2),get,NOW),"retry_after_pending")
        job["steps"][0]["conclusion"]="failure"
        with self.assertRaisesRegex(ValueError,"ionity_prior_upload"):c.check(run(2),get,NOW)
if __name__=="__main__":unittest.main()

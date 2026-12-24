import sys,unittest
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.v9_bump_scheduled import SUPERSEDED,classify_failure,decide
from v9_rebuild.failure_diagnostics import process_failure
def diag(stderr):
    e=RuntimeError("outer")
    e.bounded_bump_diagnostic=process_failure(SimpleNamespace(returncode=1,stdout="",stderr=stderr))
    return e
CURRENT={"created_at":"2026-12-24T08:00:00Z"}
class BumpCheckpointDecision(unittest.TestCase):
    def test_reviewed_state_is_replaced_once(self):
        p={**SUPERSEDED,"resumeEligible":False,"generationStartedAt":"2026-12-23T15:10:28Z"}
        for day in ("2026-12-25","2026-12-28"):
            self.assertEqual(decide({"created_at":day+"T08:00:00Z"},p),"fresh")
        for k,v in (("checkpointSha256","a"*64),("runId",1),("notBefore",9),("failureKind","graphql_error_review")):
            self.assertEqual(decide(CURRENT,{**p,k:v}),"skip_review_hold")
        done={"status":"complete","generationStartedAt":"2026-12-25T08:00:00Z"}
        self.assertEqual(decide({"created_at":"2026-12-26T08:00:00Z"},done),"skip_recent_complete")
    def test_classified_lines_are_the_real_raises(self):
        root=Path(__file__).resolve().parents[1];src=(root/"scripts/v9_bump_scheduled.py").read_text()
        for name,text in (("bump_graphql_national_tariffs.py","map incomplete"),("bump_graphql_national_tariffs.py","tariff phase incomplete"),("bump_tcc_ready_france.py","Variable tariff parser failures")):
            rows=(root/"scripts"/name).read_text().splitlines()
            n=[i for i,l in enumerate(rows,1) if "raise RuntimeError(" in l and text in l]
            self.assertEqual(len(n),1);self.assertIn(f'("{name}",{n[0]},"main")',src)
    def test_unknown_wording_is_named_and_held(self):
        proof=classify_failure(diag('  File "scripts/bump_tcc_ready_france.py", line 192, in main\nRuntimeError: x'),{"notBefore":0})
        self.assertEqual((proof["failureKind"],proof["resumeEligible"]),("tariff_wording_review",False))
    def test_ordinary_incomplete_retains_scope(self):
        e=diag('  File "scripts/bump_graphql_national_tariffs.py", line 443, in main\nRuntimeError: arbitrary raw content')
        proof=classify_failure(e,{"notBefore":0})
        self.assertEqual(proof["failureKind"],"tariff_units_incomplete")
        self.assertTrue(proof["resumeEligible"])
        self.assertNotIn("arbitrary",str(proof))
        p={"status":"checkpoint","generationStartedAt":"2026-12-23T15:10:28Z","notBefore":0,**proof}
        self.assertEqual(decide(CURRENT,p),"resume")
    def test_refusal_quota_and_unknown(self):
        stop=classify_failure(diag("HTTP Error 403:"),{"notBefore":9999999999});self.assertFalse(stop["resumeEligible"])
        wait=classify_failure(diag("HTTP Error 429:"),{"notBefore":9999999999});self.assertTrue(wait["resumeEligible"])
        self.assertEqual(decide(CURRENT,{"status":"checkpoint","generationStartedAt":"2026-12-23T15:10:28Z","notBefore":9999999999,**wait}),"skip_cooldown")
        self.assertFalse(classify_failure(diag("RuntimeError: not typed"),{"notBefore":0})["resumeEligible"])
        self.assertFalse(classify_failure(diag('  File "scripts/bump_graphql_national_tariffs.py", line 288, in __init__'),{"notBefore":0})["resumeEligible"])
if __name__=="__main__":unittest.main()

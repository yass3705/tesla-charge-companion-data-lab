import sys,unittest
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.v9_bump_scheduled import classify_failure,decide
from v9_rebuild.failure_diagnostics import process_failure
def diag(stderr):
    e=RuntimeError("outer")
    e.bounded_bump_diagnostic=process_failure(SimpleNamespace(returncode=1,stdout="",stderr=stderr))
    return e
CURRENT={"created_at":"2026-12-24T08:00:00Z"}
class BumpCheckpointDecision(unittest.TestCase):
    def test_exact_legacy_checkpoint(self):
        p={"status":"checkpoint","runId":51365100299,"headSha":"a4dfaef6ce7921f667377a0644bbb6f144fe4f29","checkpointSha256":"dcd015511b66cb954f2e46a39c203d963454714c9703e12ba2bf496b7c751c5b","notBefore":0,"generationStartedAt":"2026-12-23T15:10:28Z"}
        self.assertEqual(decide(CURRENT,p),"resume")
        p["checkpointSha256"]="a"*64
        self.assertEqual(decide(CURRENT,p),"skip_review_hold")
    def test_ordinary_incomplete_retains_scope(self):
        e=diag('  File "scripts/bump_graphql_national_tariffs.py", line 425, in main\nRuntimeError: arbitrary raw content')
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

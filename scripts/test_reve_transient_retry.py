from datetime import datetime, timedelta, timezone
import unittest

from scripts.reve_transient_retry import plan

NOW = datetime(2026, 12, 8, 21, 0, tzinfo=timezone.utc)

def fixture(status=503, exit_code=0):
    rec = dict(state="supplier_error", runId=17, published=False)
    report = dict(mode="collect", integrationStatus="PRE_INTEGRATION_ONLY",
                  stoppedAfterError=True, hardRequestLimit=5, requestsAttempted=2, requestsSucceeded=1,
                  requests=[dict(status=200), dict(status=status, stream="tariffs", page=8,
                             endpoint="/connectors/tariffs", headers={},
                             error=dict(transportExitCode=exit_code, responseIsArray=False))],
                  generatedAt=(NOW + timedelta(seconds=5)).isoformat(), stateAfter=dict(complete=False,
                  nextTariffPage=8, nextStatusPage=4, quotaUntil=(NOW+timedelta(hours=1,minutes=2)).isoformat(),
                  cooldownUntil=None))
    return rec, report, dict(id=17, created_at=NOW.isoformat())

class Retry(unittest.TestCase):
    def test_exact_cursor_after_503_and_timeout(self):
        for status, exit_code in [(503,0),(0,28)]:
            rec,r,run=fixture(status,exit_code)
            self.assertEqual(plan(rec,r,run,NOW+timedelta(hours=1)).kind,"wait")
            d=plan(rec,r,run,NOW+timedelta(hours=1,minutes=2))
            self.assertEqual((d.kind,d.cursor),("retry",("tariffs",8)))

    def test_503_retry_after_and_cooldown_are_respected(self):
        rec,r,run=fixture()
        r["requests"][-1]["headers"]["retry-after"]="7200"
        self.assertEqual(plan(rec,r,run,NOW+timedelta(hours=2)).kind,"wait")
        d=plan(rec,r,run,NOW+timedelta(hours=2,minutes=2))
        self.assertEqual(d.retry_at,NOW+timedelta(hours=2,minutes=2))
        r["stateAfter"]["cooldownUntil"]=(NOW+timedelta(hours=3)).isoformat()
        self.assertEqual(plan(rec,r,run,NOW+timedelta(hours=2,minutes=59)).kind,"wait")

    def test_429_401_403_integrity_and_repeated_failure_do_not_use_retry_lane(self):
        when=NOW+timedelta(hours=4)
        for status,c in [(401,0),(403,0),(429,0),(200,0),(0,6)]:
            self.assertEqual(plan(*fixture(status,c),when).kind,"blocked")
        rec,r,run=fixture()
        rec["retryOf"]=16
        self.assertEqual(plan(rec,r,run,when).kind,"blocked")
        del rec["retryOf"]
        r["stateAfter"]["nextTariffPage"]=7
        self.assertEqual(plan(rec,r,run,when).kind,"blocked")

if __name__=="__main__":
    unittest.main()

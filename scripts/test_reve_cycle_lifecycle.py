from datetime import datetime, timedelta, timezone
import unittest
from reve_cycle_lifecycle import KEY_STOP, START_PARENT, START_GENERATION, decision

NOW = datetime(2026, 12, 16, 11, tzinfo=timezone.utc)
PARENT = {"updated_at": "2026-12-16T08:40:42Z"}
START = {"runId": START_PARENT, "generation": START_GENERATION, "state": "supplier_error"}

class TestCycle(unittest.TestCase):
    def test_exact_bootstrap(self):
        self.assertEqual(decision(START, PARENT, {}, NOW), "restart")
        self.assertEqual(decision(dict(START, generation="bad"), PARENT, {}, NOW), "legacy")
    def test_quota_and_retry_after(self):
        self.assertEqual(decision(START, PARENT, {}, NOW.replace(hour=9, minute=40)), "wait")
        self.assertEqual(decision(START, PARENT, {"cooldownUntil": "2026-12-16T11:01:00Z"}, NOW), "wait")
    def test_expiry(self):
        self.assertEqual(decision(START, PARENT, {}, KEY_STOP-timedelta(minutes=1)), "expired")
    def test_continuous(self):
        self.assertEqual(decision({"cycleId": 2}, PARENT, {}, NOW), "advance")
        self.assertEqual(decision({"cycleId": 2}, PARENT, {"complete": True}, NOW), "restart")
        self.assertEqual(decision({"cycleId": 2}, PARENT, {"reconciliationRequired": True}, NOW), "restart")
        self.assertEqual(decision(None, None, {}, NOW), "unverified")

if __name__ == "__main__":
    unittest.main()

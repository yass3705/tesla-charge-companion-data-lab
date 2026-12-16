from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit
import unittest
from reve_incremental_window import plan

NOW = datetime(2026, 12, 16, 9, tzinfo=timezone.utc)
RECEIPT = {"source":"REVE", "country":"ES", "stream":"status",
           "coverageVerified":True, "evidenceKind":"exact_eligible_identities", "evidenceSha256":"a"*64,
           "verifiedThrough":"2026-12-14T23:00:00+01:00", "observedAt":"2026-12-16T08:30:00Z"}

class TestWindow(unittest.TestCase):
    def test_from_provider_not_run_time(self):
        p = plan(RECEIPT, "status", NOW)
        self.assertEqual(parse_qs(urlsplit(p["request"]).query)["date_from"], ["2026-12-13T22:00:00Z"])
        self.assertFalse(p["advancesCoverage"])
    def test_no_scope_inheritance(self):
        with self.assertRaises(ValueError):
            plan(RECEIPT, "tariff", NOW)
    def test_run_only_rejected(self):
        with self.assertRaises(ValueError):
            plan(dict(RECEIPT, evidenceKind="run_time_only"),"status",NOW)
    def test_unverified_partial_rejected(self):
        with self.assertRaises(ValueError):
            plan(dict(RECEIPT, coverageVerified=False),"status",NOW)
    def test_impossible_dates_rejected(self):
        for bad in ("2026-12-16T09:30:00Z", "2026-12-14T09:00:00"):
            with self.assertRaises(ValueError):
                plan(dict(RECEIPT, observedAt=bad),"status",NOW)

if __name__ == "__main__":
    unittest.main()

from unittest import TestCase, main

from reve_identity_coverage import audit


def ref(time, tariffs, statuses, scope="fixture", consistency="point_in_time"):
    return {"schemaVersion": 1, "source": "REVE", "country": "ES", "scopeId": scope,
            "capturedAt": time, "consistency": consistency,
            "expectedIdentities": {"tariff": tariffs, "status": statuses}}


class TestCoverage(TestCase):
    def setUp(self):
        self.start = ref("2026-12-14T08:00:00+00:00", ["A", "B"], ["id:1", "id:2"])
        self.end = ref("2026-12-16T08:00:00+00:00", ["A", "C"], ["id:1", "id:3"])

    def test_equal_counts_can_hide_a_missing_identity(self):
        got = audit(self.start, {"tariff": ["A", "C"], "status": ["id:1", "id:2"]},
                    announced={"tariff": 2})
        self.assertEqual(got["streams"]["tariff"]["supplierCountDelta"], 0)
        self.assertEqual(got["streams"]["tariff"]["referenceNotObserved"], 1)
        self.assertEqual(got["streams"]["tariff"]["observedOutsideReference"], 1)

    def test_distinguishes_changes_from_missing_stable_ids(self):
        got = audit(self.start, {"tariff": ["A", "B", "C"], "status": ["id:2"]}, self.end)
        self.assertEqual(got["streams"]["tariff"]["referenceOnly"], 1)
        self.assertEqual(got["streams"]["tariff"]["comparisonOnly"], 1)
        self.assertEqual(got["streams"]["tariff"]["comparisonNotObserved"], 0)
        self.assertEqual(got["streams"]["status"]["listedInBothNotObserved"], 1)
        self.assertEqual(got["streams"]["status"]["comparisonOnlyNotObserved"], 1)

    def test_equal_opaque_identity_spelling_is_required(self):
        got = audit(self.start, {"tariff": ["a", "B"], "status": ["evse:1", "id:2"]})
        self.assertEqual(got["streams"]["tariff"]["referenceNotObserved"], 1)
        self.assertEqual(got["streams"]["status"]["referenceNotObserved"], 1)

    def test_rejects_mixed_scope_and_reversed_dates(self):
        observed = self.start["expectedIdentities"]
        with self.assertRaises(ValueError):
            audit(self.end, observed, self.start)
        with self.assertRaises(ValueError):
            audit(self.start, observed, dict(self.end, scopeId="different"))

    def test_rejects_ambiguous_inventory(self):
        with self.assertRaises(ValueError):
            audit(self.start, {"tariff": ["A", "A"], "status": ["id:2"]})
        with self.assertRaises(ValueError):
            audit(dict(self.start, capturedAt="2026-12-14"), self.start["expectedIdentities"])
        with self.assertRaises(ValueError):
            audit(dict(self.start, expectedIdentities={"tariff": [], "status": ["id:2"]}),
                  self.start["expectedIdentities"])

    def test_rolling_inventory_is_not_upgraded_to_snapshot(self):
        got = audit(dict(self.start, consistency="rolling"), self.start["expectedIdentities"])
        self.assertEqual(got["referenceConsistency"], "rolling")
        self.assertNotIn("complete", got)


if __name__ == "__main__":
    main()

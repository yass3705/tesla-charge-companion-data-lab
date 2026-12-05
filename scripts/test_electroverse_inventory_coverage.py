import unittest
from electroverse_inventory_coverage import coverage


class InventoryCoverageTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {"tileCount": 1, "generatedAt": "2026-12-05",
                         "allIds": ["aldi", "known", "failure"], "tiles": {"1": {"ids": ["known", "aldi", "failure"]}}}
        self.cached = {"known": {"electroverseLocationPk": "known", "tariff": {"evses": [{"physicalReference": "P", "connectors": [{}]}]}},
                       "last-good": {"electroverseLocationPk": "last-good"}}

    def test_inventory_remains_visible_without_mapping(self):
        r = coverage(self.manifest, [{"electroverseLocationPk": "known"}], self.cached,
                     [{"pk": "failure"}], ["aldi"])
        self.assertEqual(r["inventory_location_ids"], 3)
        self.assertEqual(r["inventory_by_detail_stage"], {"detail_cached":1, "raw_only_without_cached_detail":1, "attempt_failed_or_deferred":1})
        self.assertFalse(r["raw_reference_witnesses"]["aldi"]["in_existing_match_list"])
        self.assertEqual(r["cached_locations_not_in_inventory"], 1)
        self.assertFalse(r["labeled_full_tariff_collection"])

    def test_rejects_missing_inventory_and_relabelled_cache(self):
        modified = dict(self.manifest, allIds=["known", "failure"])
        with self.assertRaisesRegex(ValueError, "tile IDs"):
            coverage(modified, [], self.cached)
        with self.assertRaisesRegex(ValueError, "identity disagree"):
            coverage(self.manifest, [], {"another": self.cached["known"]})

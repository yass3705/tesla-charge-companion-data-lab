import copy
import json
from pathlib import Path
import tempfile
import unittest

from scripts.audit_g5_international_scope import group_disposition, nl_identity_sample, PINS, read_pinned

REPORT = Path(__file__).resolve().parents[1] / "reports" / "emsp-pilots"
GPS = "electroverse-uk-allowed-validation.json"
NL = "electra-nl-allowed-validation.json"


class ScopeTests(unittest.TestCase):
    def setUp(self):
        rows = read_pinned(REPORT, GPS, PINS[GPS])["targets"]
        self.groups = {x["electroversePk"]: x for row in rows for x in row["gpsGroups"]}

    def test_exact_has_priority(self):
        decision = group_disposition(self.groups["4064134"])
        self.assertEqual(decision["disposition"], "EXACT_PATH_ONLY")
        self.assertEqual(decision["aliasesCreated"], 0)

    def test_mfg_candidate_keeps_operator_and_billing_unproved(self):
        decision = group_disposition(self.groups["4011325"])
        self.assertEqual(decision["disposition"], "TECHNICAL_GROUP_ONLY_OPERATOR_EVIDENCE_MISSING")
        self.assertEqual(decision["checks"]["supplierTariffLayers"], "PASS")
        self.assertEqual(decision["checks"]["independentOperatorEvidence"], "MISSING")
        self.assertEqual(decision["checks"]["payableAmountG6"], "NOT_EVALUATED")
        self.assertEqual(decision["offersCreated"], 0)

    def test_fully_reviewed_homogeneous_group_does_not_create_alias_or_price(self):
        g = self.groups["4011325"]
        self.assertEqual(group_disposition(g, reviewed_operator=True)["disposition"],
                         "HOLD_UNPROVEN_SITE_COMPETITION")
        result = group_disposition(g, reviewed_operator=True, complete_site_inventory=True)
        self.assertEqual(result["disposition"], "REVIEWED_GROUP_SCOPE_ONLY_NO_INDIVIDUAL_ALIAS_OR_PRICE")
        self.assertEqual(result["checks"]["payableAmountG6"], "NOT_EVALUATED")
        self.assertEqual(result["offersCreated"], 0)
        self.assertEqual(result["aliasesCreated"], 0)

    def test_source_ev_real_price_conflict_even_if_old_candidate_flag_is_true(self):
        src = self.groups["4550825"] | {"candidateUniformPrice": True, "priceLayersAgree": True}
        decision = group_disposition(src)
        self.assertEqual(decision["disposition"], "REJECTED_CONFLICTING_SUPPLIER_TARIFF_LAYERS")
        self.assertEqual(decision["checks"]["supplierTariffLayers"], "FAIL")

    def test_duplicate_partial_exact_geography_and_nonfinite_fail_closed(self):
        g = self.groups["4011325"]
        groups = [g | {"distanceM": 10.001}, g | {"distanceM": float("nan")},
                  g | {"uniqueNearbyGroup": False}, g | {"powerKw": -1},
                  g | {"electroverseEvseIds": [g["electroverseEvseIds"][0]] * 8}]
        for invalid in groups:
            with self.subTest(invalid=invalid):
                self.assertEqual(group_disposition(invalid)["disposition"],
                                 "REJECTED_GROUP_INVENTORY_OR_GEOMETRY")
        mixed = g | {"electroverseEvseIds": g["electroverseEvseIds"][:-1] + [g["cpoEvseIds"][0]], "exactIds": 1}
        self.assertEqual(group_disposition(mixed)["disposition"], "HOLD_PARTIAL_EXACT_GROUP")

    def test_missing_component_is_not_a_known_price_conflict(self):
        g = copy.deepcopy(self.groups["4011325"])
        g["electroversePricing"]["complexPricingDetail"]["restrictions"] = []
        decision = group_disposition(g)
        self.assertEqual(decision["checks"]["supplierTariffLayers"], "MISSING")
        self.assertEqual(decision["disposition"], "HOLD_INCOMPLETE_TARIFF_SCOPE")

    def test_dutch_prices_materially_separate_from_identity(self):
        report = read_pinned(REPORT, NL, PINS[NL])
        rows = nl_identity_sample(report)
        self.assertEqual({r["evse"] for r in rows}, {"NLLMSE1000055828*1","NLLMSE1000055829*1"})
        self.assertTrue(all(r["offersCreated"] == 0 and "PAYABLE_AMOUNT_NOT_PROVED" in r["disposition"] for r in rows))
        report["validatedSample"][1]["evseId"] = report["validatedSample"][0]["evseId"]
        with self.assertRaises(ValueError):
            nl_identity_sample(report)

    def test_tampering_is_refused_before_interpretation(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / GPS).write_text(json.dumps({}))
            with self.assertRaisesRegex(ValueError, "Unexpected archived bytes"):
                read_pinned(root, GPS, PINS[GPS])

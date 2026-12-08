import copy
import unittest

from scripts.reve_structured_candidate import normalize
from scripts.reve_admission_candidate import stage


def data():
    snap = "data/reve-v2/raw/example"
    c = {"id": "p1", "standard": "IEC_62196_T2_COMBO", "power_type": "DC",
         "max_electric_power": 50000, "tariffs": [{"unchecked": "not imported"}],
         "provenance": {"source": "REVE", "snapshot": snap, "location_id": "site",
                        "evse_id": "ES*AAA*E001", "connector_id": "p1"}}
    return [{"schemaVersion": 1, "country": "ES", "source": "REVE", "policy": "REVE-only",
             "generatedAt": "2026-09-27T00:00:00Z", "snapshot": snap,
             "shard": {"index": 1, "size": 500, "total": 1},
             "stations": [{"id": "site", "owner": {"name": "Operador"},
                           "coordinates": {"latitude": "40.3", "longitude": "-3.6"},
                           "evses": [{"evse_id": "ES*AAA*E001", "connectors": [c]}]}]}]


class TestStructured(unittest.TestCase):
    def test_exact_and_no_tariff(self):
        src = data()
        cons = src[0]["stations"][0]["evses"][0]["connectors"]
        p = copy.deepcopy(cons[0])
        p["id"] = p["provenance"]["connector_id"] = "p2"
        cons.append(p)
        out = normalize(src, artifact_sha256="b" * 64)
        self.assertEqual({c["officialConnectorId"] for c in out["connectors"]}, {"p1", "p2"})
        self.assertEqual({c["powerKw"] for c in out["connectors"]}, {50})
        self.assertEqual(out["offers"], [])
        self.assertEqual(out, normalize(src, artifact_sha256="b" * 64))

    def test_real_identity_scope_for_admission(self):
        src = normalize(data(), artifact_sha256="b" * 64)
        receipt = {"runId": 15, "generation": "f" * 64}
        component = {"type": "ENERGY", "vat": 21, "price": "0.30", "step_size": 1}
        tariffs = {"p1": {"evse_id": "internal", "tariffs": [
            {"currency": "EUR", "elements": [{"price_components": [component]}]}]}}
        statuses = {"id:internal": {"id": "internal", "evse_id": "ES*AAA*E001"}}
        out, reasons = stage(receipt, tariffs, statuses, src, source_contract_price_excludes_vat=True)
        self.assertEqual(reasons, {"p1": "simple_energy_validated"})
        self.assertEqual(out["offers"][0]["scope"]["connectorId"], src["connectors"][0]["id"])
        self.assertEqual(out["offers"][0]["calculationStatus"], "not_evaluated")
        statuses["id:internal"]["evse_id"] = "ES*AAA*E002"
        rejected, reasons = stage(receipt, tariffs, statuses, src, source_contract_price_excludes_vat=True)
        self.assertEqual(reasons, {"p1": "connector_evse_unproven"})
        self.assertEqual(rejected, src)

    def test_crossed_identity_duplicate_and_incomplete(self):
        for case in ("foreign", "duplicate", "incomplete"):
            with self.subTest(case=case), self.assertRaises(ValueError):
                src = data()
                cons = src[0]["stations"][0]["evses"][0]["connectors"]
                if case == "foreign":
                    cons[0]["provenance"]["evse_id"] = "ES*AAA*E002"
                elif case == "duplicate":
                    cons.append(copy.deepcopy(cons[0]))
                else:
                    src[0]["shard"]["total"] = 2
                normalize(src, artifact_sha256="b" * 64)

if __name__ == "__main__":
    unittest.main()

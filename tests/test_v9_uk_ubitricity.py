"""Offline V9 migration checks using archived UK Ubitricity shapes and samples."""

import gzip
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from v9_rebuild.electroverse import ROOT
from v9_rebuild.uk_ubitricity import run, validate_output


def fixture_payload():
    with gzip.open(ROOT / "data/national/uk_ubitricity_pcpr.json.gz", "rt") as stream:
        raw = json.load(stream)
    evidence = json.loads((ROOT / "data/operator_direct/ubitricity_uk_pcpr_payg_evidence.json").read_text())
    tariff_id = "f9c8695b565b8164e2a02029c4cc73f7"
    sample = evidence["tariffs"][tariff_id][0]
    locations = [location for location in raw["locations"] if any(
        evse.get("evse_id") == sample["evseId"] and any(
            str(connector.get("id")) == str(sample["connectorId"]) and tariff_id in connector.get("tariff_ids", [])
            for connector in evse.get("connectors", []))
        for evse in location.get("evses", []))]
    assert len(locations) == 1
    location = locations[0]
    location["evses"] = [evse for evse in location["evses"] if evse.get("evse_id") == sample["evseId"]]
    location["evses"][0]["connectors"] = [connector for connector in location["evses"][0]["connectors"]
                                            if str(connector.get("id")) == str(sample["connectorId"])]
    tariffs = [tariff for tariff in raw["tariffs"] if str(tariff.get("id")) == tariff_id]
    assert len(tariffs) == 1
    key = "|".join(map(str, (location["id"], sample["evseId"], sample["connectorId"], tariff_id)))
    return {"locations": [location], "tariffs": tariffs, "publicSamples": {key: sample}}


class UbitricityMigrationTests(unittest.TestCase):
    def test_archived_exact_connector_and_offline_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps(fixture_payload()))
            with mock.patch.dict(os.environ, {"UBITRICITY_PCPR_TOKEN": "fixture-token"}):
                run(out, fixture=fixture)
            staged = validate_output(out)
            self.assertEqual(len(staged["sources"][0]["locations"]), 1)
            audit = json.loads((out / "reports/uk/ubitricity-pcpr-validation-latest.json").read_text())
            self.assertEqual(audit["pricedConnectors"], 1)

    def test_empty_snapshot_keeps_missing_price_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps({"locations": [], "tariffs": []}))
            with mock.patch.dict(os.environ, {"UBITRICITY_PCPR_TOKEN": "fixture-token"}):
                run(out, fixture=fixture)
            audit = json.loads((out / "reports/uk/ubitricity-pcpr-validation-latest.json").read_text())
            self.assertEqual(audit["status"], "no_exact_tariff_available")

    def test_identity_failures_are_reported_before_public_lookup(self):
        import copy
        from scripts.uk_ubitricity_pcpr_validate import validate_connector_identities
        from v9_rebuild.failure_diagnostics import contract_rows
        location = fixture_payload()["locations"][0]
        duplicate = copy.deepcopy(location)
        duplicate["id"] = "fixture-other-location"
        missing = copy.deepcopy(location)
        missing["id"] = "fixture-missing-identity"
        missing["evses"][0]["evse_id"] = None
        with tempfile.TemporaryDirectory() as tmp:
            events = Path(tmp) / "events.jsonl"
            with mock.patch.dict(os.environ, {"TCC_G2_DIAGNOSTIC_PATH": str(events)}):
                with self.assertRaisesRegex(ValueError, "duplicate or missing connector identity"):
                    validate_connector_identities([location, duplicate, missing])
            rows = contract_rows(events.read_text())
            self.assertTrue(any(r.get("reasonKind") == "duplicate_across_locations" and r.get("previousStationIndex") == 0 and r.get("stationIndex") == 1 for r in rows))
            self.assertTrue(any(r.get("reasonKind") == "missing_evse_id" and r.get("stationIndex") == 2 for r in rows))
            validate_connector_identities([location])

    def test_cross_location_conflict_quarantines_all_occurrences(self):
        import copy
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"out"
            fixture=Path(tmp)/"fixture.json"
            payload=fixture_payload()
            for suffix in ("one","two"):
                loc=copy.deepcopy(payload["locations"][0])
                loc["id"]="fixture-conflict-"+suffix
                loc["evses"][0]["evse_id"]="GB*UBI*E10015979"
                payload["locations"].append(loc)
            fixture.write_text(json.dumps(payload))
            with mock.patch.dict(os.environ,{"UBITRICITY_PCPR_TOKEN":"fixture-token"}):
                run(out,fixture=fixture)
            staged=validate_output(out)
            self.assertEqual([len(l["evses"]) for l in staged["sources"][0]["locations"]],[1,0,0])
            audit_path=out/"reports/uk/ubitricity-pcpr-validation-latest.json"
            audit=json.loads(audit_path.read_text())
            self.assertEqual(audit["rawConnectors"],3)
            self.assertEqual(audit["quarantinedConnectors"],2)
            self.assertEqual(audit["pricedConnectors"],1)
            self.assertEqual(len(audit["quarantinedEvseOccurrences"]),2)
            audit["quarantinedEvseOccurrences"].pop()
            audit_path.write_text(json.dumps(audit))
            with self.assertRaisesRegex(ValueError,"quarantine audit"):
                validate_output(out)

    def test_corrupt_output_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps({"locations": [], "tariffs": []}))
            with mock.patch.dict(os.environ, {"UBITRICITY_PCPR_TOKEN": "fixture-token"}):
                run(out, fixture=fixture)
            (out / "data/national/uk_ubitricity_v9.json.gz").write_bytes(b"bad")
            with self.assertRaises((OSError, gzip.BadGzipFile)):
                validate_output(out)


if __name__ == "__main__":
    unittest.main()

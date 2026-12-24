"""Offline FR/IT/DE/GB execution of the existing IONITY Direct scripts."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from v9_rebuild.electroverse import ROOT
from v9_rebuild.ionity import output_path, run, validate_country, validate_output, failure_marker
from v9_rebuild.orchestrator import read_sources, run_source

sys.path.insert(0, str(ROOT / "scripts"))
import ionity_station_tariffs as eu  # noqa: E402
import ionity_station_tariffs_uk as uk  # noqa: E402


GEO = {"FR": (48, 2), "IT": (42, 12), "DE": (50, 8), "GB": (52, -1)}


def payloads(country: str):
    lat, lon = GEO[country]
    uid = f"archived-fixture-{country.lower()}"
    station = {"uuid": uid, "locationId": uid, "cpoIdentifier": "IONITY_CPO", "latitude": lat, "longitude": lon, "name": "IONITY fixture"}
    detail = {**station, "country": country, "connectors": [{"uuid": f"connector-{country}", "number": 1,
              "physicalReference": "01", "sourceEvseId": f"{country}*ION*E1", "maxPower": 350000, "type": "CCS",
              "adhocPrice": {"name": "IONITY DIRECT", "unit": "kWh", "amount": 0.83 if country == "GB" else 0.62,
                             "currency": "GBP" if country == "GB" else "EUR"}}]}
    return {"locations": [station]}, detail


class OfflineIonityRunner:
    def __init__(self, fail_country: str | None = None, reason: str | None = None):
        self.fail_country = fail_country
        self.reason=reason
        self.seen = []

    def __call__(self, command, **kwargs):
        country = "GB" if Path(command[1]).name.endswith("_uk.py") else command[command.index("--country") + 1]
        self.seen.append(country)
        if country == self.fail_country:
            marker=("TCC_IONITY_RESULT "+json.dumps({"country":country,"reason":self.reason,"httpStatus":429 if self.reason=="provider_rate_limited" else None,"retryAfterSeconds":3600 if self.reason=="provider_rate_limited" else None,"requestsStarted":1})) if self.reason else ""
            return SimpleNamespace(returncode=2,stdout=marker)

        static, detail = payloads(country)
        request = lambda url: static if url.endswith("/static") else detail
        if country == "GB":
            with patch.object(uk, "request_json", side_effect=request), patch.object(uk, "OUT", Path(kwargs["cwd"]) / output_path("GB")), patch("builtins.print"):
                uk.main()
        else:
            old_country = eu.TARGET_COUNTRY
            try:
                with patch.object(eu, "request_json", side_effect=request), patch.object(sys, "argv", command[1:]), patch("builtins.print"):
                    eu.main()
            finally:
                eu.TARGET_COUNTRY = old_country
        return SimpleNamespace(returncode=0)


class IonityFamilyTests(unittest.TestCase):
    def test_empty_source_not_committed_as_fresh_acquisition(self):
        prior = eu.TARGET_COUNTRY
        try:
            eu.TARGET_COUNTRY = "FR"
            self.assertEqual(eu.make_payload([], [], [])["counts"]["countryLocationCount"], 0)
        finally:
            eu.TARGET_COUNTRY = prior
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            with patch.object(uk, "request_json", return_value={"locations": []}), patch.object(uk, "OUT", out / output_path("GB")), patch("builtins.print"):
                with self.assertRaises(uk.AcquisitionStopped):uk.main()
            self.assertFalse((out/output_path("GB")).exists())

    def test_all_historical_scripts_run_offline_and_publish_together(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            runner = OfflineIonityRunner()
            run(base / "direct", runner=runner)
            self.assertEqual(runner.seen, ["FR", "IT", "DE", "GB"])
            output = validate_output(base / "direct")
            self.assertEqual({c: d["counts"]["ukLocationCount" if c == "GB" else "countryLocationCount"] for c, d in output.items()},
                             {"FR": 1, "IT": 1, "DE": 1, "GB": 1})
            spec = next(row for row in read_sources() if row["id"] == "FR:ionity_direct_family")
            def outer(command, **kwargs):
                run(Path(command[command.index("--out") + 1]), runner=OfflineIonityRunner())
                return SimpleNamespace(returncode=0)
            result = run_source(spec, base / "artifacts", runner=outer)
            self.assertEqual(result["status"], "ok")
            self.assertEqual(len(result["files"]), 4)
            self.assertFalse((ROOT / output_path("FR")).samefile(base / "artifacts" / result["artifact"]))


    def test_isolated_country_shape_keeps_other_complete_country_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);runner=OfflineIonityRunner("IT","country_data_shape")
            with self.assertRaises(RuntimeError):run(root/"partial",runner=runner)
            self.assertEqual(runner.seen,["FR","IT","DE","GB"])
            p=root/"partial"/"ionity-partial"
            r=json.loads((p/"receipt.json").read_text())
            self.assertFalse(r["publication"])
            self.assertEqual([x["status"] for x in r["countries"]],["verified_independent_country","failed","verified_independent_country","verified_independent_country"])
            for row in r["countries"]:
                if row["status"]=="verified_independent_country":self.assertEqual(hashlib.sha256((p/row["path"]).read_bytes()).hexdigest(),row["sha256"])

    def test_provider_429_stops_all_other_countries_and_preserves_partial(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);runner=OfflineIonityRunner("IT","provider_rate_limited")
            with self.assertRaises(RuntimeError):run(root/"partial",runner=runner)
            self.assertEqual(runner.seen,["FR","IT"])
            r=json.loads((root/"partial/ionity-partial/receipt.json").read_text())
            self.assertEqual(r["countries"][1]["retryAfterSeconds"],3600)
            self.assertTrue(r["countries"][1]["retryAfterUntil"])
            self.assertEqual([x["status"] for x in r["countries"][2:]],["not_attempted_shared_provider_stop"]*2)

    def test_orchestrator_retains_only_scoped_partial_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);spec=next(s for s in read_sources() if s["id"]=="FR:ionity_direct_family")
            def outer(command,**kwargs):
                try:run(Path(command[command.index("--out")+1]),runner=OfflineIonityRunner("IT","provider_rate_limited"))
                except RuntimeError:return SimpleNamespace(returncode=2,stdout="",stderr="")
                return SimpleNamespace(returncode=0)
            row=run_source(spec,root,attempts=1,runner=outer)
            self.assertEqual(row["status"],"failed")
            p=root/"failures/FR_ionity_direct_family/attempt-1/ionity-partial"
            self.assertTrue((p/"receipt.json").is_file())
            self.assertEqual(len(list((p/"verified").iterdir())),1)
            self.assertEqual(list((root/"objects/FR_ionity_direct_family").iterdir()),[])
    def test_failure_keeps_unfinished_family_out_of_validated_objects(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runner = OfflineIonityRunner(fail_country="IT")
            with self.assertRaisesRegex(RuntimeError, "IT extraction failed"):
                run(root / "partial", runner=runner)
            self.assertTrue((root / "partial" / output_path("FR")).is_file())
            self.assertFalse((root / "partial" / output_path("GB")).exists())
            with self.assertRaises(FileNotFoundError):
                validate_output(root / "partial")

    def test_typed_de_shape_retains_independent_country_proof(self):
        uid="8a0d0f9b-abcd-4123-a0bc-123456789ab0"
        marker={"country":"DE","reason":"country_data_shape","httpStatus":None,"retryAfterSeconds":None,"requestsStarted":34,"shapeReason":"no_usable_direct_price","locationUuid":uid}
        def result(payload):
            return SimpleNamespace(returncode=2,stdout="TCC_IONITY_RESULT "+json.dumps(payload))
        self.assertEqual(failure_marker(result(marker),"DE"),{k:v for k,v in marker.items() if k!="country"})
        for bad in (dict(marker,shapeReason="raw provider message"),dict(marker,locationUuid="non-public key"),dict(marker,extra="anything"),dict(marker,reason="provider_refused",httpStatus=403)):
            self.assertEqual(failure_marker(result(bad),"DE"),{"reason":"unknown"})
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);base=OfflineIonityRunner()
            def runner(command,**kwargs):
                if "--country" in command and command[command.index("--country")+1]=="DE":
                    return result(marker)
                return base(command,**kwargs)
            with self.assertRaises(RuntimeError):run(root/"partial",runner=runner)
            report=json.loads((root/"partial/ionity-partial/receipt.json").read_text())
            self.assertFalse(report["publication"])
            self.assertEqual([r["status"] for r in report["countries"]],["verified_independent_country","verified_independent_country","failed","verified_independent_country"])
            self.assertEqual(report["countries"][2]["shapeReason"],"no_usable_direct_price")
            self.assertEqual(report["countries"][2]["locationUuid"],uid)

if __name__ == "__main__":
    unittest.main()

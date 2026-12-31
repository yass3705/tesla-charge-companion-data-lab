import hashlib
import json
import io
import urllib.error
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import import_tesla_mac_ingress as importer
from scripts.import_tesla_mac_ingress import validate, INGRESS, INGRESS_PATH

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "data/tesla/mac/history"


def ready(raw, run, date):
    return {"schemaVersion": 1, "status": "ready", "sourceRepository": INGRESS,
            "cataloguePath": INGRESS_PATH, "catalogueCommit": "a" * 40,
            "catalogueSha256": hashlib.sha256(raw).hexdigest(), "catalogueBytes": len(raw),
            "stationCount": len(json.loads(raw)), "sourcePublishedAt": date + "T12:00:00Z",
            "lot": "representative-historic", "updaterRunId": run,
            "countryDates": {code: date for code in ("BE", "CH", "DE", "ES", "FR", "GB", "IT", "LU", "MA", "NL", "PT")},
            "countriesUpdated": ["DE"], "provenance": "historic Mac-published bytes"}


class ImportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first = (HISTORY / "c37e7717d4a19036b49e6c129c2bd00485b900f6.json").read_bytes()
        # The live catalogue changes on every import; derive a stable next lot.
        rows = json.loads(cls.first)
        rows.append(dict(rows[0], id="tesla-import-test-fixture"))
        cls.second = json.dumps(rows, ensure_ascii=False).encode("utf-8")

    def test_historic_catalogue_and_synthetic_successor_preserve_rollback_pin(self):
        prior = {"stationCount": 1178, "countryDates": ready(self.first, 1, "2026-10-08")["countryDates"]}
        first = validate(ready(self.first, 1, "2026-10-08"), self.first, prior, self.first)
        second = validate(ready(self.second, 2, "2026-10-09"), self.second, first, self.first)
        self.assertEqual((first["stationCount"], second["stationCount"]), (1178, 1179))
        self.assertEqual(first["catalogueSha256"], "cac26eb46010c01b9cf09a82511cb9be436f1b23d3579f1ca0706ba4f6b26c7e")
        self.assertEqual(second["catalogueSha256"], hashlib.sha256(self.second).hexdigest())
        self.assertEqual(len(json.loads(self.first)), 1178)  # old pin remains usable

    def test_wrong_hash_and_incomplete_catalogue_preserve_prior(self):
        prior = {"stationCount": 1178, "countryDates": ready(self.first, 1, "2026-10-08")["countryDates"]}
        item = ready(self.second, 2, "2026-10-09")
        item["catalogueSha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            validate(item, self.second, prior, self.first)
        item = ready(self.first, 2, "2026-10-09")
        item["stationCount"] = 1179
        with self.assertRaisesRegex(ValueError, "incomplete"):
            validate(item, self.first, prior, self.first)

    def test_only_a_station_named_as_closed_can_leave(self):
        prior = {"stationCount": 1179, "countryDates": ready(self.second, 1, "2026-10-08")["countryDates"]}
        item = ready(self.first, 2, "2026-10-09")
        with self.assertRaisesRegex(ValueError, "deleted a last-good station"):
            validate(item, self.first, prior, self.second)
        item["closedStations"] = [{"id": "tesla-import-test-fixture"}]
        done = validate(item, self.first, prior, self.second)
        self.assertEqual((done["stationCount"], [s["id"] for s in done["closedStations"]]), (1178, ["tesla-import-test-fixture"]))

    def test_a_mass_closure_is_refused(self):
        rows = json.loads(self.first)
        less = json.dumps(rows[:1110], ensure_ascii=False).encode()
        item = dict(ready(less, 2, "2026-10-09"), closedStations=[{"id": row["id"]} for row in rows])
        item["countryDates"] = ready(self.first, 2, "2026-10-09")["countryDates"]
        prior = {"stationCount": len(rows), "countryDates": item["countryDates"]}
        with self.assertRaisesRegex(ValueError, "too many|coverage"):
            validate(item, less, prior, self.first)

    def test_older_run_and_date_rollback_rejected(self):
        prior = {"stationCount": 1178, "updaterRunId": 3,
                 "countryDates": ready(self.first, 1, "2026-10-09")["countryDates"]}
        with self.assertRaisesRegex(ValueError, "Older Mac run"):
            validate(ready(self.second, 2, "2026-10-10"), self.second, prior, self.first)
        prior["updaterRunId"] = 1
        with self.assertRaisesRegex(ValueError, "date rollback"):
            validate(ready(self.second, 2, "2026-10-08"), self.second, prior, self.first)

    def test_ready_read_uses_public_raw_json(self):
        manifest = {"status": "ready", "updaterRunId": 27}
        with patch.object(importer.urllib.request, "urlopen",
                          return_value=io.BytesIO(json.dumps(manifest).encode())) as open_url:
            self.assertEqual(importer.fetch_ready(), manifest)
        self.assertEqual(open_url.call_args.args[0].full_url,
                         f"https://raw.githubusercontent.com/{INGRESS}/main/{importer.READY_PATH}")

    def test_ready_read_distinguishes_absence_from_http_denial(self):
        for status in (404, 403):
            error = urllib.error.HTTPError("https://example.invalid", status, "", {}, None)
            with patch.object(importer.urllib.request, "urlopen", side_effect=error):
                if status == 404:
                    self.assertIsNone(importer.fetch_ready())
                else:
                    with self.assertRaises(urllib.error.HTTPError):
                        importer.fetch_ready()

    def test_catalogue_rejects_non_immutable_ref_before_download(self):
        with patch.object(importer.urllib.request, "urlopen") as open_url:
            with self.assertRaisesRegex(ValueError, "not immutable"):
                importer.fetch_catalogue("main")
        open_url.assert_not_called()

    def test_missing_ready_or_failed_download_preserves_last_good(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalogue = root / importer.CATALOGUE
            manifest = root / importer.MANIFEST
            catalogue.parent.mkdir(parents=True)
            catalogue.write_bytes(self.first)
            original_manifest = b'{"catalogueSha256":"previous"}\n'
            manifest.write_bytes(original_manifest)
            with patch.object(sys, "argv", ["import", "--root", tmp]), \
                 patch.object(importer, "fetch_ready", return_value=None):
                importer.main()
            self.assertEqual(catalogue.read_bytes(), self.first)
            self.assertEqual(manifest.read_bytes(), original_manifest)
            with patch.object(sys, "argv", ["import", "--root", tmp]), \
                 patch.object(importer, "fetch_ready", return_value=ready(self.second, 2, "2026-10-09")), \
                 patch.object(importer, "fetch_catalogue", side_effect=OSError("download failed")):
                with self.assertRaisesRegex(OSError, "download failed"):
                    importer.main()
            self.assertEqual(catalogue.read_bytes(), self.first)
            self.assertEqual(manifest.read_bytes(), original_manifest)


if __name__ == "__main__":
    unittest.main()

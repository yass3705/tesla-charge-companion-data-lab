import gzip, json, pathlib, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import swiss_nap_ocpi as nap


def place(n, **more):
    return {"country_code": "CH", "party_id": "ABC", "id": f"L{n:04}", "publish": True,
            "evses": [{"uid": str(n), "status": "AVAILABLE", "connectors": [{"id": "1", "tariff_ids": ["T1"]}]}], **more}


def server(locations, tariffs, size=2, total=None):
    def read(url):
        offset = int(url.rsplit("=", 1)[1])
        rows = tariffs if "/tariffs?" in url else locations
        return {"status_code": 1000, "data": rows[offset:offset + size]}, total or len(rows)
    return read


@mock.patch.dict(nap.MINIMUM, {"locations": 3})
class SwissNap(unittest.TestCase):
    tariffs = [{"country_code": "CH", "party_id": "ABC", "id": "T1", "currency": "CHF"}]

    def test_short_pages_are_followed_to_the_announced_total(self):
        with tempfile.TemporaryDirectory() as folder:
            out = pathlib.Path(folder)
            rows = [place(n) for n in range(5)] + [place(9, publish=False)]
            summary = nap.collect(out, lambda: "2026-12-25T10:00:00Z", server(rows, self.tariffs))
            self.assertEqual((summary["locations"], summary["evses"], summary["tariffLinksResolved"]), (5, 5, 5))
            row = json.loads((out / "manifest.json").read_text())["sources"][0]
            raw = (out / row["artifact"]).read_bytes()
            self.assertEqual(nap.sha(raw), row["sha256"])
            self.assertEqual(len(json.loads(gzip.decompress(raw))["locations"]), 5)

    def test_an_incomplete_reading_is_refused(self):
        for read in (server([place(n) for n in range(4)], self.tariffs, total=6), server([place(1)], self.tariffs), server([], self.tariffs)):
            with self.assertRaises(ValueError):
                nap.read_all("locations", read)
        with self.assertRaises(ValueError):
            nap.read_all("locations", lambda url: ({"status_code": 3000, "data": []}, 0))

    def test_an_object_without_operator_is_refused(self):
        with self.assertRaises(ValueError):
            nap.read_all("locations", server([place(n, party_id="") for n in range(4)], self.tariffs))


if __name__ == "__main__":
    unittest.main()

import gzip, json, pathlib, sys, tempfile, unittest, urllib.error
from unittest import mock
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import german_nap_ocpi as nap


def feed(uid, licence="cc-zero", status="ACTIVE"):
    return {"uid": uid, "name": uid, "public_url": "https://mobilithek.info/offers/1", "static_status": status, "attribution_license": licence, "static_data_updated_at": "2026-12-24T00:00:00Z"}


def place(uid, n, status="AVAILABLE", **more):
    return {"id": f"{n:04}", "source": uid, "publish": True, "original_id": str(n), "coordinates": {"latitude": 48.1, "longitude": 9.1}, "operator": {"name": "Werk", "logo": None},
            "opening_times": {"twentyfourseven": True}, "charging_pool": [{"evses": [{"uid": f"u{n}", "evse_id": f"DE*ABC*E{n}", "status": status, "status_last_updated": "2026-12-20T08:00:00Z", "last_updated": "now",
            "connectors": [{"standard": "IEC_62196_T2", "power_type": "AC_3_PHASE", "max_electric_power": 22000}]}]}], **more}


def server(locations, feeds, short=0, size=2, connectors=()):
    tariffs = [{"id": "1", "original_id": "t", "source": "datex2_a", "currency": "EUR", "tax_included": "NO", "elements": []}]
    links = [{"id": "7", "source": "datex2_a", "tariff_id": "1", "audience": "AD_HOC_PAYMENT", "evses": [{"evse_uid": f"u{n}"} for n in range(6)], "connectors": connectors}]
    asked = []

    def read(url):
        query = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        asked.append(query.get("source_uid"))
        if url.endswith("/sources"):
            return {"items": feeds}
        rows, offset = tariffs if "/tariffs?" in url else links if "/tariff-associations?" in url else locations, int(query["offset"])
        return {"items": rows[offset:offset + size], "total_count": len(rows) + (short if rows is locations else 0)}
    return read, asked


@mock.patch.object(nap, "MINIMUM", 3)
class GermanNap(unittest.TestCase):
    def test_open_feeds_are_read_whole_and_slimmed(self):
        rows = [place("datex2_a", n) for n in range(5)] + [place("datex2_a", 8, "REMOVED"), place("datex2_a", 9, publish=False)]
        read, asked = server(rows, [feed("datex2_a"), feed("datex2_tesla"), feed("datex2_none", None), feed("bnetza_api"), feed("datex2_off", status="DISABLED")])
        with tempfile.TemporaryDirectory() as folder:
            out = pathlib.Path(folder)
            summary = nap.collect(out, lambda: "2026-12-25T10:00:00Z", read, lambda s: None, lambda now: {})
            self.assertEqual({k: summary["datex2_a"][k] for k in ("locations", "evses", "evsesWithTariff", "audiences")}, {"locations": 5, "evses": 5, "evsesWithTariff": 5, "audiences": ["AD_HOC_PAYMENT"]})
            self.assertEqual(set(asked), {None, "datex2_a"})
            row = json.loads((out / "manifest.json").read_text())["sources"][0]
            raw = (out / row["artifact"]).read_bytes()
            self.assertEqual(nap.sha(raw), row["sha256"])
            read_back = json.loads(gzip.decompress(raw))["feeds"]["datex2_a"]
            self.assertEqual((read_back["links"][0]["tariff"], len(read_back["links"][0]["evses"])), ("t", 5))
            first = read_back["locations"][0]
            self.assertEqual((first["coordinates"], first["operator"], first["always"]), ([48.1, 9.1], {"name": "Werk"}, True))
            self.assertEqual((first["evses"][0]["state"], first["evses"][0]["stateAt"], summary["datex2_a"]["states"]), ("AVAILABLE", "2026-12-20T08:00:00Z", {"AVAILABLE": 5}))

    def test_an_incomplete_or_foreign_reading_is_refused(self):
        rows = [place("datex2_a", n) for n in range(4)]
        for read, _ in (server(rows, [feed("datex2_a")], short=3), server(rows, [feed("datex2_a")], connectors=("c",)), server(rows[:2], [feed("datex2_a")]), server([place("datex2_b", 1)] * 4, [feed("datex2_a")])):
            with tempfile.TemporaryDirectory() as folder, self.assertRaises(ValueError):
                nap.collect(pathlib.Path(folder), lambda: "2026-12-25T10:00:00Z", read, lambda s: None, lambda now: {})

    def test_an_interrupted_reading_goes_on_where_it_stopped(self):
        rows = [place("datex2_a", n) for n in range(5)]
        whole, asked = server(rows, [feed("datex2_a"), feed("datex2_b")])

        def stops(url):
            if "source_uid=datex2_b" in url:
                raise urllib.error.HTTPError(url, 429, "x", {}, None)
            return whole(url)
        with tempfile.TemporaryDirectory() as folder:
            out, parts = pathlib.Path(folder) / "a", pathlib.Path(folder) / "parts"
            with self.assertRaises(urllib.error.HTTPError):
                nap.collect(out, lambda: "2026-12-25T10:00:00Z", stops, lambda s: None, lambda now: {}, parts)
            self.assertEqual([p.name for p in parts.iterdir()], ["datex2_a.json.gz"])
            self.assertFalse((out / "manifest.json").exists())
            for hour, again in (("12", False), ("19", True)):
                read, asked = server(rows, [feed("datex2_a")])
                target = pathlib.Path(folder) / hour
                nap.collect(target, lambda: f"2026-12-25T{hour}:00:00Z", read, lambda s: None, lambda now: {}, None, parts)
                self.assertEqual("datex2_a" in asked, again)
                row = json.loads((target / "manifest.json").read_text())["sources"][0]
                doc = json.loads(gzip.decompress((target / row["artifact"]).read_bytes()))
                self.assertEqual((doc["startedAt"], doc["retrievedAt"], len(doc["feeds"]["datex2_a"]["locations"])), (f"2026-12-25T{hour if again else '10'}:00:00Z", f"2026-12-25T{hour}:00:00Z", 5))

    def test_a_limit_is_waited_out_and_a_refusal_is_final(self):
        def replies(*codes):
            left = list(codes)

            def opening(request, timeout):
                raise urllib.error.HTTPError(request.full_url, left.pop(0), "x", {"Retry-After": "120"} if left else {}, None)
            return opening
        for codes, waits, final in (((429, 429, 403), [120, 180], 403), ((503, 401), [20], 401), ((429,) * 9, [120, 180, 270, 360, 450, 540, 600, 600], 429)):
            slept = []
            with mock.patch.object(nap.urllib.request, "urlopen", replies(*codes)), self.assertRaises(urllib.error.HTTPError) as caught:
                nap.fetch("https://example.org/x", slept.append)
            self.assertEqual((slept, caught.exception.code), (waits, final))


if __name__ == "__main__":
    unittest.main()

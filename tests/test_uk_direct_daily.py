"""British operators: what is read, what is kept. Invented suppliers, no network."""
import gzip, io, json, sys, tempfile, types, unittest, zipfile
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import uk_direct_daily as uk

PAGE = ("<h3>AC · 3.5kW – 22kW</h3><p>65kWh at 7.4kW</p><b>£ 0.55/kWh</b><h3>AC · 3,5kW – 22kW</h3><b>£&nbsp;0.55/kWh</b>"
        "<h3>DC · 30kW – 50kW</h3><b>£ 0.79/kWh</b><script>DC · 1kW – 2kW £ 9.99/kWh</script><h3>HPC · 51kW – 400kW</h3><b>£ 0.89/kWh</b>")


def web(answers):
    def get(self, url, body=None, headers=None):
        found = next(v for k, v in answers.items() if k in url)
        if isinstance(found, Exception): raise found
        return found if isinstance(found, bytes) else json.dumps(found).encode()
    return type("Fake", (uk.Web,), {"get": get})


def place(name="Wenea Mobile Energy", country="GBR", kw=60000, standard="IEC_62196_T2_COMBO"):
    return {"id": name + country, "name": "A", "country": country, "owner": {"name": name, "phone": "x"}, "operator": {"name": "Wenea Mobile Energy"},
            "evses": [{"evse_id": "E1", "status": "AVAILABLE", "connectors": [{"id": "c1", "standard": standard, "max_electric_power": kw}]}]}


def packed(places):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z: z.writestr("locations.json", json.dumps(places))
    return data.getvalue()


class British(unittest.TestCase):
    def test_tariff_page_of_wenea(self):
        rates = uk.wenea_rates(PAGE)
        self.assertEqual(rates, [("AC", 3.5, 22.0, .55), ("DC", 30.0, 50.0, .79), ("HPC", 51.0, 400.0, .89)])
        price = lambda *plug: (uk.wenea_price(rates, *plug) or [None])[-1]
        self.assertEqual([price("IEC_62196_T2", 7.4), price("IEC_62196_T2_COMBO", 30), price("CHADEMO", 50), price("IEC_62196_T2_COMBO", 60)], [.55, .79, .79, .89])
        self.assertEqual([price("IEC_62196_T2", 43), price("IEC_62196_T2_COMBO", 20), price("IEC_62196_T2_COMBO", 500)], [None] * 3)
        for broken in (PAGE.replace("HPC", "Ultra"), PAGE.replace("£&nbsp;0.55", "£ 0.60"), PAGE.replace("0.89", "9.89")):
            with self.assertRaises(uk.Unusable): uk.wenea_rates(broken)

    def test_wenea_prices_only_its_own_british_stations(self):
        found = uk.wenea(web({"charging-tariffs": PAGE.encode(), "data.zip": packed([place(), place("A partner"), place(country="ESP")])})())
        self.assertEqual([[c["tcc_direct_price"]["amount"] for e in p["evses"] for c in e["connectors"]] for p in found["locations"]], [[.89]])
        self.assertNotIn("phone", json.dumps(found))
        with self.assertRaises(uk.Unusable): uk.wenea(web({"charging-tariffs": PAGE.encode(), "data.zip": packed([place(kw=900000)])})())

    def test_applegreen_keeps_public_british_stations_and_the_guest_price(self):
        row = {"id": 1, "addressCountryIso2Code": "GB", "stationAccessLevelId": "PUBLIC", "stationSockets": [{"id": 5, "socketPrices": [{"billingPlanCode": "Guest_Plan", "kwhPrice": .8}, {"billingPlanCode": "Staff", "kwhPrice": .1}]}]}
        answers = {"/findCharger": b'<meta name="_csrf" content="t"/><meta name="_csrf_header" content="X-T"/>', "InBounds": {"data": [{"id": 1}]}, "ById": {"success": True, "data": row}}
        found = uk.applegreen(web(answers)(), wait=0)
        self.assertEqual([p["kwhPrice"] for s in found["stations"] for k in s["stationSockets"] for p in k["socketPrices"]], [.8])
        self.assertEqual(uk.applegreen(web({**answers, "ById": {"success": True, "data": {**row, "addressCountryIso2Code": "IE"}}})(), wait=0)["stations"], [])
        with self.assertRaises(uk.Unusable): uk.applegreen(web({**answers, "ById": {"success": False}})(), wait=0)

    def test_a_refusal_is_not_asked_again(self):
        asked = []
        session = uk.Web(); session.opener = mock.Mock()
        def refuse(request, timeout): asked.append(request.full_url); raise uk.urllib.error.HTTPError(request.full_url, 403, "", {}, None)
        session.opener.open = refuse
        with self.assertRaisesRegex(uk.Unusable, "answered 403"): session.get("https://example.test/a")
        self.assertEqual(len(asked), 1)

    def test_last_file_stays_when_the_site_would_lose_prices(self):
        def compiled(data, filename, blob):
            if data.get("refused"): raise AssertionError("ambiguous guest price")
            return {"tariffs": [{"elements": [{"price_components": [{"price": p}]}]} for p in data["prices"]]}
        site = types.SimpleNamespace(same=compiled)
        with tempfile.TemporaryDirectory() as folder:
            root, out = Path(folder) / "root", Path(folder) / "out"
            (root / "data/national").mkdir(parents=True)
            read = {"Moved": {"prices": [.6] * 10}, "Short": {"prices": [.5] * 7}, "Odd": {"prices": [.5] * 10, "refused": True}}
            for name in read: (root / "data/national" / name).write_bytes(gzip.compress(json.dumps({"prices": [.5] * 10}).encode()))
            lines, failed = uk.run(out, site, {n: ((lambda d: lambda _: d)(d), n, "same") for n, d in read.items()}, root, lambda: None)
            self.assertEqual(failed, ["Short", "Odd"])
            self.assertEqual([p.name for p in (out / "data/national").iterdir()], ["Moved"])
            self.assertIn("{0.5: -10, 0.6: 10}", lines[0]); self.assertIn("7 priced plugs instead of 10", lines[1]); self.assertIn("ambiguous", lines[2])


if __name__ == "__main__":
    unittest.main()

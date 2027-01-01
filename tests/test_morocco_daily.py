"""Morocco: what is read, what is kept, and no key in the files. Invented suppliers, no network."""
import base64, io, json, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/morocco"))
import daily

def token(role, ref="abcdefghijklmnopqrst"):
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=")
    return part({"alg": "HS256", "typ": "JWT"}) + b"." + part({"iss": "supabase", "ref": ref, "role": role, "iat": 1}) + b"." + b"s" * 43

def application(*tokens):
    inner, outer = io.BytesIO(), io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z: z.writestr("assets/index.android.bundle", b"\x00before" + b"next\x01".join(tokens) + b"stuck to the following text")
    with zipfile.ZipFile(outer, "w") as z: z.writestr("ma.kilowatt.app.apk", inner.getvalue())
    return outer.getvalue()

class Morocco(unittest.TestCase):
    def test_only_the_anonymous_key_of_the_application(self):
        key, project = daily.public_key(application(token("service_role"), token("anon")))
        self.assertEqual((key, project), (token("anon").decode(), "abcdefghijklmnopqrst"))
        with self.assertRaises(daily.Unusable): daily.public_key(application(token("service_role")))

    def test_fastvolt_prices_come_from_its_help_page(self):
        pages = {"HowIts": {"components": [{"t": "<p>Le tarif est de 2,50 MAD / min en DC</p>"}, {"t": "et 0.5 DH/min en AC"}]}, "FAQ": [], "index": {"t": "9 MAD/min"}}
        self.assertEqual(daily.fastvolt_rates(pages)[1], [.5, 2.5])

    def test_kilowatt_reads_every_station_of_the_map(self):
        inventory = {"stations": [{"id": "a", "production_candidate": True}, {"id": "t", "production_candidate": False}, {"id": "b", "production_candidate": True}]}
        rows = {"chargestations": [{"id": "p", "online": True, "active": True, "owner": "someone"}], "connectors": [{"id": 1, "rate_price": 2, "rate_currency": "MAD", "rate_description": "2DH/kWh", "rate_id": "r", "secret": "x"}]}
        report = daily.kilowatt_rates(inventory, lambda table, query: rows[table])
        self.assertEqual(([s["station_id"] for s in report["stations"]], report["summary"]["connector_rows"]), (["a", "b"], 2))
        self.assertNotIn("someone", json.dumps(report)); self.assertNotIn("secret", json.dumps(report))

    def test_totalenergies_plugs_prices_and_status(self):
        answers = {"/asset/mobile/get-map-info": [{"ChargeStationID": 1, "ChargeStationName": "S", "ChargeStationLat": 33.5, "ChargeStationLong": -7.6}],
                   "/asset/chargestation/getbyid": {"Document": [{"ChargeStationID": 1, "ChargeStationLat": 33.5, "phone": "0600"}]},
                   "/mobileTariffTax/mobile/get-connector-info": {"x": [{"chargePointName": "CP1", "connectorId": 1, "rate": 3, "tariffType": "min", "currencyType": "MAD", "driver": "n"}]},
                   "/status/api/get-connector-status": {"d": [{"ComputedStatus": "Available", "driver": "n"}]}}
        report = daily.total_report(lambda path, query: answers[path])
        self.assertEqual((report["summary"]["priced_connectors"], report["results"][0]["live_status"][0]["safe_status"]), (1, {"ComputedStatus": "Available"}))
        self.assertNotIn("driver", json.dumps(report)); self.assertNotIn("0600", json.dumps(report))

    def test_a_refusal_or_a_short_answer_keeps_the_last_file(self):
        last = lambda n: {"summary": {"priced_connectors": n}}
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out:
            path = Path(root) / daily.TOTAL; path.parent.mkdir(parents=True); path.write_text(json.dumps(last(40)))
            def refused(): raise daily.Unusable("answered 403")
            for read, kept in ((refused, True), (lambda: ({daily.TOTAL: last(20)}, 20), True), (lambda: ({}["x"], 1), True), (lambda: ({daily.TOTAL: last(38)}, 38), False)):
                lines, failed = daily.run(out, {"T": (read, daily.TOTAL)}, Path(root))
                self.assertEqual((bool(failed), (Path(out) / daily.TOTAL).exists()), (kept, not kept), lines)

    def test_one_network_down_does_not_hold_the_others_and_a_new_price_is_told(self):
        with tempfile.TemporaryDirectory() as out:
            check = {"confirmed": False, "mad_per_minute": [3.0], "sentences": ["3 MAD/min"]}
            def down(): raise daily.Unusable("no answer")
            lines, failed = daily.run(out, {"Kilowatt": (down, daily.KILOWATT_RATES), "FastVolt": (lambda: ({daily.FASTVOLT_RATE: check}, 97), daily.FASTVOLT)})
            self.assertEqual(failed, ["Kilowatt", "FastVolt tariff"]); self.assertTrue((Path(out) / daily.FASTVOLT_RATE).exists())

if __name__ == "__main__":
    unittest.main()

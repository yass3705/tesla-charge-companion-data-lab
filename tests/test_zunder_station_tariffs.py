import copy, importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("zunder_station_tariffs", ROOT / "scripts/zunder_station_tariffs.py")
z = importlib.util.module_from_spec(spec)
spec.loader.exec_module(z)

# Shapes copied from official answers observed on 2026-12-24.
PLANS = {"easy": {"cuota": 1.99, "cashback": {"tipo": "porcentaje", "valor": 3.0}}, "pro": {"cuota": 11.99, "cashback": {"tipo": "porcentaje", "valor": 5.0}}}
FR = {"moneda": "EUR", "zonaHoraria": "Europe/Paris", "ivaIncluido": True, "fecha": "2026-12-24", "potencias": ["ultrarapida"],
      "tramos": [{"desde": "00:00", "hasta": "24:00", "precios": {"sin_plan": 0.59, "easy": 0.51, "pro": 0.42}}], "planes": PLANS}
ES = {**FR, "zonaHoraria": "Europe/Madrid", "tramos": [
    {"desde": "00:00", "hasta": "08:00", "precios": {"sin_plan": 0.51, "easy": 0.44, "pro": 0.36}},
    {"desde": "08:00", "hasta": "18:00", "precios": {"sin_plan": 0.68, "easy": 0.59, "pro": 0.48}},
    {"desde": "18:00", "hasta": "22:00", "precios": {"sin_plan": 0.7, "easy": 0.6, "pro": 0.5}},
    {"desde": "22:00", "hasta": "24:00", "precios": {"sin_plan": 0.68, "easy": 0.59, "pro": 0.48}}]}
raw = lambda value: json.dumps(value).encode()


def listing(n=200):
    return [{"id": i + 1, "nombre": f"Site {i}", "ciudad": "Ville", "provincia": "P", "pais": "FR" if i % 2 else "ES"} for i in range(n)]


def server(rows, broken=()):
    def get(url):
        if "?id=" not in url:
            return raw(rows)
        ident = int(url.split("=")[1])
        if ident in broken:
            raise RuntimeError("http_500")
        return raw(FR if rows[ident - 1]["pais"] == "FR" else ES)
    return get


class ZunderStations(unittest.TestCase):
    def test_flat_and_time_bands_are_copied(self):
        self.assertEqual(z.tariff(raw(FR), "FR")["bands"], [{"start": "00:00", "end": "24:00", "noPlan": 0.59, "easy": 0.51, "pro": 0.42}])
        got = z.tariff(raw(ES), "ES")
        self.assertEqual([(b["start"], b["noPlan"], b["easy"], b["pro"]) for b in got["bands"]],
                         [("00:00", .51, .44, .36), ("08:00", .68, .59, .48), ("18:00", .7, .6, .5), ("22:00", .68, .59, .48)])
        self.assertEqual(got["plans"]["pro"], {"monthlyFeeEur": 11.99, "futureChargeCreditPercent": 5.0})

    def test_plan_price_without_plan_is_not_kept(self):
        for empty in ({}, []):
            got = z.tariff(raw({**FR, "planes": empty}), "FR")
            self.assertEqual(got["plans"], {})
            self.assertEqual(set(got["bands"][0]), {"start", "end", "noPlan"})

    def test_uncertain_answers_are_refused(self):
        gap = copy.deepcopy(ES); del gap["tramos"][1]
        short = copy.deepcopy(ES); del short["tramos"][3]
        nil = copy.deepcopy(FR); nil["tramos"][0]["precios"]["sin_plan"] = None
        zero = copy.deepcopy(FR); zero["tramos"][0]["precios"]["easy"] = 0
        for bad in (gap, short, nil, zero, {**FR, "moneda": "GBP"}, {**FR, "ivaIncluido": False}, {**FR, "zonaHoraria": "Europe/Madrid"}, {**FR, "tramos": []}, {**FR, "fecha": None}):
            with self.assertRaises(ValueError):
                z.tariff(raw(bad), "FR")

    def test_a_failed_station_has_no_price_and_too_many_stop_everything(self):
        payload, answers = z.collect(server(listing(), broken={7}), pause=lambda s: None)
        self.assertEqual(payload["counts"], {"listed": 200, "valid": 199, "held": 1, "byCountry": {"ES": 99, "FR": 100, "PT": 0}})
        self.assertEqual(payload["held"], [{"id": 7, "country": "ES", "reason": "http_500"}])
        self.assertNotIn("7", answers["stations"])
        with self.assertRaisesRegex(RuntimeError, "too_many"):
            z.collect(server(listing(), broken=set(range(1, 30))), pause=lambda s: None)
        with self.assertRaises(ValueError):
            z.collect(server(listing(50)), pause=lambda s: None)

    def test_refusal_stops_at_once(self):
        calls = []
        def get(url):
            calls.append(url)
            if "?id=" in url:
                raise z.Refused("http_429")
            return raw(listing())
        with self.assertRaises(z.Refused):
            z.collect(get, pause=lambda s: None)
        self.assertEqual(len(calls), 2)

    def test_package_digests(self):
        payload, answers = z.collect(server(listing()), pause=lambda s: None)
        with tempfile.TemporaryDirectory() as folder:
            row = z.package(Path(folder), payload, answers)["sources"][0]
            for item in row["files"]:
                data = (Path(folder) / "objects/EU_zunder_stations" / row["artifact_set_sha256"] / item["path"]).read_bytes()
                self.assertEqual((len(data), z.digest(data)), (item["bytes"], item["sha256"]))


if __name__ == "__main__":
    unittest.main()

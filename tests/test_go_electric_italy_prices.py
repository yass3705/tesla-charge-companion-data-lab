import gzip, json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import go_electric_italy_prices as g

T = lambda energy: {"currency": "EUR", "charge": {"prices": {"energy": energy}}}
SITES = [["a", "", "", 42.6, 13.8, "Go Electric Stations SRLS", 2, [], [["ITGESE810210680", "", "AC", 11, 2, [], ["ITGESE810210680", "ITGESE810210681"]]]],
         ["b", "", "", 42.7, 13.8, "Another", 1, [], [["ITX1", "", "AC", 11, 1, [], []]]]]


def service(url, form=None):
    if url.endswith("current.json"):
        return b'{"revision":"abc"}'
    if url.endswith("all.json.gz"):
        return gzip.compress(json.dumps(SITES).encode())
    data = [{"idStation": 1, "latitude": "42.6", "longitude": "13.8"}, {"idStation": 2, "latitude": "42.7", "longitude": "13.8"}] if url.endswith("stationsNear") else [
        {"uidConnector": "810210680", "tariff": T(.5)}, {"physicalReference": "IT*GES*E810210681", "tariff": T(.6)}, {"physicalReference": "IT*GES*E810210681", "tariff": T(.6)}, {"uidConnector": "5", "tariff": T(.1)}]
    return json.dumps({"status": "OK", "data": data}).encode()


class GoElectric(unittest.TestCase):
    def test_exact_points_only(self):
        with tempfile.TemporaryDirectory() as folder:
            prices, total, failures = g.collect(Path(folder), lambda: "2026-12-26T01:00:00Z", service)
            self.assertEqual((prices, total, dict(failures)), ({"ITGESE810210680": T(.5), "ITGESE810210681": T(.6)}, 2, {}))
            row = json.loads((Path(folder) / "manifest.json").read_text())["sources"][0]
            self.assertEqual(json.loads(gzip.decompress((Path(folder) / row["artifact"]).read_bytes()))["prices"], prices)

    def test_mostly_unread_is_refused(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(SystemExit):
            g.collect(Path(folder), lambda: "x", lambda url, form=None: service(url) if form is None else b'{"status":"KO"}')


if __name__ == "__main__":
    unittest.main()

import io, json, struct, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import daily_direct as d
import powerdot_direct_daily as p
import freshmile_stations_daily as f
import qualicharge_tariffs_daily as q
import izivia_map_weekly as z


def box(number, payload):
    return bytes([number << 3 | 2, len(payload)]) + payload


def number(value):
    return b"\x09" + struct.pack("<d", value)


def text(value):
    return box(1, value.encode())


def reply():
    part = box(1, b"\x08\x01" + box(2, number(.62)))
    timed = box(1, b"\x08\x04" + box(2, number(.05))) + box(2, box(5, b"\x08\x3c"))
    tariff = box(1, text("T1")) + box(2, text("EUR")) + box(4, part) + box(4, timed) + box(5, b"\x08\x01")
    connector = box(1, b"\x08\x02") + b"\x30\x02" + box(9, number(150)) + box(10, b"\x08\x02") + b"\x5a" + bytes([len(tariff) & 0x7F | 0x80, len(tariff) >> 7]) * (len(tariff) > 127) + bytes([len(tariff)]) * (len(tariff) <= 127) + tariff
    size = len(connector)
    charger = b"\x2a" + (bytes([size]) if size < 128 else bytes([size & 0x7F | 0x80, size >> 7])) + connector
    size = len(charger)
    body = b"\x0a" + (bytes([size]) if size < 128 else bytes([size & 0x7F | 0x80, size >> 7])) + charger + box(2, box(1, text("Site")) + box(9, number(48.5)))
    return b"\x00" + struct.pack(">I", len(body)) + body


class Daily(unittest.TestCase):
    def test_a_cut_transfer_is_asked_again_and_a_refusal_is_not(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(d.time, "sleep"):
            target = Path(folder) / "register.csv"
            for codes, asked, done in (([18, 0], 2, True), ([18, 18, 18], 3, False), ([22], 1, False)):
                target.write_text("half")
                with mock.patch.object(d.subprocess, "run", side_effect=[mock.Mock(returncode=c) for c in codes]) as run:
                    if done:
                        d.download("https://example.org", target)
                    else:
                        self.assertRaises(RuntimeError, d.download, "https://example.org", target)
                self.assertEqual((run.call_count, target.exists()), (asked, done))

    def test_powerdot_message(self):
        self.assertEqual(p.charger_name("FRPD1EACCSOLUFC100014"), "ACC_SOL_UFC10001")
        self.assertIsNone(p.charger_name("FRPD1EAC1"))
        stream = mock.MagicMock()
        stream.__enter__.return_value.read.return_value = reply()
        with mock.patch.object(p.urllib.request, "urlopen", return_value=stream):
            [plug] = p.read("ACC_SOL_UFC10001", d.Stop, [])["connectors"]
        self.assertEqual((plug["connectorNumber"], plug["evseNumber"], plug["type"], plug["maxPowerKw"]), (2, 2, 2, 150))
        self.assertEqual(plug["tariff"], {"id": "T1", "currencyCode": "EUR", "isVatIncluded": True, "subscriptionActive": None, "elements": [
            {"priceComponents": [{"type": "ENERGY", "pricePerUnit": .62}], "restrictions": None},
            {"priceComponents": [{"type": "TIME", "pricePerUnit": .05}], "restrictions": {"minDurationSec": 60}}]})

    def test_powerdot_stops_at_the_first_refusal(self):
        error = p.urllib.error.HTTPError("u", 403, "no", {}, None)
        halt = []
        with mock.patch.object(p.urllib.request, "urlopen", side_effect=error) as call:
            for name in ("A", "B"):
                with self.assertRaises(d.Stop):
                    p.read(name, d.Stop, halt)
        self.assertEqual(call.call_count, 1)

    def test_state_rules(self):
        self.assertIsNone(d.held({}, 0, False))
        self.assertIsNone(d.held({"status": "failed"}, 0, False))
        self.assertIn("refused", d.held({"status": "refused", "httpStatus": 403}, 5, False))
        self.assertIsNone(d.held({"status": "refused", "httpStatus": 403}, 5, True))
        self.assertIn("wait", d.held({"status": "asked_to_wait", "notBefore": 9}, 5, True))
        self.assertIsNone(d.held({"status": "asked_to_wait", "notBefore": 4}, 5, False))

    def run_with(self, method):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(d.SOURCES, {"bump": ("FR:bump_tariffs", method)}), mock.patch.dict(d.os.environ, clear=False), mock.patch("builtins.print"):
            d.os.environ.pop("GH_TOKEN", None)
            out, state = Path(folder) / "out", Path(folder) / "state.json"
            code = d.execute("bump", Path(folder), out, state, True)
            manifest = json.loads((out / "manifest.json").read_text()) if out.exists() else None
            if manifest:
                [row] = manifest["sources"]
                self.assertEqual((out / row["artifact"]).read_bytes(), b"prices")
            return code, json.loads(state.read_text()), manifest

    def test_package_and_failures(self):
        code, state, manifest = self.run_with(lambda *_: ({"a/b.json": b"prices", "c": b"x"}, "a/b.json", {"n": 1}))
        self.assertEqual((code, state["status"], manifest["status"], manifest["sources"][0]["source"]), (0, "ok", "complete", "FR:bump_tariffs"))

        def fails(error):
            def method(*_):
                raise error
            return method
        code, state, manifest = self.run_with(fails(d.Stop(401)))
        self.assertEqual((code, state["status"], state["httpStatus"], manifest), (1, "refused", 401, None))
        code, state, _ = self.run_with(fails(d.Stop(429, 3600)))
        self.assertEqual((code, state["status"]), (1, "asked_to_wait"))
        self.assertGreater(state["notBefore"], d.time.time() + 3500)
        code, state, _ = self.run_with(fails(ValueError("shape")))
        self.assertEqual((code, state["status"], state["reason"]), (1, "failed", "ValueError: shape"))

    def test_every_source_has_one_pinned_method(self):
        root = Path(__file__).resolve().parents[1]
        rows = json.loads((root / "config/daily_direct_sources.json").read_text())
        self.assertEqual({r["source"]: r["slug"] for r in rows}, {n: s.replace(":", "_") for n, (s, _) in d.SOURCES.items()})
        self.assertTrue(all(len(r["ref"]) == 40 for r in rows) and len(rows) == len(d.SOURCES))
        text = (root / ".github/workflows/v9-daily-direct.yml").read_text()
        self.assertTrue(all(name in text.split("options:")[1].split("]")[0] for name in d.SOURCES))

    def test_stations_e_grid_is_read_whole(self):
        cell = lambda v: f'<td data-th="x"><span class="x-small-txt">{v}<!-- -->€ / kWh</span></td>'
        row = lambda name, *v: f'<tr><td><span>{name}</span></td>{"".join(map(cell, v))}</tr>'
        page = ('<script>"Bornes 50DC 9,99€ / kWh"</script><h3>Formule Express-e</h3>2,90€ / mois<h2>Comparez tous nos tarifs</h2><table><th>Sans le badge Stations-e<div>—</div>Paiement par carte bancaire</th>'
                '<th>Badge universel Stations-e<div>Gratuit</div><a>Choisir cette formule</a></th><th>Formule Express-e<span>2,90€ </span><span>/ mois</span></th><th>Formule Access-e<span>4,90€</span><span>/ mois</span></th>'
                + row("Bornes 22AC ou 24DC", "0,59", "0,39", "0,32", "0,29") + row("Bornes 50DC", "0,59", "0,39", "0,35", "0,35") +
                '</table><p>Gratuit les 15 premières minutes puis au-delà 0.10€ / minutes ; Pas de facturation entre 23h et 7h sur les bornes 22 AC.</p><p>Bornes 24DC ou 50DC : 24 kW</p><p>Tout kWh entamé est dû.</p>')
        self.assertEqual(d.stations_e_grid(page), ([2.9, 4.9], [.59, .39, .32, .29], [.59, .39, .35, .35], [15.0, .1]))
        for change in (("0,59", "5,9"), ("Tout kWh entamé", "Tout kWh"), ("23h et 7h", "22h et 7h"), ("Bornes 50DC</span>", "Bornes 60DC</span>")):
            with self.assertRaises(ValueError):
                d.stations_e_grid(page.replace(*change))

    def test_allego_one_question_per_charger(self):
        rows = [{"id_pdc_itinerance": f"FR*EVC*E{n}", "id_station_itinerance": "FR*EVC*P1", "nom_station": "S", "adresse_station": "A", "puissance_nominale": "150"} for n in (90000011, 90000012)]
        rows += [{"id_pdc_itinerance": f"FRALLEGO{n:06d}1", "id_station_itinerance": f"FRALLP{n}", "nom_station": "S", "adresse_station": "A", "puissance_nominale": "22"} for n in range(3000)]
        rows += [{"id_pdc_itinerance": "FRIONE1"}]
        asked, body = [], {"isOwnNetwork": True, "maxPowerKw": 300, "prices": {"priceInfoDirectPayment": "0.59 EUR/kWh, 0.248 EUR/min"}}

        class Web:
            Chrome = None
        for name in ("selenium", "selenium.webdriver", "selenium.webdriver.chrome", "selenium.webdriver.chrome.options"):
            sys.modules.setdefault(name, mock.MagicMock(webdriver=Web))
        import allego_dxp_national as dxp

        def call(name, secret):
            asked.append(name)
            # A partner's site: priced when it bears Allego's own code, never under another operator's.
            return (404, "") if name == "FRALLEGO000001" else (200, json.dumps({**body, "isOwnNetwork": name not in ("FRALLEGO000002", "FREVCE90000012")}))
        with mock.patch.object(d, "register", return_value=rows), mock.patch.object(dxp, "capture_public_client_key", return_value="k"), mock.patch.object(dxp, "candidate_ids"), mock.patch.object(dxp, "call_dxp", call):
            files, primary, report = d.allego(None, None)
        self.assertEqual((asked.count("FREVCE9000001"), asked.count("FREVCE90000011"), len(asked)), (1, 0, 3002))
        self.assertEqual(report["families"]["FREVCE"], {"priced": 2, "DC 0.59 + 0.248/min": 2})
        doc = json.loads(d.gzip.decompress(files[primary]))
        self.assertEqual(sum(len(s["evses"]) for s in doc["stations"]), 3002)
        partner = [e for s in doc["stations"] for e in s["evses"] if e.get("partnerSite")]
        self.assertEqual([(e["evseId"], e["rankableDirect"]) for e in partner], [("FRALLEGO0000021", True)])
        self.assertEqual(d.allego_names("FRALLEGO800040P1"), ["FRALLEGO800040", "FRALLEGO800040P1"])
        with mock.patch.object(d, "register", return_value=rows), mock.patch.object(dxp, "capture_public_client_key", return_value="k"), mock.patch.object(dxp, "candidate_ids"), mock.patch.object(dxp, "call_dxp", return_value=(403, "")):
            with self.assertRaises(d.Stop):
                d.allego(None, None)

    def test_freshmile_platform(self):
        name = lambda n: {"nom_station": f"Freshmile France/LM{n}", "id_pdc_itinerance": f"FR*LE2*EAB{n:04d}*1" if n < 3000 else f"FR*FR1*EAB{n}*1"}
        rows = [name(n) for n in range(6000)] + [{"nom_station": "E.Leclerc", "id_pdc_itinerance": "FR*LE2*EZZZZ*1"}]
        tariff = {"id": 7, "name": "Standard", "description": "0,22 € par kWh entamé", "currency": "EUR", "is_free": False, "provision": {"amount": 12}}
        asked = []

        def answer(request, timeout):
            ref = f.urllib.parse.parse_qs(request.full_url.split("?")[1])["filter[ref]"][0]
            asked.append(request.get_header("X-freshmile-whitelabel-domain"))
            number = int(ref[2:])
            place = {"ref": ref, "name": "S", "evses": [{"custom_ref": f"AB{number:04d}1", "connectors": [{"power": 22, "standard": "IEC_62196_T2", "tariff": tariff}]}, {"custom_ref": "OTHER1"}]}
            stream = mock.MagicMock()
            stream.__enter__.return_value.read.return_value = json.dumps({"data": [] if number == 5 else [place]}).encode()
            return stream
        with mock.patch.object(f, "PAUSE", 0), mock.patch.object(f.urllib.request, "urlopen", side_effect=answer):
            document, report = f.collect(rows, d.Stop, d.bounded, d.iso)
        self.assertEqual((asked.count("charge-elec.leclerc"), asked.count("charge.freshmile.com")), (3000, 3000))
        self.assertEqual(report["networks"]["FRLE2"], {"points": 3000, "stations shown": 2999, "stations not shown": 1, "points read": 2999, "points with a tariff": 2999})
        self.assertEqual(document["stations"][0]["points"], [{"evseId": "FRLE2EAB00001", "connectors": [{"powerKw": 22, "standard": "IEC_62196_T2", "tariff": "7"}]}])
        self.assertEqual((list(document["tariffs"]), report["wordings"][0]["sockets"], report["wordings"][0]["example"]), (["7"], 5999, "0,22 € par kWh entamé"))
        halt = f.urllib.error.HTTPError("u", 403, "no", {}, None)
        with mock.patch.object(f, "PAUSE", 0), mock.patch.object(f.urllib.request, "urlopen", side_effect=halt) as call, self.assertRaises(d.Stop):
            f.collect(rows, d.Stop, d.bounded, d.iso)
        self.assertLessEqual(call.call_count, f.WORKERS)

    def test_qualicharge_keeps_the_version_in_force_for_a_payment_on_the_spot(self):
        def line(ident, start, codes, end="", **more):
            tariff = {"id": ident, "party_id": "VIA", "type": "AD_HOC_PAYMENT", "currency": "EUR", "elements": [{"price_components": [{"type": "ENERGY", "price": .48}]}], **more}
            return {"raw": json.dumps(tariff), "start": start, "end": end, "id_pdc_itinerance": json.dumps(codes)}
        lines = [line("a", "2026-01-01 00:00:00+00:00", ["FR*VIA*E1", "FRVIAE2"]), line("a", "2026-03-01 00:00:00+00:00", ["FRVIAE1"], tax_included="YES", tariff_alt_text=[{"language": "en", "text": "x"}, {"language": "fr", "text": "y"}]),
                 line("b", "2026-01-01 00:00:00+00:00", ["FRVIAE3"], end_date_time="2026-12-07T00:00:00Z"), line("c", "2026-01-01 00:00:00+00:00", ["FRVIAE4"], end="2026-12-07 00:00:00+00:00"),
                 line("d", "2026-01-01 00:00:00+00:00", ["FRVIAE5"], start_date_time="2027-01-07T00:00:00Z"), line("e", "2026-01-01 00:00:00+00:00", ["FRVIAE6"], type=None), line("f", "2026-01-01 00:00:00+00:00", [])]
        text = io.StringIO()
        writer = q.csv.DictWriter(text, ("raw", "start", "end", "id_pdc_itinerance"))
        writer.writeheader(), writer.writerows(lines)
        kept, seen = q.current(text.getvalue().encode(), "2026-12-28T12:00:00Z")
        self.assertEqual([(t["id"], t["since"], t["evses"], t["taxIncluded"], t["texts"]) for t in kept], [("a", "2026-03-01T00:00:00Z", ["FRVIAE1"], "YES", ["y"])])
        self.assertEqual((seen["versions"], seen["ended"], seen["not in force"], seen["without a charging point"], seen["not for a payment on the spot"]), (7, 2, 1, 1, 1))
        with mock.patch.object(q, "download", return_value=text.getvalue().encode()), self.assertRaises(ValueError):
            q.collect(d.Stop, d.iso)

    def test_izivia_map_is_read_in_several_days_and_kept(self):
        price = [{"itemType": "charging_location", "rawPricingInfos": ["1€/charge  + 0,3€/kWh"]}, {"itemType": "subscription", "rawPricingInfos": ["0,1€/kWh"]}]
        rows = [{"id_pdc_itinerance": f"FR*OTH*E*OTHR*{n}*{plug}", "coordonneesXY": f"[{2 + (n - 1000) / 50}, 47.0]"} for n in range(1000, 2100) for plug in range(1, 3 if n == 1050 else 2)]
        asked = []

        def request(path, method="GET", body=None):
            asked.append(path)
            if path == "map/markers":
                return 200, [{"id": f"m{n}", "pos": [2 + (n - 1000) / 50, 47.0]} for n in range(1000, 1100)] + [{"id": "other", "pos": [2.0005, 47.0]}, {"id": "far", "pos": [2.01, 47.5]}]
            name = path.split("/")[1]
            if "pricing-info-items" in path:
                return 200, price
            return 200, {"name": "HYPER U", "legacyId": "FR*SOD*P*FAST*3*_*_*_" if name == "other" else f"FR*SOD*P*OTHR*{name[1:]}*_*_*_"}
        read = lambda before: z.collect(d.Stop, d.iso, rows, d.spot, d.key, before)
        with mock.patch.object(z, "request", request), mock.patch.object(z, "QUESTIONS", 20):
            first, report = read({})
            self.assertEqual(report["sentences"], ["10 OTHR: 1€/charge + 0,3€/kWh"])
            self.assertEqual((len(first["places"]), first["places"][0]["number"], report["priced"], report["register places"]), (10, "1000", 10, 1100))
            self.assertIn({"id": "m1050", "family": "OTHR", "number": "1050", "name": "HYPER U", "lat": 47.0, "lon": 3.0, "texts": ["1€/charge + 0,3€/kWh"], "at": first["generatedAt"]}, first["places"])
            asked.clear()
            second, _ = read(first)
            self.assertEqual((len(second["places"]), "map/markers" in asked, any("m1050" in a for a in asked)), (20, False, False))
        self.assertFalse([p for p in asked if "far" in p])
        # Asked to slow down: what was read is kept. Refused: nothing is.
        left = [6]

        def tired(path, method="GET", body=None):
            left[0] -= 1
            return request(path, method, body) if left[0] >= 0 else (429, "")
        with mock.patch.object(z, "request", tired):
            third, report = read(second)
            self.assertEqual((len(third["places"]), report["asked to slow down"]), (23, True))
        for status in (403, 429):
            with mock.patch.object(z, "request", lambda *a, **k: (status, "")), self.assertRaises(d.Stop):
                read(third)
        self.assertFalse(z.CODE.fullmatch("FROTHEIZIG10911") or z.CODE.fullmatch("FRIZFEFAST11"))

    def test_izivia_map_ways_of_writing_a_price(self):
        leaf = lambda kind, *texts, **more: {"itemType": kind, "structureType": "leaf", "rawPricingInfos": list(texts), **more}
        charger = lambda names, text: leaf("charging_station", text, chargingStationNames=names)
        node = lambda *chargers, named="": {"itemType": "subscription", "structureType": "node", "subscriptionNames": named, "chargingStations": list(chargers)}
        kinds = [node(charger(["9", "8"], "0,54€/kWh"), charger(["7"], "0,35€/kWh"))]
        self.assertEqual(z.words(kinds), ([], [[["7"], ["0,35€/kWh"]], [["8", "9"], ["0,54€/kWh"]]]))
        self.assertEqual(z.words([leaf("charging_location", "0,5€/kWh")] + kinds), (["0,5€/kWh"], []))
        passes = [leaf("subscription", "0,4€/kWh", subscriptionNames="ACCESS, Abonnement Standard"), leaf("subscription", "0,1€/kWh", subscriptionNames="Mulhouse")]
        self.assertEqual(z.words(passes), (["0,4€/kWh"], []))
        self.assertEqual(z.words(passes[1:]), ([], []))
        self.assertEqual(z.words([node(charger(["7"], "0,1€/kWh"), named="Mulhouse")]), ([], []))
        self.assertEqual(z.words([node({"itemType": "charging_connector", "structureType": "leaf"})]), ([], []))
        self.assertEqual(z.words([]), z.words(None))

    def test_izivia_map_reads_silent_places_again_once(self):
        rows = [{"id_pdc_itinerance": f"FR*IGF*E*FRAI*{n}*1", "coordonneesXY": f"[{2 + (n - 1000) / 50}, 47.0]"} for n in range(1000, 2000)]
        asked = []

        def request(path, method="GET", body=None):
            asked.append(path)
            if "pricing-info-items" in path:
                return 200, [{"itemType": "subscription", "structureType": "leaf", "subscriptionNames": "ACCESS", "rawPricingInfos": ["0,4€/kWh"]}]
            return 200, {"name": "GF", "legacyId": f"FR*SOD*P*FRAI*{path.split('/')[1][1:]}*_*_*_"}
        now, at = d.iso(), lambda n: f"47.0,{2 + (n - 1000) / 50}"
        before = {"mapAt": now, "done": {at(n): now for n in range(1000, 2000)}, "near": {at(n): [[f"m{n}", 47.0, 2 + (n - 1000) / 50]] for n in (1000, 1001)},
                  "places": [{"id": f"m{n}", "family": "FRAI", "number": str(n), "name": "GF", "lat": 47.0, "lon": 2 + (n - 1000) / 50, "texts": t, "at": now} for n, t in ((1000, ["0,5€/kWh"]), (1001, []))]}
        with mock.patch.object(z, "request", request):
            after, _ = z.collect(d.Stop, d.iso, rows, d.spot, d.key, before)
            self.assertEqual(([p["texts"] for p in after["places"]], {p.split("/")[1] for p in asked}), ([["0,5€/kWh"], ["0,4€/kWh"]], {"m1001"}))
            asked.clear()
            z.collect(d.Stop, d.iso, rows, d.spot, d.key, after)
        self.assertEqual(asked, [])

    def test_izivia_map_reads_a_crowded_square_again_in_four(self):
        from unittest.mock import patch
        import izivia_map_weekly as w
        def request(path, method="GET", body=None):
            square = body["square"]
            crowded = square["zoom"] < 10 and abs(square["centerLng"] - 2) < .7 and abs(square["centerLat"] - 48.6) < .5
            return 200, [{"id": f"{square}-{i}" if crowded else "one", "pos": [2, 48]} for i in range(10000 if crowded else 1)]
        with patch.object(w, "request", request):
            found, largest, squares = w.markers(d.Stop)
        self.assertEqual((largest, squares[8]), (1, 168))
        self.assertTrue(squares[9] and squares[9] % 4 == 0 and squares[10] % 4 == 0)
        with patch.object(w, "request", lambda *a: (200, [{"id": 1, "pos": [2, 48]}] * 10000)), self.assertRaises(ValueError):
            w.markers(d.Stop)

    def test_register_texts_keep_the_words_and_their_dates(self):
        row = lambda n, text, day="2026-12-01": {"id_pdc_itinerance": f"FR*PVD*E{n}", "tarification": text, "nom_operateur": "P", "datagouv_dataset_id": "d", "date_maj": day}
        rows = [row(n, " 0,66 €  TTC par kWh", "2026-10-02" if n % 2 else "2026-12-01") for n in range(10001)] + [row(20000, "Payant"), row(20001, "https://a.fr/1"), row(20002, "0,1 € " * 90)]
        with mock.patch.object(d, "register", lambda work: iter(rows)):
            files, primary, report = d.irvetexts(None, None)
            document = json.loads(d.gzip.decompress(files[primary]))
            self.assertEqual([(r["text"], r["oldest"], r["newest"], len(r["evses"])) for r in document["rows"]], [("0,66 € TTC par kWh", "2026-10-02", "2026-12-01", 10001)])
            self.assertEqual(report["with a figure"], 10003)
        with mock.patch.object(d, "register", lambda work: iter(rows[:50])), self.assertRaises(ValueError):
            d.irvetexts(None, None)

    def test_coverage_bound(self):
        d.bounded("x", 5, 100)
        with self.assertRaises(ValueError):
            d.bounded("x", 6, 100)


if __name__ == "__main__":
    unittest.main()

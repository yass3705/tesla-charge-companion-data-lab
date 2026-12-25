import html, io, json, sys, tempfile, unittest, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import official_tariff_cards as cards

PAGES = {k: html.escape(v) for k, v in json.loads((ROOT / "tests/fixtures/official_tariff_cards.json").read_text()).items()}
parse = lambda key, page=None: cards.CARDS[key][1](cards.text(page or PAGES[key]))


class Cards(unittest.TestCase):
    def test_every_card_has_a_real_excerpt(self):
        self.assertEqual(set(PAGES), set(cards.CARDS))
        for key in cards.CARDS:
            parse(key)

    def test_exact_values(self):
        p = parse("plenitude_it")
        self.assertEqual([(p[k]["pricePerKwh"], p[k]["eurPerMinute"]) for k in ("quick", "fast", "fast_plus_ultrafast")], [(0.65, 0.12), (0.85, 0.2), (0.9, 0.3)])
        self.assertEqual(p["quick"]["exemptLocalWindows"], [{"start": "23:00", "end": "07:00"}])
        e = parse("enel_it")
        self.assertEqual(e["basic"]["AC"], {"day": 0.73, "night": 0.57})
        self.assertEqual((e["super"]["DC"]["night"], e["explorer"]["HPC"]["day"], e["super"]["monthlyFeeEur"], e["explorer"]["monthlyFeeEur"]), (0.58, 0.72, 4, 12))
        self.assertEqual(parse("duferco_it")["quick_fast_le_100kw"], {"peak": 0.74, "offPeak": 0.56})
        self.assertEqual(parse("freetox_it"), {"AC": 0.5, "DC": 0.65, "HPC": 0.79})
        self.assertEqual(parse("enbw_de")["DC"], {"pricePerKwh": 0.77, "afterMinutes": 30, "eurPerMinute": 0.24})
        self.assertEqual(parse("evpass_ch")["tiers"][0], {"maxKw": 22, "pricePerKwh": 0.65, "sessionFee": 1.5})
        self.assertNotIn("perMinute", parse("move_ch")["AC"])
        self.assertEqual(parse("aral_de"), {"dcOver50": .79, "dcUpTo50": .69, "ac": .59, "next": {"from": "2027-01-01", "dcOver50": .76, "dcUpTo50": .66, "ac": .56}})
        self.assertNotIn("next", parse("aral_de", PAGES["aral_de"].split(" Neue Ladepreise")[0] + PAGES["aral_de"][PAGES["aral_de"].index(" Bei Aral pulse Lade"):]))

    def test_german_ad_hoc_pages(self):
        self.assertEqual([parse(k) for k in ("ewego_adhoc_de", "sachsenenergie_de", "pfalzwerke_de", "aldisued_de")], [{"pricePerKwh": .84}, {"pricePerKwh": .5}, {"ac": .58, "dcUpTo50": .79, "dcOver50": .79}, {"upTo22": .29, "upTo50": .44, "from150": .47}])
        self.assertEqual(parse("newenergie_de"), {k: {"pricePerKwh": p, "afterMinutes": m, "eurPerMinute": .15} for k, p, m in (("ac", .65, 240), ("dcUpTo50", .65, 90), ("dcOver50", .79, 60))})

    def test_french_pages(self):
        self.assertEqual(parse("shell_fr"), {"dcOver50": .61, "ac": .39, "bankDcOver50": .65, "bankAc": .39, "cardSessionFeeEur": .35})
        f = parse("fastned_fr")
        self.assertEqual((f["FR"], f["GB"]), ({"direct": .61, "app": .549, "gold": .43, "goldMonthly": 5.99}, {"direct": .79, "app": .711, "gold": .55, "goldMonthly": 4.99}))
        self.assertEqual(parse("bppulse_fr"), {"upTo44": .43, "from45To149": .46, "from150To400": .59})
        self.assertEqual(parse("pluginn_fr"), {"direct": .59, "basic": .46, "intense": .39, "afterMinutes": 60, "eurPerMinute": .3})
        self.assertEqual((parse("iecharge_fr")["pricePerKwh"], parse("izivia_mamp_fr"), parse("ubitricity_fr")), (.25, {"ac22": .38, "dc24": .44}, {"ac": .49, "dc": .59, "acSessionFeeEur": 1}))
        t = parse("totalenergies_fr")
        self.assertEqual((t["upTo50"], t["over50"], t["afterMinutes"], t["eurPerMinute"], t["keptAt"], len(t["keptStations"])), (.55, .65, 45, .5, .59, 6))
        r = parse("totalenergies_promo_fr")
        self.assertEqual((r["usual"], r["always"], r["afternoon"]["pricePerKwh"], r["night"]["pricePerKwh"], len(r["stationLists"])), (.65, .49, .49, .39, 3))
        self.assertEqual(parse("totalenergies_zen_fr"), {"monthlyEur": 3.9, "discountPercent": 15, "fromKw": 50})

    def test_linked_documents_are_read_with_the_page(self):
        url, _ = cards.CARDS["totalenergies_promo_fr"]
        base = "https://chargeplus.totalenergies.com/wp-inside/uploads/2026/09/"
        page = "<p>texte</p>" + "".join(f'<a href="{base}{n}.pdf">liste</a>' for n in ("b", "a", "b"))
        found = cards.words_of("totalenergies_promo_fr", url, page.encode(), lambda u, language: u.encode())
        self.assertEqual(found, "texte liste liste liste " + " ".join(f"[linked document {n}.pdf {cards.sha((base + n + '.pdf').encode())}]" for n in "ab"))
        book = io.BytesIO()
        with zipfile.ZipFile(book, "w") as z:
            z.writestr("xl/sharedStrings.xml", "<sst><si><t>Carte</t></si><si><r><t xml:space=\"preserve\">ultra </t></r><r><t>(&gt;50 kW)</t></r></si></sst>")
            z.writestr("xl/worksheets/sheet1.xml", '<worksheet><row><c r="A1" t="s"><v>1</v></c><c r="B1" s="2"/></row><row><c r="A2" t="s"><v>0</v></c><c r="B2" s="1"><v>0.61</v></c></row></worksheet>')
        self.assertEqual(cards.sheet_words(book.getvalue()), "ultra (>50 kW) Carte 0.61")

    def test_changed_wording_or_contradiction_yields_nothing(self):
        for key, old, new in (("plenitude_it", "60 minuti", "alcuni minuti"), ("enel_it", "Sconto di 0,05€", "Sconto di 0,06€"),
                              ("duferco_it", "Domenica e festivi 0,56", "Domenica e festivi 0,60"), ("migrol_ch", "&lt; 64 kW", "&lt; 70 kW"),
                              ("move_ch", "DC ab", "AC + CHF 0.25 / Min. DC ab"), ("lidl_ch", "0.62 CHF", "sofort"), ("enbw_de", "77 ct/kWh", "7 ct/kWh"),
                              ("aral_de", "Neue Ladepreise ab", "Neue Preise ab"), ("aldisued_de", "bis 50 kW", "bis 100 kW"), ("sachsenenergie_de", "ohne Vertrag", "mit Vertrag"),
                              ("newenergie_de", "nach 90 Minuten Ultra", "nach 60 Minuten Ultra"), ("pfalzwerke_de", "AC:", "AC ab"), ("ewego_adhoc_de", "aktuell", "ab"), ("aral_de", "fällt keine Standzeitgebühr an", "fällt eine Standzeitgebühr an"),
                              ("shell_fr", "&gt;50 kW", "&gt;43 kW"), ("fastned_fr", "£ 0,79", "£ 1,79"), ("bppulse_fr", "ne comprennent pas", "comprennent"), ("iecharge_fr", "320 kW", "160 kW"),
                              ("pluginn_fr", "1 heure de", "2 heures de"), ("sigeif_fr", "2024", "2027"), ("izivia_mamp_fr", "24 kW", "25 kW"), ("ubitricity_fr", "uniquement sur", "sur"),
                              ("totalenergies_fr", "Sur 6 stations", "Sur 7 stations"), ("totalenergies_promo_fr", "nuit.pdf", "nuit pdf"), ("totalenergies_zen_fr", "prix public", "prix")):
            self.assertIn(old, PAGES[key], key)
            with self.assertRaises(ValueError, msg=key):
                parse(key, PAGES[key].replace(old, new))
        with self.assertRaises(ValueError):
            parse("freetox_it", PAGES["freetox_it"] + " AC: €0,55/kWh DC: €0,65/kWh HPC: €0,79/kWh")

    def test_one_unreadable_page_never_blocks_the_others(self):
        by_url = {url: (json.dumps({"a": [1, {"text": PAGES[key]}]}) if url.endswith(".json") else PAGES[key]).encode() for key, (url, _) in cards.CARDS.items()}
        node = lambda key: {"props": [{"nodeType": "text", "value": html.unescape(PAGES[key]).split("Normalladen")[0]}, {"nodeType": "text", "value": "Normalladen" + html.unescape(PAGES[key]).split("Normalladen", 1)[1]}]}
        drawn = {cards.CARDS["newenergie_de"][0]: '<p>NEW</p><script id="__NEXT_DATA__" type="application/json">' + json.dumps(node("newenergie_de")) + "</script>",
                 cards.CARDS["aldisued_de"][0]: '<app-root></app-root><script src="main-CX32SJ2X.js" type="module"></script>',
                 "https://www.e-ladestation.aldi-sued.de/main-CX32SJ2X.js": 'f(1,"li"),h(2,"ALDI S\\xDCD l\\xE4dst \\u2013 ' + '"),p(),h(3,"'.join(html.unescape(PAGES["aldisued_de"]).replace(" Schnell-", "|Schnell-").replace(" Ultra", "|Ultra").split("|")) + '")'}
        def read(url, language):
            if "enel.it" in url:
                raise OSError("refused")
            if url in drawn:
                return drawn[url].encode()
            return by_url[url]
        with tempfile.TemporaryDirectory() as folder:
            found, failures = cards.collect(Path(folder), lambda: "2026-12-25T00:00:00Z", read)
            self.assertEqual(set(failures), {"enel_it"})
            self.assertEqual(len(found), len(cards.CARDS) - 1)
            row = json.loads((Path(folder) / "manifest.json").read_text())["sources"][0]
            raw = (Path(folder) / row["artifact"]).read_bytes()
            self.assertEqual((cards.sha(raw), len(raw)), (row["sha256"], row["files"][0]["bytes"]))
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(SystemExit):
            cards.collect(Path(folder), lambda: "x", lambda *a: (_ for _ in ()).throw(OSError("down")))


if __name__ == "__main__":
    unittest.main()

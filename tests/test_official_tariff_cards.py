import html, io, json, re, sys, tempfile, types, unittest, unittest.mock, urllib.error, urllib.parse, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import official_tariff_cards as cards

PAGES = {k: html.escape(v) for k, v in json.loads((ROOT / "tests/fixtures/official_tariff_cards.json").read_text()).items()}
# Several cards are read on one page.
SAME = {"aral_lu": "aral_de", "ccvba_fr": "simone_fr", "eranovum_fr": "eranovum_es", "ionity_abroad_fr": "ionity_fr", **{f"allego_{c}": "allego_fr" for c in ("be", "nl", "de", "it", "es")}}
PAGES.update({card: PAGES[page] for card, page in SAME.items()})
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
        head, new, end = re.split("Neue Ladepreise ab .*? folgende Preise: | (?=Bei Aral pulse Lade)", PAGES["aral_de"])
        intro, old = head.split("Netzwerk ")
        after = f"{intro}Netzwerk {new} Preise gültig bis zum 31.12.2026 {old}{end}"  # The page of 1 January 2027: new grid first, old one below.
        self.assertEqual(cards.aral_de(after, today="2027-01-01"), {"dcOver50": .76, "dcUpTo50": .66, "ac": .56})
        with self.assertRaises(ValueError):
            cards.aral_de(after, today="2026-12-31")
        self.assertNotIn("next", parse("aral_de", PAGES["aral_de"].split(" Neue Ladepreise")[0] + PAGES["aral_de"][PAGES["aral_de"].index(" Bei Aral pulse Lade"):]))

    def test_german_ad_hoc_pages(self):
        self.assertEqual([parse(k) for k in ("ewego_adhoc_de", "sachsenenergie_de", "pfalzwerke_de", "aldisued_de")], [{"pricePerKwh": .84}, {"pricePerKwh": .5}, {"ac": .58, "dcUpTo50": .79, "dcOver50": .79}, {"upTo22": .29, "upTo50": .44, "from150": .47}])
        self.assertEqual(parse("newenergie_de"), {k: {"pricePerKwh": p, "afterMinutes": m, "eurPerMinute": .15} for k, p, m in (("ac", .65, 240), ("dcUpTo50", .65, 90), ("dcOver50", .79, 60))})

    def test_german_blocking_fee_hours(self):
        self.assertEqual(parse("ewego_late_de"), {"late": []})
        for key, kinds, after, rate, start, end in (("berlinerstadtwerke_de", ["AC"], 240, .02, "06:00", "22:00"), ("swbbonn_de", ["AC", "DC"], 240, .1, "08:00", "22:00"),
                                                    ("nergie_de", ["AC"], 240, .1, "08:00", "20:00"), ("rewag_de", ["AC", "DC"], 120, .02, "09:00", "19:00")):
            self.assertEqual(parse(key), {"late": [{"kinds": kinds, "afterMinutes": after, "eurPerMinute": rate, "from": start, "to": end}]}, key)

    def test_french_pages(self):
        self.assertEqual(parse("shell_fr"), {"dcOver50": .61, "ac": .39, "bankDcOver50": .65, "bankAc": .39, "cardSessionFeeEur": .35})
        f = parse("fastned_fr")
        self.assertEqual((f["FR"], f["GB"]), ({"direct": .61, "app": .549, "gold": .43, "goldMonthly": 5.99}, {"direct": .79, "app": .711, "gold": .55, "goldMonthly": 4.99}))
        self.assertEqual(parse("bppulse_fr"), {"upTo44": .43, "from45To149": .46, "from150To400": .59})
        self.assertEqual(parse("ionity_fr"), {"direct": .55, "app": .52, "plans": {"motion": {"kwh": .39, "monthlyEur": 5.99}, "power": {"kwh": .31, "monthlyEur": 11.99}},
                                              "late": {"afterMinutes": 60, "eurPerMinute": .1, "startedBetween": ["06:00", "22:00"], "maximumEur": 50}})
        abroad = parse("ionity_abroad_fr")
        self.assertEqual({c: (v["currency"], v["direct"], v["app"], v["plans"]["motion"]["kwh"], v["plans"]["power"]["kwh"]) for c, v in abroad.items()}, {
            "BE": ("EUR", .75, .71, .53, .43), "CH": ("CHF", .8, .76, .57, .46), "DE": ("EUR", .72, .68, .51, .41), "ES": ("EUR", .66, .62, .47, .37),
            "GB": ("GBP", .83, .79, .59, .47), "IT": ("EUR", .85, .8, .6, .48), "NL": ("EUR", .76, .72, .54, .43), "PT": ("EUR", .63, .59, .44, .37)})
        self.assertEqual((abroad["GB"]["plans"]["power"]["monthly"], abroad["CH"]["late"]), (10.5, {"afterMinutes": 60, "perMinute": .09, "startedBetween": ["06:00", "22:00"], "maximum": 46.5}))
        self.assertEqual(parse("pluginn_fr"), {"direct": .59, "basic": .46, "intense": .39, "afterMinutes": 60, "eurPerMinute": .3})
        self.assertEqual((parse("iecharge_fr")["pricePerKwh"], parse("izivia_mamp_fr"), parse("ubitricity_fr")), (.25, {"ac22": .38, "dc24": .44}, {"ac": .49, "dc": .59, "acSessionFeeEur": 1}))
        t = parse("totalenergies_fr")
        self.assertEqual((t["upTo50"], t["over50"], t["afterMinutes"], t["eurPerMinute"], t["keptAt"], len(t["keptStations"])), (.55, .65, 45, .5, .59, 6))
        r = parse("totalenergies_promo_fr")
        self.assertEqual((r["usual"], r["always"], r["afternoon"]["pricePerKwh"], r["night"]["pricePerKwh"], len(r["stationLists"])), (.65, .49, .49, .39, 3))
        self.assertEqual(parse("totalenergies_zen_fr"), {"monthlyEur": 3.9, "discountPercent": 15, "fromKw": 50})

    def test_luxembourg_pages(self):
        now = parse("chargy_lu")
        prices = lambda card: [(t["kind"], {who: p["kwh"] for who, p in t["prices"].items()}) for t in card["zones"]["all"]]
        self.assertEqual((now["from"], prices(now)), ("2026-10-01", [("AC", {"direct": .568, "app": .528}), ("DC", {"direct": .62, "app": .6185})]))
        self.assertEqual((now["next"]["from"], prices(now["next"])), ("2027-01-01", [("AC", {"direct": .59, "app": .564}), ("DC", {"direct": .6, "app": .596})]))
        # Once the first period is over, the page may keep one column only.
        alone = html.unescape(PAGES["chargy_lu"]).replace("Prix du 1 er octobre 2026 au 31 décembre 2026 ", "")
        for old in ("52,80", "61,85", "56,80", "62,00"):
            alone = alone.replace(old + " c€/kWh TTC ", "")
        self.assertEqual((parse("chargy_lu", html.escape(alone))["from"], prices(parse("chargy_lu", html.escape(alone)))), ("2027-01-01", prices(now["next"])))
        self.assertEqual([prices(parse(k)) for k in ("lidl_lu", "q8_lu", "aral_lu")], [[("AC", {"direct": .5, "app": .45}), ("DC", {"direct": .68, "app": .55})], [("AC", {"direct": .68}), ("DC", {"direct": .68})], [("DC", {"app": .65})]])

    def test_portuguese_pages(self):
        shop = parse("continente_pt")["zones"]["all"]
        self.assertEqual([(t["kind"], t["over"], t["upTo"], t["prices"]["app"]["kwh"]) for t in shop], [("AC", 0, 22.2, .35), ("DC", 0, 120, .41), ("DC", 120, 350, .45)])
        self.assertEqual(shop[0]["prices"]["app"]["idle"], {"graceMinutes": 15, "eurPerMinute": .2})
        soon = parse("atlante_pt")
        self.assertEqual((soon["zones"]["all"], soon["next"]["from"], soon["next"]["zones"]["all"][0]["prices"]), ([], "2027-01-01", {"app": {"kwh": .6}}))
        now = parse("atlante_pt", PAGES["atlante_pt"].replace("Novo preço único e transparente – A partir de 1 de janeiro de 2027", ""))
        self.assertEqual((now["zones"], "next" in now), (soon["next"]["zones"], False))

    def test_spanish_page(self):
        self.assertEqual(parse("repsol_es"), {"normal": .36, "rapid": .48, "ultraRapid": .62})

    def test_british_pages(self):
        self.assertEqual(parse("osprey_gb"), {"contactless": {"ultraRapid": .84, "rapid": .79}, "app": [{"from": "07:00", "to": "20:00", "kwh": .75}, {"from": "20:00", "to": "07:00", "kwh": .69}]})

    def test_qwello_exact_points(self):
        prices = [(p["prices"]["direct"], p["evses"]) for p in parse("qwello_fr")["points"]]
        self.assertIn({"kwh": .3, "late": [{"afterMinutes": 0, "eurPerMinute": .02, "nightCap": {"eur": 3.6, "from": "21:00", "to": "07:00"}}]}, [p for p, _ in prices])
        self.assertIn({"kwh": .12}, [p for p, _ in prices])
        self.assertTrue(all(code.startswith("FRQWC") for _, codes in prices for code in codes))
        self.assertIn({"kwh": .59, "perMinute": .02}, [p["prices"]["direct"] for p in parse("qwello_de")["points"]])
        for old, new in (('"gracePeriodMinutes": 0', '"gracePeriodMinutes": 5'), ('"maxCostTime"', '"maxCost"'), ("FRQWC", "FRXXX"), ('"currency": "EUR"', '"currency": "GBP"')):
            with self.subTest(new), self.assertRaises(ValueError):
                parse("qwello_fr", PAGES["qwello_fr"].replace(html.escape(old), html.escape(new)))

    def test_every_public_network_page_is_read(self):
        for key in cards.networks.CARDS:
            with self.subTest(key):
                parse(key)

    def test_french_public_networks(self):
        price = lambda key, kind, power, who="direct", zone="all": next(t["prices"][who] for t in parse(key)["zones"][zone] if t["kind"] == kind and t["over"] < power <= t["upTo"])
        self.assertEqual(price("mobive_fr", "AC", 22, zone="64"), {"kwh": .55, "startedKwh": True, "late": [{"afterMinutes": 180, "eurPerMinute": .09, "from": "07:00", "to": "23:00"}], "maximum": 50})
        self.assertEqual(price("mobive_fr", "DC", 150, "abonnement", "16 17 19 23 24 33 40 47 87"), {"kwh": .57, "startedKwh": True, "late": [{"afterMinutes": 30, "eurPerMinute": .1}], "maximum": 50})
        self.assertEqual([price("mobisdec_fr", kind, power)["kwh"] for kind, power in (("DC", 180.1), ("DC", 120.8), ("AC", 43.5), ("DC", 30.4), ("AC", 7.4))], [.62, .57, .52, .47, .42])
        self.assertEqual((price("echarge50_fr", "DC", 120), price("echarge50_fr", "AC", 22, "abonnement")["kwh"]), ({"kwh": .55, "idle": {"graceMinutes": 15, "eurPerMinute": .5}}, .38))
        self.assertEqual((price("ouestcharge_fr", "AC", 22.1, zone="29"), price("ouestcharge_fr", "DC", 180, zone="35")),
                         ({"kwh": .4, "sessionFee": 1}, {"kwh": .55, "sessionFee": 1, "late": [{"afterMinutes": 60, "eurPerMinute": .2, "maximumEur": 50}]}))
        self.assertEqual((price("morbihan_fr", "AC", 18)["perMinute"], price("morbihan_fr", "DC", 180, "abonnement")["late"][0]["afterMinutes"], price("rouen_fr", "DC", 90.4)["kwh"]), (.025, 240, .65))
        self.assertEqual(price("aube_fr", "AC", 18), {"kwh": .5, "unitWh": 6000})
        self.assertEqual([price("reveo_fr", kind, power, zone=zone)["kwh"] for zone, kind, power in (("09 11 48 65", "AC", 22.1), ("09 11 48 65", "AC", 43.5), ("66", "DC", 25), ("09 11 48 65", "DC", 25), ("34", "AC", 22.1), ("46", "DC", 53), ("12", "DC", 50))], [.4, .55, .46, .55, .4, .59, .5])
        self.assertEqual(price("reveo_fr", "AC", 22, "abonnement", "12")["late"], [{"afterMinutes": 180, "eurPerMinute": .075, "from": "07:00", "to": "22:00"}])
        self.assertEqual(price("reveo_fr", "AC", 22, zone="12")["late"][0]["afterMinutes"], 120)
        self.assertEqual([(h["from"], h["kwh"]) for h in price("tarnais_fr", "DC", 96)["hours"]], [("07:00", .55), ("21:00", .38)])
        self.assertEqual((price("aqui_fr", "DC", 180, "abonnement")["kwh"], price("te53_fr", "DC", 43.2), price("te61_fr", "AC", 18)), (.49, {"kwh": .87, "sessionFee": 2}, {"kwh": .46, "perMinute": .03}))
        self.assertEqual([price("regard_fr", "AC", 22.1, who)["late"][0]["afterMinutes"] for who in ("direct", "abonnement")], [120, 180])
        self.assertEqual((price("modulo_fr", "DC", 24), price("modulo_fr", "DC", 150)["kwh"]), ({"kwh": .4, "late": [{"afterMinutes": 120, "eurPerMinute": .07, "from": "08:00", "to": "20:00"}]}, .5))
        self.assertEqual((price("alterbase_fr", "AC", 18), price("alterbase_fr", "DC", 50, "abonnement")), ({"kwh": .528, "sessionFee": .996}, {"kwh": .528}))
        self.assertEqual([round(f["eurPerMinute"] * 60, 4) for f in price("larecharge_fr", "AC", 22, "abonnement")["late"]], [5.7, 1.425])
        self.assertEqual([price("grandlyon_fr", "DC", 100, who)["kwh"] for who in ("direct", "standard", "frequence")], [.55, .5, .4])

    def test_prices_of_the_time_plugged_in(self):
        price = lambda key, kind, power, who="direct", zone="all": next(t["prices"][who] for t in parse(key)["zones"][zone] if t["kind"] == kind and t["over"] < power <= t["upTo"])
        night = {"from": "20:00", "to": "08:00", "flat": 5, "extraKwh": {"over": 20, "eurPerKwh": .38}}
        self.assertEqual([price("grandlyon_fr", *p, "standard")["stay"] for p in (("AC", 7.4), ("DC", 24))], [[{"from": "08:00", "to": "20:00", "tiers": [[0, r, 1]]}, night] for r in (.041667, .083333)])
        dark = lambda flat: {"from": "23:00", "to": "07:00", "flat": flat}
        self.assertEqual(price("wiiiz_fr", "AC", 22, zone="urban")["stay"], [{"from": "07:00", "to": "23:00", "tiers": [[0, 3, 60], [60, 2, 30]]}, dark(3)])
        self.assertEqual(price("wiiiz_fr", "AC", 22, "abonnement", "other")["stay"], [{"from": "07:00", "to": "23:00", "tiers": [[0, 2, 60], [60, 2, 60], [240, 1, 30]]}, dark(2)])
        self.assertEqual(price("nice_fr", "AC", 22), {"stay": [{"from": "08:00", "to": "20:00", "tiers": [[0, 3.5, 60], [60, 4, 60], [180, 5, 60], [300, 7, 60]]},
                                                              {"from": "20:00", "to": "08:00", "tiers": [[0, 2, 60]], "cap": 12}], "stayFromPlugIn": True})
        self.assertEqual([price("nice_fr", "DC", p, who)["stay"][0]["tiers"] for p, who in ((50, "direct"), (360, "abonnement"))], [[[0, 5, 15], [45, 10, 15]], [[0, 5, 15], [45, 15, 15]]])
        self.assertEqual(price("sded52_fr", "DC", 50), {"kwh": .59, "startedKwh": True, "idle": {"graceMinutes": 0, "connectedMinutes": 60, "blockMinutes": 15, "blockEur": 2, "exempt": ["21:00", "08:00"]}})

    def test_a_card_that_is_a_document(self):
        with unittest.mock.patch.object(cards.subprocess, "run", return_value=types.SimpleNamespace(returncode=0, stdout="Première\n  heure   3,50 €".encode())) as run:
            self.assertEqual(cards.words_of("nice_fr", "https://example.org/a", b"%PDF-1.7", None), "Première heure 3,50 €")
        self.assertEqual(run.call_args.kwargs["input"], b"%PDF-1.7")

    def test_more_french_networks(self):
        price = lambda key, kind, power, who="direct", zone="all": next(t["prices"][who] for t in parse(key)["zones"][zone] if t["kind"] == kind and t["over"] < power <= t["upTo"])
        self.assertEqual([price("lidl_fr", *x)["kwh"] for x in (("AC", 22), ("DC", 150))], [.29, .39])
        self.assertEqual(price("ilewatt_fr", "AC", 22), {"kwh": .35, "idle": {"graceMinutes": 0, "eurPerMinute": .03, "exempt": ["23:00", "08:00"]}})
        self.assertEqual([h["kwh"] for h in price("ilewatt_fr", "AC", 18, "abonnement")["hours"]], [.29, .25])
        self.assertEqual((price("effia_fr", "AC", 7.4), len(parse("effia_fr")["stations"])), ({"kwh": .4, "sessionFee": 1.5}, 198))
        self.assertEqual((price("indigo_fr", "AC", 7.4, "carte", "usual"), price("indigo_fr", "AC", 7.4, "carte", "own")), ({"kwh": .45, "sessionFee": .49, "late": [{"afterMinutes": 600, "eurPerMinute": .05}]}, {"kwh": .3, "perMinute": .03}))
        self.assertTrue({"Parking gare d'Aix-en-Provence TGV P3 - EFFIA", "Parking gare de Metz - EFFIA"} <= set(parse("effia_fr")["stations"]))
        self.assertEqual((price("saemes_fr", "AC", 7.4), price("sydev_fr", "DC", 150.4), price("sowatt_fr", "AC", 22)), ({"kwh": .5, "sessionFee": .5}, {"kwh": .59, "sessionFee": 2}, {"kwh": .54}))
        self.assertEqual(price("easycharge_fr", "AC", 22, zone="usual, normal station"), {"kwh": .39, "startedKwh": True, "afterUnknown": True})
        self.assertEqual(price("easycharge_fr", "DC", 150, zone="05, fast station")["late"], [{"afterMinutes": 60, "eurPerMinute": .2}])
        self.assertEqual(price("easycharge_fr", "AC", 43, zone="71, fast station")["late"], [{"afterMinutes": 120, "eurPerMinute": .133333, "stepMinutes": 15}])
        self.assertEqual([price("metropolis_fr", "AC", 22, zone=z)["idle"]["eurPerMinute"] for z in ("all", "Express")], [.1, .2])
        self.assertEqual((price("metropolis_fr", "DC", 150, "abonnement", "Express")["kwh"], price("metropolis_fr", "AC", 3.7)["kwh"], price("metropolis_fr", "AC", 7.4, zone="Neuilly")), (.53, .44, {"kwh": .53, "afterUnknown": True}))
        self.assertEqual(price("simone_fr", "DC", 50)["idle"]["hours"][0], {"from": "07:00", "to": "23:00", "eurPerMinute": .12})
        self.assertEqual((price("ccvba_fr", "AC", 22)["maximum"], [h["kwh"] for h in price("ccvba_fr", "AC", 22, "abonnement")["hours"]]), (30, [.5, .35]))
        self.assertEqual((price("wiiiz_fr", "DC", 50, "abonnement", "other")["kwh"], price("leplein_fr", "DC", 300)["kwh"], price("dream_fr", "DC", 50)["kwh"], price("adp_fr", "AC", 3.7)), (.24, .58, .59, {"kwh": .42, "sessionFee": 1}))
        self.assertEqual(price("moduloepinal_fr", "AC", 22)["hours"][1], {"from": "22:00", "to": "08:00", "kwh": .33})
        self.assertEqual([h["kwh"] for h in price("modulomarne_fr", "AC", 22)["hours"]], [.29, .39, .29, .39])
        metz = price("cagmetz_fr", "AC", 22)
        self.assertEqual((metz["hours"][0], metz["late"]), ({"from": "08:30", "to": "20:00", "kwh": .29, "perMinute": .029}, [{"afterMinutes": 240, "eurPerMinute": .16, "from": "08:30", "to": "20:00", "phase": "idle"}]))
        self.assertEqual(price("cagmetz_fr", "DC", 50, "abonnement")["late"], [{"afterMinutes": 90, "eurPerMinute": .15, "phase": "idle"}])
        self.assertEqual([price(k, "AC", 22)["hours"][0]["kwh"] for k in ("cagpompey_fr", "cagmad_fr", "cagmadon_fr", "cagvermois_fr", "cagsaintois_fr", "cagmaizieres_fr")], [.27] * 5 + [.25])
        self.assertEqual([price("emotum_fr", "DC", 240, who)["kwh"] for who in ("direct", "abonnement")], [.75, .49])
        self.assertEqual([price("eranovum_fr", "DC", p, "app")["kwh"] for p in (60, 150)], [.51, .56])

    def test_blue_terminal_changes_its_grid_on_the_printed_day(self):
        read, page = cards.networks.labornebleue_fr, cards.text(PAGES["labornebleue_fr"])
        now, later = read(page, "2026-12-31")["zones"]["all"], read(page, "2027-01-01")["zones"]["all"]
        self.assertEqual([f["eurPerMinute"] for f in now[0]["prices"]["direct"]["late"]], [.075, .058333])
        self.assertEqual((now[-1]["prices"]["direct"]["kwh"], [t["prices"]["direct"]["kwh"] for t in later]), (.5, [.38, .38, .42, .45]))
        with self.assertRaises(ValueError):
            read(page.replace("Supérieur à 22", "Supérieur à 24"), "2026-12-31")

    def test_other_countries(self):
        price = lambda key, kind, power, who="direct", zone="all": next(t["prices"][who] for t in parse(key)["zones"][zone] if t["kind"] == kind and t["over"] < power <= t["upTo"])
        self.assertEqual([[price(f"allego_{c}", "DC", p, who)["kwh"] for p in (50, 300) for who in ("plus", "app", "direct")] for c in ("be", "nl", "de", "it", "es")],
                         [[.49, .69, .75] * 2, [.49, .69, .79] * 2, [.39, .59, .66, .39, .59, .76], [.7, .7, .7, .55, .75, .81], [.4, .4, .4, .39, .49, .55]])
        self.assertEqual([t["kind"] for c in ("be", "nl", "de") for t in parse(f"allego_{c}")["zones"]["all"]], ["DC"] * 6)  # Their AC price is a range.
        self.assertEqual([price("interparking_be", "AC", 11, zone=z) for z in ("all", "Brussels Airport")], [{"kwh": .6, "sessionFee": .4, "perMinute": .01}, {"kwh": .6, "sessionFee": .4}])
        self.assertEqual([price("totalenergies_nl", "AC", 11, zone=z)["kwh"] for z in ("Zuidwest", "Zuidwest: Westland", "Rotterdam", "Amsterdam", "Friesland")], [.38, .37, .38, .45, .41])
        self.assertEqual((price("totalenergies_nl", "DC", 50, zone="Den Haag")["kwh"], len(parse("totalenergies_nl")["zones"])), (.71, 15))
        self.assertEqual(([h["kwh"] for h in price("totalenergies_gb", "AC", 7)["hours"]], price("totalenergies_gb", "DC", 150)["kwh"], parse("totalenergies_gb")["currency"]), ([.68, .64], .85, "GBP"))
        camden = parse("totalenergies_gb")["postcodes"]
        self.assertEqual([price("totalenergies_gb", *x)["kwh"] for x in (("AC", 22, "direct", "Camden V1"), ("AC", 7, "direct", "Camden V2"), ("DC", 150, "direct", "Camden rapid"), ("DC", 50))], [.5, .46, .61, .77])
        self.assertTrue("NW6 4HB" in camden["Camden V1"] and "NW6 1UG" in camden["Camden V2"] and "NW8 0BL" in camden["Camden rapid"])
        self.assertEqual(price("chargebrussels_be", "AC", 22, "app"), {"kwh": .55, "minimumKwh": 5, "afterUnknown": True})
        self.assertEqual([price("iplanet_it", *x)["kwh"] for x in (("AC", 22, "app"), ("DC", 300, "app"), ("DC", 300))], [.6, .74, .79])
        self.assertEqual([price("fastway_it", *x) for x in (("AC", 22.08), ("DC", 120))], [{"kwh": .68, "afterUnknown": True}, {"kwh": .88, "afterUnknown": True}])
        self.assertEqual([price("acciona_es", *x)["kwh"] for x in (("AC", 22), ("AC", 43), ("DC", 50))], [.35, .55, .55])
        self.assertEqual((price("pogo_gb", "DC", 200)["kwh"], price("electrip_it", "DC", 400, "app")["kwh"], price("electrip_it", "AC", 22)["kwh"]), (.65, .75, .75))
        self.assertEqual(price("eranovum_es", "DC", 60, "app"), {"hours": [{"from": "09:00", "to": "16:00", "kwh": .43}, {"from": "16:00", "to": "09:00", "kwh": .46}], "idle": {"graceMinutes": 30, "eurPerMinute": .25}})
        self.assertEqual((parse("eze_de")["flat"]["startHours"][0], parse("entega_de")["dcOver50"], parse("aldinord_de")["from150"]), ({"start": "04:00", "end": "20:00", "eurPerMinute": .02}, {"pricePerKwh": .55, "eurPerMinute": .1, "afterMinutes": 120}, .45))
        self.assertEqual((parse("leipzig_de")["ac"], parse("leipzig_de")["next"]), (.54, {"from": "2027-01-01", "ac": .517, "dcUpTo50": .617, "dcOver50": .617}))

    def test_one_page_per_car_park(self):
        parks = parse("contipark_de")
        self.assertEqual(parks["parks"], [{"page": "muenchen/tiefgarage-oberanger", "street": "Oberanger 27", "postcode": "80331", "pricePerKwh": .55, "upToKw": 11}, {"page": "aachen/parkhaus-grosskoelnstrasse", "street": "Seilgraben 45", "postcode": "52062", "pricePerKwh": .55, "upToKw": 11}])
        self.assertEqual(parks["withoutPrice"], ["koeln/tiefgarage-heumarkt"])
        # Two prices on one page: which charger has which is not said.
        two = parse("contipark_de", PAGES["contipark_de"].replace("je kWh 0,55", "je kWh 0,55 € je kWh 0,65", 1))
        self.assertEqual((len(two["parks"]), two["withoutPrice"]), (1, ["muenchen/tiefgarage-oberanger", "koeln/tiefgarage-heumarkt"]))
        # Three prices, then the three ways to pay in the same order.
        three = PAGES["contipark_de"].replace("je kWh 0,55 €", "je kWh 0,54 € je kWh 0,66 € je kWh 0,67 €", 1).replace("Direkte Zahlung", "Flextarif via E.ON Drive-App bzw. Ladekarte (für registrierte Nutzer) Flextarif via E.ON Drive-App (ohne Registrierung) Direkte Zahlung", 1)
        self.assertEqual(parse("contipark_de", three)["parks"][0]["pricePerKwh"], .67)
        lyon = parse("lyonairport_fr")
        day = lambda eur: {"kwh": .38, "late": [{"afterMinutes": 1440, "eurPerMinute": round(eur / 1440, 6), "stepMinutes": 1440}]}
        self.assertEqual([t["prices"]["direct"] for t in lyon["zones"]["P2"]], [day(5), {"kwh": .47, "late": [{"afterMinutes": 45, "eurPerMinute": .2}]}, {"kwh": .59, "late": [{"afterMinutes": 45, "eurPerMinute": .2}]}])
        self.assertEqual((lyon["zones"]["P5"][0]["prices"]["direct"], lyon["declared"], "P0" in lyon["zones"]), (day(1), {"P2": 40, "P5": 164}, False))

        def read(url, language):
            if url.endswith("arcaden/"):
                raise urllib.error.HTTPError(url, 404, "gone", {}, None)
            address = {"@type": "ParkingFacility", "address": {"streetAddress": "Oberanger 27", "postalCode": "80331"}}
            return ('<script type="application/ld+json">' + json.dumps([{"@type": "WebSite"}, address]) + "</script><p>Tiefgarage</p>").encode()
        words = cards.words_of("contipark_de", "", b"", read)
        self.assertTrue(words.startswith("[page schwerin/parkhaus-am-schloss] [place Oberanger 27 | 80331] Tiefgarage [page ") and "arcaden" not in words)
        self.assertEqual(words.count("[page "), len(cards.CONTIPARK) - 1)
        with self.assertRaises(OSError):
            cards.words_of("contipark_de", "", b"", lambda *a: (_ for _ in ()).throw(OSError("down")))

    def test_the_last_french_and_belgian_networks(self):
        def price(key, zone, kind, kw, who="direct"):
            [t] = [t for t in parse(key)["zones"][zone] if t["kind"] == kind and t["over"] < kw <= t["upTo"]]
            return t["prices"][who]
        self.assertEqual(price("passpass_fr", "normal", "AC", 22.1), {"kwh": .38, "startedKwh": True, "late": [{"afterMinutes": 180, "eurPerMinute": .08, "from": "07:00", "to": "21:00"}, {"afterMinutes": 180, "eurPerMinute": .02, "from": "21:00", "to": "07:00"}]})
        self.assertEqual([price("passpass_fr", z, "DC", 50, w)["late"][0]["eurPerMinute"] for z, w in (("normal and rapid", "direct"), ("normal and ultra-rapid", "abonne"))], [.4, .2])
        self.assertEqual(price("gmob_fr", "all", "DC", 24), {"kwh": .58, "late": [{"afterMinutes": 120, "eurPerMinute": .1}]})
        self.assertEqual([price("montsaintmichel_fr", "all", *x) for x in (("AC", 22), ("DC", 150))], [{"kwh": .45, "afterUnknown": True}, {"kwh": .5, "afterUnknown": True}])
        self.assertEqual(parse("montsaintmichel_fr", PAGES["montsaintmichel_fr"].replace("prise Type 2", "prise type 2")), parse("montsaintmichel_fr"))
        self.assertEqual(price("metpark_fr", "all", "AC", 7, "abonnement"), {"hours": [{"from": "08:00", "to": "20:00", "kwh": .4}, {"from": "20:00", "to": "08:00", "kwh": .35}], "idle": {"graceMinutes": 30, "eurPerMinute": .04, "exempt": ["20:00", "08:00"]}})
        self.assertEqual(price("antwerp_be", "all", "DC", 150), {"kwh": .73, "idle": {"graceMinutes": 10, "eurPerMinute": .25}})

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
                              ("newenergie_de", "nach 90 Minuten Ultra", "nach 60 Minuten Ultra"), ("pfalzwerke_de", "AC:", "AC ab"), ("ewego_adhoc_de", "aktuell", "ab"),
                              ("ewego_late_de", "weiterhin keine", "eine"), ("berlinerstadtwerke_de", "zwischen 22:00", "ab 22:00"), ("swbbonn_de", "und 22:00", "bis 22:00"), ("nergie_de", "an AC-", "an "), ("rewag_de", "zwischen 09:00", "ab 09:00"), ("aral_de", "fällt keine Standzeitgebühr an", "fällt eine Standzeitgebühr an"),
                              ("repsol_es", "0,62", "0,42"), ("osprey_gb", "8pm-7am", "9pm-7am"), ("osprey_gb", "include VAT", "exclude VAT"),
                              ("shell_fr", "&gt;50 kW", "&gt;43 kW"), ("fastned_fr", "£ 0,79", "£ 1,79"), ("bppulse_fr", "ne comprennent pas", "comprennent"), ("ionity_fr", "0.31 €/kWh power-monthly", "0.41 €/kWh power-monthly"), ("ionity_fr", "plafond de", "maximum de"), ("iecharge_fr", "320 kW", "160 kW"),
                              ("pluginn_fr", "1 heure de", "2 heures de"), ("sigeif_fr", "2024", "2027"), ("mobive_fr", "2h30", "2h"), ("mobisdec_fr", "depuis 15min", "depuis 5min"), ("echarge50_fr", "De 8h à 20h", "De 7h à 20h"),
                              ("ouestcharge_fr", "les premières 45 min", "les premières 30 min"), ("morbihan_fr", "plus de 8h", "plus de 6h"), ("te80_fr", "19h et 9h", "20h et 8h"), ("rouen_fr", "30 min gratuites", "15 min gratuites"),
                              ("ardenne_fr", "/ heure", "/ minute"), ("aube_fr", "6kWh", "5kWh"), ("sdehg_fr", "4 h de", "3 h de"), ("ecocharge77_fr", "4a41", "5a41"), ("volti_fr", "e823", "f823"),
                              ("evadea_fr", "268f", "368f"), ("syder_fr", "64c9", "74c9"), ("sey_fr", "01 mars 2026", "01 mars 2027"), ("soregies_fr", "linked document", "document"), ("reveo_fr", "Au-delà de 2 h", "Au-delà de 3 h"), ("reveo_fr", "[region 48 tarifs-bes]", "[region 48 tarifs-po]"), ("tarnais_fr", "de 4h", "de 5h"), ("aqui_fr", "Entre 7h", "Entre 8h"), ("te53_fr", "50 kW", "43 kW"), ("regard_fr", "de 2h", "de 3h"),
                              ("modulo_fr", "entre 20h", "entre 21h"), ("alterbase_fr", "Pour chaque session", "Par kWh"), ("te61_fr", "la minute", "l’heure"), ("larecharge_fr", "De 7h00", "De 8h00"), ("grandlyon_fr", "45 min", "60 min"), ("nice_fr", "à partir de la 3è heure", "à partir de la 4è heure"), ("sded52_fr", "Pour tout autre opérateur", "Pour les autres opérateurs"), ("izivia_mamp_fr", "24 kW", "25 kW"), ("ubitricity_fr", "uniquement sur", "sur"),
                              ("totalenergies_fr", "Sur 6 stations", "Sur 7 stations"), ("totalenergies_promo_fr", "nuit.pdf", "nuit pdf"), ("totalenergies_zen_fr", "prix public", "prix"),
                              ("lidl_fr", "carte de mobilité*, QR code", "QR code"), ("ilewatt_fr", "23h - 8h", "22h - 8h"), ("saemes_fr", "TTC par KWH", "par KWH"), ("easycharge_fr", "au bout de 2h", "au bout de 3h"), ("sydev_fr", "par acte", "par heure"),
                              ("metropolis_fr", "Après 10min", "Après 20min"), ("labornebleue_fr", "De 23 kVA à 49 kVA", "De 23 kVA à 50 kVA"), ("simone_fr", "23h00 à 7h00", "22h00 à 7h00"), ("ccvba_fr", "7h – 21h", "7h – 22h"), ("wiiiz_fr", "Toutes les zones", "Zone 1"),
                              ("sowatt_fr", "CB ou RFID", "RFID"), ("effia_fr", "b35790", "c35790"), ("indigo_fr", "Pour Biarritz, Nevers", "Pour Biarritz, Paris"), ("leplein_fr", "ni abonnement", "un abonnement"), ("dream_fr", "surfacturation", "facturation"), ("adp_fr", "au service +", "au service ou"), ("moduloepinal_fr", "De 22 h", "De 23 h"),
                              ("modulomarne_fr", "8h – 22h", "8h – 21h"), ("cagmetz_fr", "8h30 à 20h", "8h à 20h"), ("cagpompey_fr", "SANS ABONNEMENT 0€", "SANS ABONNEMENT 2€"), ("cagmaizieres_fr", "par kWh entamé", "par kWh"), ("allego_be", "[Belgium]", "[Belgique]"),
                              ("allego_de", "Pay as you go", "Guest"), ("interparking_be", "¹ Sauf", "¹ Avec"), ("totalenergies_nl", "geen blokkeertarieven", "blokkeertarieven"), ("totalenergies_gb", "7AM–8PM", "7AM–9PM"), ("pogo_gb", "per kWh", "from"), ("totalenergies_gb", "Rapid (DC 50kW)", "Rapid (DC 75kW)"),
                              ("chargebrussels_be", "après 6 heures", "après 4 heures"), ("iplanet_it", "Qualsiasi potenza", "Fino a 150 kW"), ("fastway_it", "60 minuti", "30 minuti"), ("acciona_es", "de más de 22 kW", "de más de 43 kW"), ("emotum_fr", "36 RUE FRIANT", "RUE FRIANT"),
                              ("electrip_it", "tutta la rete italiana", "alcune stazioni"), ("eranovum_es", "16:00 - 09:00", "17:00 - 09:00"), ("eranovum_fr", "DC 60 kW", "DC 50 kW"), ("eze_de", "inclusive of VAT", "exclusive of VAT"), ("entega_de", "brutto pro kWh AC", "netto pro kWh AC"),
                              ("aldinord_de", "neue Adhoc-Ladetarife", "neue Ladetarife"), ("contipark_de", "Direkte Zahlung an", "Zahlung per Karte an"), ("antwerp_be", "10 minuten", "enkele minuten"), ("passpass_fr", "1er avril 2025", "1er avril 2027"),
                              ("gmob_fr", "carte bancaire", "badge"), ("montsaintmichel_fr", "0,30€/kWh", "0,32€/kWh"), ("metpark_fr", "45 min après", "60 min après"), ("lyonairport_fr", "après 45min", "après 60min"), ("leipzig_de", "inkl. 19", "zzgl. 19"),
                              ("chargy_lu", "1 er janvier 2027 Chargy", "1 er août 2026 Chargy"), ("chargy_lu", "56,80 c€/kWh TTC", ""), ("lidl_lu", "Tarif via Lidl.lu", "Tarif"), ("q8_lu", "Chez nos partenaires", "Partout"), ("q8_lu", "au Luxembourg", "en Belgique"), ("aral_lu", "Luxemburg - 0,65", "Luxemburg 0,65"), ("continente_pt", "[Até 120 kW] – 0,41", "[Até 120 kW] – desde 0,41"), ("continente_pt", "incluem IVA", "sem IVA"), ("atlante_pt", "(50 kW ou mais)", "")):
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
        eze = re.search(r"(0,\d\d€) /kWh \+ (Charging during.*?hour) (Start.*?) (Charging at.*?hour) (Start.*?) (All .*?VAT)", html.unescape(PAGES["eze_de"]))
        drawn[cards.CARDS["eze_de"][0]] = '<script type="module" crossorigin src="/assets/index-BZmsI676.js"></script>'
        drawn[cards.CARDS["eze_de"][0] + "assets/index-BZmsI676.js"] = '{"pricing.day.title":"Laden bei Tag: 1,20€ pro Stunde"' + "".join(f',"pricing.{k}":"{v}"' for k, v in zip(("price.kwh", "day.title", "day.time", "night.title", "night.time", "disclaimer"), ("/kWh", *eze.groups()[1:]))) + f'}};p.jsx("p",{{children:"{eze[1]}"}})'
        words = html.unescape(PAGES["reveo_fr"])
        drawn[cards.CARDS["reveo_fr"][0]] = json.dumps({"data": {"regions": [{"id": a, "tarif_id": b, "active": True} for a, b in re.findall(r"\[region (\w+) ([a-z-]+)\]", words)],
                                                                 "tarifs": [{"id": a, "content": html.escape(b)} for a, b in re.findall(r"\[tariff ([a-z-]+)\](.*?)(?=\[tariff |$)", words)]}})

        tables = re.findall(r"\[([A-Z][A-Za-z ]+)\]([^\[]*)", html.unescape(PAGES["allego_fr"]))
        drawn[cards.CARDS["allego_fr"][0]] = "".join(f'<a href="https://www.allego.eu/pricing/?lang=en#pricing-{n}" class="x"><span>Showing prices for  {name}</span></a>' for n, (name, _) in enumerate(tables)) \
            + "".join(f'<div id="pricing-{n}" class="tab"><p>{html.escape(words)} Charge and pay as you go No app or card required</p></div>' for n, (_, words) in enumerate(tables)) + "<p>FAQ</p>"
        for key in ("mobisdec_fr", "aube_fr"):  # Pages drawn by their own script.
            home = cards.CARDS[key][0]
            drawn[home] = '<script type="module" src="/assets/index-0a1b2c3d.js"></script>'
            drawn[home + "assets/index-0a1b2c3d.js"] = "a('<p>" + html.unescape(PAGES[key]).replace("'", "\\'").replace("€", "\\u20ac") + "</p>',2)"

        site = lambda key: {url: ("<p>" + html.escape(m[1]) + "</p>").encode() for (name, url) in cards.SITES[key].items() for m in [re.search(rf"\[page {re.escape(name)}\] (?:\[place [^\]]*\] )?(.*?)(?=\[page |$)", html.unescape(PAGES[key]))] if m}
        sites = {**site("contipark_de"), **site("lyonairport_fr")}
        home = '<script type="application/ld+json">{"@type": "ParkingFacility", "address": {"streetAddress": "Oberanger 27", "postalCode": "80331"}}</script>'

        def read(url, language):
            if url in sites:
                return (home.encode() if "contipark" in url else b"") + sites[url]
            if "enel.it" in url or any(url in pages.values() for pages in cards.SITES.values()):
                raise OSError("refused") if "enel.it" in url else urllib.error.HTTPError(url, 404, "gone", {}, None)
            if url == cards.networks.QWELLO:
                return html.unescape(PAGES["qwello_fr"]).encode()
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

    def test_a_website_often_down_keeps_its_last_reading_and_its_date(self):
        self.assertEqual({urllib.parse.urlsplit(cards.CARDS[k][0]).netloc for k in cards.READINGS}, {"www.evzen.com", "ilewatt.fr", "www.enodrive.lu", "atlante.energy"})
        def read(url, language):
            if any(host in url for host in ("evzen.com", "ilewatt.fr", "enodrive.lu", "atlante.energy")):
                raise OSError("HTTP Error 503")
            return b"other page"
        only = {k: v for k, v in cards.CARDS.items() if k in cards.READINGS} | {"seen": ("https://example.org/", lambda t: {"kwh": 1})}
        with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.object(cards, "CARDS", only):
            found, failures = cards.collect(Path(folder), lambda: "2027-01-05T00:00:00Z", read)
        self.assertEqual((set(failures), set(found)), (set(cards.READINGS), {*cards.READINGS, "seen"}))
        for key, kept in cards.READINGS.items():
            self.assertEqual((found[key]["fetchedAt"], found[key]["tariff"]), (kept["readAt"], only[key][1](kept["text"])))
        with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.object(cards, "CARDS", only):
            late, _ = cards.collect(Path(folder), lambda: "2027-04-01T00:00:00Z", read)  # The next grid of Chargy is not known: no old price.
        self.assertEqual(set(cards.READINGS) - set(late), {"chargy_lu", "atlante_pt"})

    def test_websites_side_by_side_but_one_request_at_a_time_on_each(self):
        import threading, time
        only = {f"n{i}": (f"https://site{i % 4}.example/{i}", lambda body: {"kwh": 1}) for i in range(12)}
        now, most, busy, lock = {}, {}, [0, 0], threading.Lock()

        def read(url, language):
            host = urllib.parse.urlsplit(url).netloc
            with lock:
                now[host] = now.get(host, 0) + 1
                most[host], busy[0] = max(most.get(host, 0), now[host]), busy[0] + 1
                busy[1] = max(busy)
            time.sleep(.02)
            with lock:
                now[host], busy[0] = now[host] - 1, busy[0] - 1
            return b"page"
        with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.object(cards, "CARDS", only):
            found, failures = cards.collect(Path(folder), lambda: "2026-12-31T00:00:00Z", read)
        self.assertEqual((list(found), failures, set(most.values())), (list(only), {}, {1}))
        self.assertGreater(busy[1], 1)

    def test_out_of_time_still_writes_what_was_read(self):
        only = {f"n{i}": (f"https://one.example/{i}", lambda body: {"kwh": 1}) for i in range(5)}
        hours = iter([0, 0, 400, 800, 1200, 1600])
        with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.object(cards, "CARDS", only):
            found, failures = cards.collect(Path(folder), lambda: "2026-12-31T00:00:00Z", lambda *a: b"page", clock=lambda: next(hours))
            self.assertTrue((Path(folder) / "manifest.json").exists())
        self.assertEqual((list(found), list(failures)), (["n0", "n1", "n2"], ["n3", "n4"]))

    def test_a_refusal_is_not_asked_again(self):
        for code, asked in ((403, 1), (404, 1), (503, 3)):
            opened = unittest.mock.Mock(side_effect=lambda request, **k: (_ for _ in ()).throw(urllib.error.HTTPError(request.full_url, code, "no", {}, None)))
            with unittest.mock.patch.object(cards.urllib.request, "urlopen", opened), unittest.mock.patch.object(cards.time, "sleep"), self.assertRaises(urllib.error.HTTPError):
                cards.fetch(f"https://refusal{code}.example/", "fr")
            self.assertEqual(opened.call_count, asked)

    def test_missing_links_are_followed_and_a_root_is_never_added(self):
        from unittest import mock
        served = {"http://ca/b": b"-----BEGIN CERTIFICATE b", "http://ca/a": b"-----BEGIN CERTIFICATE a", "http://ca/root": b"-----BEGIN CERTIFICATE root"}
        said = {"leaf": ("http://ca/b", False), served["http://ca/b"].decode(): ("http://ca/a", False), served["http://ca/a"].decode(): ("http://ca/root", False), served["http://ca/root"].decode(): (None, True)}
        context = mock.Mock(verify_flags=cards.ssl.VERIFY_X509_PARTIAL_CHAIN)
        with mock.patch.object(cards.ssl, "get_server_certificate", return_value="leaf"), mock.patch.object(cards.ssl, "create_default_context", return_value=context), mock.patch.object(cards, "described", said.get), \
             mock.patch.object(cards.urllib.request, "urlopen", lambda request, timeout: io.BytesIO(served[request.full_url])):
            cards.chain("example.org")
            self.assertEqual(context.load_verify_locations.call_args.kwargs, {"cadata": "-----BEGIN CERTIFICATE b\n-----BEGIN CERTIFICATE a"})
            self.assertFalse(context.verify_flags & cards.ssl.VERIFY_X509_PARTIAL_CHAIN)
            said["leaf"] = ("http://ca/root", False)
            with self.assertRaisesRegex(ValueError, "incomplete certificate chain"):
                cards.chain("example.org")


if __name__ == "__main__":
    unittest.main()

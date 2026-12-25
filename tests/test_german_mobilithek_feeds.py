import datetime, pathlib, sys, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import german_mobilithek_feeds as m

NOW = datetime.datetime(2026, 12, 25, 12, tzinfo=datetime.timezone.utc)
say = lambda value: {"values": [{"lang": "de", "value": value}]}


def price(kind, value, start=None, end=None, cap=None, hours=None, since="2025-03-31T22:00:00Z", tax=True):
    out = {"priceType": {"value": kind}, "value": value, "taxIncluded": tax}
    if start is not None:
        out["timeBasedApplicability"] = {"fromMinute": start, **({"toMinute": end} if end is not None else {})}
    if cap is not None:
        out["priceCap"] = cap
    if hours:
        out["overallPeriod"] = {"overallStartTime": since, "validPeriod": [{"recurringTimePeriodOfDay": [{"startTimeOfPeriod": hours[0] + ":00+00:00", "endTimeOfPeriod": hours[1] + ":00+00:00"}]}]}
    return out


def rate(*prices, pay=None, policy="adHoc"):
    return {"ratePolicy": {"value": policy}, "applicableCurrency": ["EUR"], "energyPrice": list(prices), **({"payment": {"paymentMeans": [{"value": p} for p in pay]}} if pay else {})}


def point(n, *rates, dc=False):
    return {"aegiElectricChargingPoint": {"idG": f"p{n}", "currentType": {"value": "dc" if dc else "ac"}, "externalIdentifier": [{"identifier": f"DE*HHM*E{n}", "typeOfIdentifier": {"value": "extendedG", "extendedValueG": "evseId"}}],
            "connector": [{"connectorType": {"value": "iec62196T2COMBO" if dc else "iec62196T2"}, "maxPowerAtSocket": 150000.0 if dc else 22000.0}], "electricEnergy": [{"energyRate": list(rates)}] if rates else []}}


def station(n, lat, *points, operator="Werk"):
    return {"idG": f"s{n}", "operator": {"afacAnOrganisation": {"name": say(operator)}}, "refillPoint": list(points), "locationReference": {"locPointLocation": {"pointByCoordinates": {"pointCoordinates": {"latitude": lat, "longitude": 10.0}},
            "locLocationExtensionG": {"FacilityLocation": {"address": {"postcode": "20095", "city": say("Hamburg"), "addressLine": [{"order": 1, "type": {"value": "houseNumber"}, "text": say("5")}, {"order": 0, "type": {"value": "street"}, "text": say("Ring")}]}}}}}}


def table(*stations):
    return {"payload": {"aegiEnergyInfrastructureTablePublication": {"publicationTime": "2026-12-25T01:00:00Z", "energyInfrastructureTable": [{"energyInfrastructureSite": [{"idG": "site", "name": say("Erika Mustermann"), "energyInfrastructureStation": list(stations)}]}]}}}


class Mobilithek(unittest.TestCase):
    def read(self, *prices, **more):
        return m.tariff([rate(*prices, **more)], NOW)

    def test_plain_and_session_prices(self):
        got = self.read(price("pricePerKWh", .4900000095), price("basePrice", 1.99))
        self.assertEqual((got["tax_included"], [e["price_components"][0] for e in got["elements"]]), ("YES", [{"type": "ENERGY", "price": .49}, {"type": "FLAT", "price": 1.99}]))

    def test_an_energy_price_repeated_in_every_step_is_given_once(self):
        got = self.read(price("pricePerKWh", .64, 0, 30), price("pricePerMinute", 0, 0, 30), price("pricePerKWh", .64, 30, hours=("00:00", "23:59")), price("pricePerMinute", .02, 30, hours=("00:00", "23:59")))
        self.assertEqual(got["elements"], [{"price_components": [{"type": "ENERGY", "price": .64}]}, {"price_components": [{"type": "TIME", "price": 0}], "restrictions": {"max_duration": 1800}},
                                           {"price_components": [{"type": "TIME", "price": 1.2}], "restrictions": {"min_duration": 1800}}])

    def test_hours_and_caps_are_kept(self):
        got = self.read(price("pricePerKWh", .5), price("pricePerMinute", .1, 240, cap=12, hours=("08:00", "22:00")))
        self.assertEqual(got["elements"][1], {"price_components": [{"type": "TIME", "price": 6, "price_cap": 12}], "restrictions": {"min_duration": 14400, "start_time": "08:00", "end_time": "22:00"}})
        two = self.read(price("pricePerKWh", .5, hours=("08:00", "22:00")), price("pricePerKWh", .4, hours=("22:00", "08:00")))
        self.assertEqual([e["restrictions"]["start_time"] for e in two["elements"]], ["08:00", "22:00"])

    def test_the_terminal_price_comes_first_and_nothing_is_guessed(self):
        both = [rate(price("pricePerKWh", .59), pay=["mobileAccount"]), rate(price("pricePerKWh", .69), price("basePrice", 1.5), pay=["qrCode"]), rate(price("pricePerKWh", .69), pay=["paymentCreditCard"])]
        self.assertEqual(len(m.tariff(both, NOW)["elements"]), 1)
        self.assertEqual(len(m.tariff(both[:2], NOW)["elements"]), 2)
        for bad in (self.read(price("basePrice", 1)), self.read(price("pricePerKWh", .5), price("other", 1)), self.read(price("pricePerKWh", .5, tax=None)), self.read(price("pricePerKWh", .5), policy="contract"),
                    self.read(price("pricePerKWh", .5, hours=("00:00", "23:59"), since="2027-03-31T22:00:00Z"))):
            self.assertIsNone(bad)

    def test_places_states_and_links(self):
        paid = rate(price("pricePerKWh", .5))
        static = table(station(1, 53.0, point(1, paid), point(2)), station(2, 53.0002, point(3, paid, dc=True)), station(3, 53.01, point(4, paid)), station(4, 53.0, point(5), operator="Anderes Werk"))
        states = {"messageContainer": {"payload": [{"refillPointStatus": [{"aegiElectricChargingPointStatus": {"reference": {"idG": "p2"}, "status": {"value": "outOfOrder"}, "lastUpdated": "2026-12-01"}}]}]}}
        places, tariffs, links, unread = m.convert(static, states, NOW)
        self.assertEqual([[e["id"][-2:] for e in p["evses"]] for p in places], [["E1", "E2", "E3"], ["E4"], ["E5"]])
        self.assertEqual((places[0]["address"], places[0]["city"], places[0]["evses"][1]["state"], len({p["original_id"] for p in places})), ("Ring 5", "Hamburg", "OUTOFORDER", 3))
        self.assertEqual((len(tariffs), links[0]["evses"], unread), (1, ["DE*HHM*E1", "DE*HHM*E3", "DE*HHM*E4"], {"no rate": 2}))
        self.assertNotIn("Mustermann", str(places))  # A site can bear the name of a private person.

    def test_a_feed_that_is_no_longer_open_is_not_read(self):
        asked = []

        def read(url):
            asked.append(url)
            return {**terms, "accessRights": "http://x/PUBLIC", "contractOffer": {"providerApprovalRequired": closed}}
        # Neither a feed that asks for a contract nor one with other terms is ever downloaded.
        free = "https://w3id.org/mdp/schema/license#LICENSE_FREE_USE_OPEN_DATA"
        for terms, closed in (({"standardLicense": "http://dcat-ap.de/def/licenses/cc-zero", "rights": free}, True), ({"standardLicense": None, "rights": "https://w3id.org/mdp/schema/license#OTHER"}, False),
                              ({"standardLicense": "http://dcat-ap.de/def/licenses/other", "rights": free}, False), ({"rights": free, "conditionForUse": "ask first"}, False)):
            asked = []
            self.assertEqual(m.read_feeds(NOW, read), {})
            self.assertTrue(len(asked) == len(m.OFFERS) and not any("noauth" in url for url in asked))
        # Open data without a named licence is read: here its file is cut short, and the whole reading is refused.
        terms, closed = {"standardLicense": None, "rights": free}, False
        with self.assertRaisesRegex(ValueError, "incomplete file"):
            m.read_feeds(NOW, read)


if __name__ == "__main__":
    unittest.main()

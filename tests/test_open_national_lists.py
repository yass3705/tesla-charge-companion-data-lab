import json, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import open_national_lists as lists

HEAD = '<p:payload xmlns:p="http://datex2.eu/schema/3/d2Payload" xmlns:c="http://datex2.eu/schema/3/common" xmlns:l="http://datex2.eu/schema/3/locationReferencing" xmlns:e="http://datex2.eu/schema/3/energyInfrastructure" xmlns:f="http://datex2.eu/schema/3/facilities" xmlns:x="http://www.w3.org/2001/XMLSchema-instance">'


def site(ident, hours='<f:operatingHours x:type="fac:OpenAllHours"/>', points=""):
    return f'''<e:energyInfrastructureSite id="{ident}" version="1"><f:name><c:values><c:value lang="fr">Gare  de Test</c:value></c:values></f:name>{hours}
<f:locationReference x:type="loc:PointLocation"><l:pointByCoordinates><l:pointCoordinates><l:latitude>49.6</l:latitude><l:longitude>6.1</l:longitude></l:pointCoordinates></l:pointByCoordinates>
<l:_pointLocationExtension><l:facilityLocation><l:address><l:postcode>L-1234</l:postcode><l:city>Ville</l:city><l:countryCode>LU</l:countryCode><l:addressLine order="0"><l:type>street</l:type><l:text>1, rue X</l:text></l:addressLine></l:address></l:facilityLocation></l:_pointLocationExtension></f:locationReference>
<f:operator x:type="fac:OrganisationSpecification" id="1"><f:name><c:values><c:value lang="en">Opérateur</c:value></c:values></f:name></f:operator><e:energyInfrastructureStation id="1">{points}</e:energyInfrastructureStation></e:energyInfrastructureSite>'''


def point(code, form="iec62196T2", mode="mode3AC3p", watts=22000):
    return f'<e:refillPoint id="a"><f:externalIdentifier>{code}</f:externalIdentifier><e:connector><e:connectorType>{form}</e:connectorType><e:chargingMode>{mode}</e:chargingMode><e:maxPowerAtSocket>{watts}</e:maxPowerAtSocket></e:connector></e:refillPoint>'


def week(*rows):
    return '<f:operatingHours x:type="fac:OperatingHoursSpecification"><f:overallPeriod><c:overallStartTime>2026-01-01T00:00:00Z</c:overallStartTime>' + "".join(
        f"<c:validPeriod><c:recurringTimePeriodOfDay><c:startTimeOfPeriod>{a}</c:startTimeOfPeriod><c:endTimeOfPeriod>{b}</c:endTimeOfPeriod></c:recurringTimePeriodOfDay><c:recurringDayWeekMonthPeriod><c:applicableDay>{d}</c:applicableDay></c:recurringDayWeekMonthPeriod></c:validPeriod>" for d, a, b in rows) + "</f:overallPeriod></f:operatingHours>"


KML = '''<kml xmlns="http://www.opengis.net/kml/2.2"><Document>%s</Document></kml>'''
PLACE = '''<Placemark><name>SuperChargy - Aire</name><address>%s</address><ExtendedData><Data name="CPnum"><value>3</value></Data>%s</ExtendedData><Point><coordinates>5.97,49.63</coordinates></Point></Placemark>'''
DEVICE = lambda name, kw, n: '<Data name="chargingdevice"><value>' + json.dumps({"id": 1, "name": name, "connectors": [{"id": i, "name": name, "maxchspeed": kw, "connector": i + 1, "description": "AVAILABLE"} for i in range(n)]}) + "</value></Data>"


class Lists(unittest.TestCase):
    def test_european_format(self):
        raw = (HEAD + site("A", points=point("LU*AAA*E1") + point("LU*AAA*E2", "iec62196T2COMBO", "mode4DC", 150000) + point("LU*AAA*E3", watts=0)) + "</p:payload>").encode()
        [place] = lists.datex(raw)
        self.assertEqual((place["name"], place["address"], place["postcode"], place["city"], place["lat"], place["lon"], place["operator"]), ("Gare de Test", "1, rue X", "L-1234", "Ville", 49.6, 6.1, "Opérateur"))
        self.assertEqual([(p["code"], p["plugs"]) for p in place["points"]], [("LU*AAA*E1", [["iec62196T2", "AC", 22.0]]), ("LU*AAA*E2", [["iec62196T2COMBO", "DC", 150.0]]), ("LU*AAA*E3", [["iec62196T2", "AC", 0.0]])])
        self.assertEqual(place["hours"], [[d, "00:00", "24:00"] for d in range(7)])

    def test_the_portuguese_name_of_the_address(self):
        raw = (HEAD + site("A", points=point("PT*AAA*E1")) + "</p:payload>").replace("_pointLocationExtension", "_locationReferenceExtension").encode()
        self.assertEqual([(p["address"], p["postcode"], p["city"]) for p in lists.datex(raw)], [("1, rue X", "L-1234", "Ville")])
        with self.assertRaisesRegex(ValueError, "without an address"):
            lists.read_country("LU", lambda url: (HEAD + "".join(site(str(i), points=point(f"LU*AAA*E{i}")) for i in range(180)) + "</p:payload>").replace("_pointLocationExtension", "_other").encode() if "22f9" not in url else (KML % (PLACE % ("Aire Sud, L-8309 Capellen Luxembourg", DEVICE("CP2023", 400.0, 3)) * 400)).encode())

    def test_hours(self):
        read = lambda hours: next(lists.datex((HEAD + site("A", hours) + "</p:payload>").encode()))["hours"]
        self.assertEqual(read(week(("monday", "06:00:00", "20:00:00"), ("sunday", "00:00:00", "23:59:00"))), [[0, "00:00", "24:00"], [1, "06:00", "20:00"]])
        for unclear in ("", week(("monday", "20:00:00", "06:00:00")), week(("someday", "06:00:00", "20:00:00")), week(("monday", "", "20:00:00"))):
            self.assertIsNone(read(unclear))

    def test_prices_are_kept_as_written(self):
        rate = lambda policy, fee: (f'<e:electricEnergyMixOverride><e:rates x:type="f:GeneralRateInformation"><f:energyPricingPolicy><f:pricingPolicy>{policy}</f:pricingPolicy><f:minimumDeliveryFee>{fee}</f:minimumDeliveryFee></f:energyPricingPolicy>'
                                    '<f:applicableCurrency>EUR</f:applicableCurrency><f:overallPeriod><c:overallStartTime>2026-12-01T00:00:00.000Z</c:overallStartTime></f:overallPeriod></e:rates></e:electricEnergyMixOverride>')
        plug = lambda code, *rates: f'<e:refillPointStatus><f:reference targetClass="fac:FacilityObject" id="{code}"/><f:status>available</f:status>{"".join(rates)}</e:refillPointStatus>'
        raw = (HEAD + plug("AMD-1", rate("pricePerDeliveryUnit", "0.11"), rate("flatRate", "0.26")) + plug("AMD-2") + "</p:payload>").encode()
        found = lists.prices(raw)
        self.assertEqual(found, {"AMD-1": [["pricePerDeliveryUnit", 0.11, "2026-12-01T00:00:00.000Z", ""], ["flatRate", 0.26, "2026-12-01T00:00:00.000Z", ""]]})
        table = lists.price_table([{"operator": "A", "points": [{"plugs": [["iec62196T2", "AC", 22]], "prices": found["AMD-1"]}, {"plugs": [["iec62196T2", "AC", 22]]}]}])
        self.assertEqual(table, {"A": {"AC <=22": [2, 2, ["0.26/start + 0.11/kWh", 1], ["none", 1]]}})
        with self.assertRaises(ValueError):
            lists.prices(raw.replace(b"EUR", b"USD"))

    def test_public_network(self):
        raw = (KML % (PLACE % ("Aire Sud, L-8309 Capellen Luxembourg", DEVICE("CP2023", 400.0, 3) + DEVICE("CP2023", 400.0, 3)) + PLACE % ("Rue X 6, 5539 Remich Luxembourg", DEVICE("CP1", 22.08, 1)))).encode()
        fast, slow = lists.chargy(raw)
        self.assertEqual((fast["address"], fast["postcode"], fast["city"], fast["lat"], fast["lon"], fast["hours"]), ("Aire Sud", "8309", "Capellen", 49.63, 5.97, None))
        self.assertEqual([p["number"] for p in fast["points"]], ["CP2023-1", "CP2023-2", "CP2023-3"])  # Written twice, counted once.
        self.assertEqual((fast["points"][0]["plugs"], slow["points"][0]["plugs"], slow["postcode"]), ([["", "DC", 400.0]], [["", "AC", 22.1]], "5539"))

    def test_a_short_list_is_refused_and_the_archive_is_complete(self):
        kml = (KML % (PLACE % ("Aire Sud, L-8309 Capellen Luxembourg", DEVICE("CP2023", 400.0, 3)) * 400)).encode()
        datex = (HEAD + "".join(site(str(i), points=point(f"LU*AAA*E{i}")) for i in range(180)) + "</p:payload>").encode()
        read = lambda url: kml if "22f9" in url else datex
        with tempfile.TemporaryDirectory() as out:
            summary = lists.collect("LU", Path(out), lambda: "2026-12-28T20:00:00Z", read)
            self.assertEqual((summary["places"], summary["points"], summary["withHours"]), (580, 1380, 180))
            manifest = json.loads((Path(out) / "manifest.json").read_text())
            [row] = manifest["sources"]
            body = (Path(out) / row["artifact"]).read_bytes()
            self.assertEqual((row["source"], lists.sha(body), len(body)), ("LU:open_national", row["sha256"], row["files"][0]["bytes"]))
        with self.assertRaisesRegex(ValueError, "only 1 places"):
            lists.read_country("LU", lambda url: (KML % (PLACE % ("x", DEVICE("CP2023", 400.0, 3)))).encode())


if __name__ == "__main__":
    unittest.main()

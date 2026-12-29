"""Which stations the Mac must read again, from the official files."""
import csv, io, json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import tesla_price_watch as watch


def stations(country, n):
    return [{"id": f"{country}-{i}", "countryCode": country, "latitude": 45 + i / 10, "longitude": 5.0} for i in range(n)]


def places(n, since, mark="a"):
    return [{"place": f"p{i}", "name": f"Lieu {i}", "lat": 45 + i / 10, "lon": 5.0, "since": since, "mark": mark} for i in range(n)]


def tariff(price, *windows):
    out = [{"price_components": [{"type": "ENERGY", "price": p}], "restrictions": {"start_time": a, "end_time": b, "day_of_week": list("1234567")}} for a, b, p in windows]
    return {"party_id": "TSL", "elements": out + [{"price_components": [{"type": "ENERGY", "price": price}]}, {"price_components": [{"type": "PARKING_TIME", "price": 9}], "restrictions": {"min_vehicle_soc": 80}}]}


class Watch(unittest.TestCase):
    def test_hours_of_both_formats_agree(self):
        ocpi = watch.hours(watch.ocpi_windows(tariff(.57, ("00:00", "08:00", .47), ("23:00", "00:00", .47))))
        slot = lambda a, b: {"overallPeriod": {"validPeriod": [{"recurringTimePeriodOfDay": [{"startTimeOfPeriod": a + ":00+01:00", "endTimeOfPeriod": b + ":00+01:00"}]}]}}
        kind = {"priceType": {"value": "pricePerKWh"}}
        datex = watch.hours(watch.datex_windows({"energyPrice": [{**kind, "value": .57}, {**kind, "value": .47, **slot("00:00", "08:00")}, {**kind, "value": .47, **slot("23:00", "00:00")}]}))
        self.assertEqual(ocpi, datex)
        self.assertEqual((ocpi[0], ocpi[32], ocpi[95]), (.47, .57, .47))

    def test_france_keeps_the_list_in_force_and_announces_the_next(self):
        text = io.StringIO(); w = csv.writer(text); w.writerow(["raw", "start", "end", "id_pdc_itinerance"])
        for price, start, end in ((.4, "2026-09-22 22:00:00+00:00", "2026-11-04 23:00:00+00:00"), (.5, "2026-11-04 23:00:00+00:00", ""), (.6, "2027-01-09 23:00:00+00:00", "")):
            w.writerow([json.dumps(tariff(price)), start, end, '["FR*TSL*E1"]'])
        rows = [["FRTSLP1", "Tarbes", "", 45.0, 5.0, "TESLA", 1, [], [["c", "x", "DC", 250.0, 1, [], ["FRTSLE1"]]]]]
        found, info = watch.read_france(text.getvalue().encode(), rows, "2026-12-29")
        self.assertEqual([p["since"] for p in found], ["2026-11-05"])
        self.assertEqual(info["announced"], {"2027-01-10": 1})
        self.assertEqual(found[0]["mark"], watch.mark({json.dumps(watch.hours([(None, None, .5)]))}))

    def test_german_file_must_stay_open_data(self):
        with self.assertRaisesRegex(ValueError, "open data"):
            watch.read_germany({"standardLicense": "contract", "accessRights": "x/PUBLIC"}, {})

    def test_undated_file_counts_only_a_change_we_saw(self):
        S = stations("NL", 3)
        first = watch.follow(places(3, None), {}, S, "2026-12-29")
        self.assertEqual({p["changedOn"] for p in first.values()}, {None})
        now = places(3, None); now[1]["mark"] = "b"
        second = watch.follow(now, first, S, "2027-01-03")
        self.assertEqual([p["changedOn"] for p in second.values()], [None, "2027-01-03", None])
        third = watch.follow(now, second, S, "2027-01-04")
        self.assertEqual(third["p1"]["changedOn"], "2027-01-03")
        out = watch.decide({"NL": third}, {"NL": "2026-12-15", "BE": "2026-12-15"}, S)
        self.assertEqual((out["NL"]["scope"], out["NL"]["stationIds"]), ("all", []))  # one in three is a wave
        self.assertEqual(out["BE"]["scope"], "all")

    def test_a_few_changes_are_read_alone_and_a_reading_clears_them(self):
        S = stations("FR", 20); rows = places(20, "2026-11-05"); rows[4]["since"] = "2026-12-20"
        state = {"FR": watch.follow(rows, {}, S, "2026-12-29")}
        out = watch.decide(state, {"FR": "2026-12-15", "BE": "2026-12-15", "ES": "2026-10-08"}, S)
        self.assertEqual((out["FR"]["scope"], out["FR"]["stationIds"]), ("stations", ["FR-4"]))
        self.assertEqual(out["BE"]["scope"], "none")
        self.assertEqual((out["ES"]["scope"], out["ES"]["because"]), ("all", ["FR"]))
        self.assertEqual(watch.decide(state, {"FR": "2026-12-20"}, S)["FR"]["scope"], "none")
        self.assertIn("Espagne | 08/10/2026 | **Tout le pays**", watch.report({"countries": out, "sources": {}}))

    def test_a_place_unknown_to_tcc_is_named(self):
        S = stations("FR", 2); rows = places(3, "2026-11-05"); rows[1]["lat"] = rows[2]["lat"] = 60
        first = watch.follow(rows[:2], {}, S, "2026-12-29")  # there before the last reading: Tesla does not list it
        self.assertEqual(watch.decide({"FR": first}, {"FR": "2026-12-15"}, S)["FR"]["scope"], "none")
        second = watch.follow(rows, first, S, "2027-01-02")
        out = watch.decide({"FR": second}, {"FR": "2026-12-15"}, S)
        self.assertEqual((out["FR"]["scope"], out["FR"]["newPlaces"]), ("stations", ["Lieu 2"]))
        self.assertEqual(watch.decide({"FR": second}, {"FR": "2027-01-03"}, S)["FR"]["scope"], "none")


if __name__ == "__main__":
    unittest.main()

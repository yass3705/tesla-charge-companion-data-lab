import unittest
from scripts.driveco_official import parse_reference_pricing, parse_inventory
PAGE="""À chacun son rythme Recharge LENTE Faites vos courses en toute tranquilité, vous rechargez à prix éco. 0,39 € / kWh Recharge rapide Besoin de faire une course rapide ? Votre véhicule sera rechargé à votre retour. 0,51 € / kWh Recharge ultra rapide Pas de temps à perdre. Branchez, rechargez, repartez. 0,55 € - 0,59 € / kWh """
class Test(unittest.TestCase):
    def test_exact_reference(self):
        p=parse_reference_pricing(PAGE)
        self.assertEqual(p["slow"]["eurPerKwh"],.39)
        self.assertEqual(p["ultraFast"],{"eurPerKwhMin":.55,"eurPerKwhMax":.59})
        self.assertTrue(p["mustNotReplaceExactStationPrice"])
    def test_changed_price_extracted(self):
        self.assertEqual(parse_reference_pricing(PAGE.replace("0,39","0,41"))["slow"]["eurPerKwh"],.41)
    def test_ambiguity_fails(self):
        for v in [PAGE+PAGE,PAGE.replace("Recharge rapide","Autre plan"),PAGE.replace("0,55 € - 0,59","0,90 € - 0,59"),PAGE.replace("kWh","minute")]:
            with self.assertRaises(RuntimeError):parse_reference_pricing(v)
    def test_static_csv_preserves_age(self):
        p=parse_inventory(b"id_pdc_itinerance;id_station_itinerance;nom_station;date_maj;adresse_station;puissance_nominale\nFRDRVE1;FRDRVP1;Example;2026-07-21;78100 Example;22\n")
        self.assertEqual(p["latestRowUpdateObserved"],"2026-07-21")
        self.assertIsNone(p["publisherLastUpdateKnown"])
        self.assertEqual(p["rowCount"],1)
        self.assertNotIn("recent",p["freshnessStatus"])
        with self.assertRaises(RuntimeError):parse_inventory(b"id_pdc_itinerance;nom_station\n")
if __name__=="__main__":unittest.main()

import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from ionity_station_tariffs import parse_direct_connector
from ionity_station_tariffs_uk import parse_connector
from ionity_tariff_context import capture
class DirectContextTests(unittest.TestCase):
    def base(self,currency):
        return {"uuid":"fixture","maxPower":350000,"type":"CCS","adhocPrice":{"name":"IONITY DIRECT","unit":"kWh","amount":"0.62","currency":currency}}
    def test_explicit_null_vs_missing(self):
        for parse,curr in ((parse_direct_connector,"EUR"),(parse_connector,"GBP")):
            row=self.base(curr);p=parse(row)
            self.assertNotIn("blockingFee",p);self.assertEqual(p["directTariffObservation"]["observedFields"],{"adhocPrice":row["adhocPrice"]})
            row["blockingFee"]=None;p=parse(row)
            self.assertIn("blockingFee",p);self.assertIsNone(p["blockingFee"]);self.assertFalse(p["directTariffObservation"]["completeFeeScopeVerified"])
    def test_exact_fee_and_status(self):
        row=self.base("EUR");row.update(blockingFee={"currency":"EUR","unit":"min","amount":"0.10","graceMinutes":60,"activeFrom":"06:00","maxAmount":50},status="OUT_OF_SERVICE",sessionFee={"amount":0,"currency":"EUR"})
        p=parse_direct_connector(row)
        self.assertEqual(p["blockingFee"],row["blockingFee"])
        self.assertEqual(p["sessionFee"],row["sessionFee"])
        self.assertEqual(p["directTariffObservation"]["observedFields"]["status"],"OUT_OF_SERVICE")
        self.assertFalse(p["directTariffObservation"]["missingIsZero"])
    def test_held_unknown_or_mixed_does_not_invent_zero(self):
        row=self.base("EUR");row.update(blockingFee={"amount":"0.10","accountId":"private"},tariffs=[{"name":"Personal"}])
        p=parse_direct_connector(row)
        self.assertNotIn("blockingFee",p)
        self.assertEqual(p["directTariffObservation"]["heldFields"],["blockingFee","tariffs"])
        self.assertNotIn("accountId",repr(p))
        self.assertFalse(p["directTariffObservation"]["completeFeeScopeVerified"])
if __name__=="__main__":unittest.main()

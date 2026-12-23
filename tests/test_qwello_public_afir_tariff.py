import json,unittest,sys,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from qwello_public_afir_tariff import france
def money(n,p):return {"significand":n,"power":p}
# Exact two observed public-view rows reproduced as fixtures, not a full archive.
def sample():
 return {"id":["FRQWCEV9R5W11","FRQWCEV9R5W12"],"location":"Rue de la Croix Blanche","city":"Allériot","country":"FRA","currency":"EUR","tariff":{"version":"V2","gracePeriodMinutes":0,"chunks":[{"title":"Rate 1","costPerMinute":money(2,-2),"costPerKwh":money(3,-1),"time":{"start":420,"end":1260}},{"title":"Rate 2","costPerMinute":money(2,-2),"costPerKwh":money(3,-1),"time":{"start":1260,"end":420},"maxCostTime":money(36,-1)}]}}
def run(rows):return france(json.dumps(rows).encode())
class Evidence(unittest.TestCase):
 def test_exact_fees(self):
  p=sample();r=run([p]);s=r["stations"][0]
  self.assertEqual(r["franceEvseIds"],2);self.assertEqual(s["raw"],p)
  self.assertEqual([x["energyEurPerKwh"] for x in s["scopes"]],["0.3","0.3"])
  self.assertEqual([x["maxInfrastructureCostEur"] for x in s["scopes"]],[None,"3.6"])
  self.assertEqual(r["held"],[]);self.assertFalse(r["publication"])
 def test_duplicate(self):
  with self.assertRaises(ValueError):run([sample(),sample()])
 def test_country_and_prefix(self):
  p=sample();p["id"][0]="DEQWCE00001"
  with self.assertRaises(ValueError):run([p])
 def test_unknown_fee_is_held(self):
  p=sample();p["tariff"]["chunks"][0]["otherFee"]=money(1,0)
  self.assertIn("unrecognized_fee_fields",run([p])["held"][0]["reasons"])
 def test_incomplete_day_held(self):
  p=sample();p["tariff"]["chunks"][0]["time"]["start"]=480
  self.assertIn("incomplete_day",run([p])["held"][0]["reasons"])
 def test_invalid_money_held(self):
  p=sample();p["tariff"]["chunks"][0]["costPerKwh"]=money(-3,-1)
  self.assertIn("invalid_tariff_chunk",run([p])["held"][0]["reasons"])
 def test_empty_france(self):
  p=sample();p["country"]="DEU"
  with self.assertRaises(ValueError):run([p])
 def test_v1_legacy(self):
  p=sample();day,night=p["tariff"]["chunks"];p["tariff"]={"version":"V1","day":day,"night":night,"gracePeriodMinutes":0}
  self.assertEqual(run([p])["held"],[])
if __name__=="__main__":unittest.main()

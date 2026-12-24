import datetime as d,unittest
from scripts.zewatt_preflight import allow
class Tests(unittest.TestCase):
 def test(self):
  t=d.datetime(2026,12,24,tzinfo=d.timezone.utc)
  self.assertTrue(allow({},t,t))
  self.assertFalse(allow({"providerStop":{"status":403,"retryAfterSeconds":0}},t,t+d.timedelta(days=30)))
  self.assertFalse(allow({"providerStop":{"status":429,"retryAfterSeconds":3600}},t,t+d.timedelta(seconds=3599)))
  self.assertTrue(allow({"providerStop":{"status":429,"retryAfterSeconds":3600}},t,t+d.timedelta(seconds=3600)))
  self.assertFalse(allow({"providerStop":{"status":429,"retryAfterSeconds":None}},t,t+d.timedelta(days=30)))
if __name__=="__main__":unittest.main()

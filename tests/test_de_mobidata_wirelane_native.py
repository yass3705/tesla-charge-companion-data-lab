import datetime as dt
import json
import pathlib
import tempfile
import unittest
import sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import de_mobidata_wirelane_collect as c
from de_mobidata_wirelane_guard import allowed

SOURCE=c.SOURCE
def body(x):
    return json.dumps(x,separators=(",",":")).encode()
def setup():
    registry={"items":[{"uid":SOURCE,"static_status":"ACTIVE","realtime_status":"ACTIVE",
                       "attribution_license":"cc-zero","attribution_url":"https://creativecommons.org/publicdomain/zero/1.0/"}]}
    location={"id":c.LOCATION,"source":SOURCE,"publish":True,"country":"DEU","operator":{"name":"Wirelane GmbH"}}
    return [(200,body(registry),None),(200,body(location),None)]
def page(ids,**kwargs):
    return {"items":[{"id":i,"source":SOURCE} for i in ids],"total_count":len(ids),**kwargs}

class TestBounded(unittest.TestCase):
    def replay(self, seq, expect=True):
        calls=[]
        def fetch(url):
            calls.append(url)
            if not seq: raise AssertionError("extra request")
            return seq.pop(0)
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)/"raw"
            if expect:
                rec=c.collect(root,{"test":True},fetch=fetch,pause=lambda _:None)
            else:
                with self.assertRaises((ValueError, KeyError)):
                    c.collect(root,{"test":True},fetch=fetch,pause=lambda _:None)
                rec=json.loads((root/"receipt.json").read_bytes())
            self.assertEqual(rec["complete"],expect)
            for m in rec["requests"]:
                if "file" in m:self.assertEqual(c.sha((root/m["file"]).read_bytes()),m["sha256"])
            return rec,calls
    def test_terminal_scope_not_fixed_count(self):
        r,calls=self.replay(setup()+[(200,body(page(["1","2"])),None),(200,body(page(["3","4","5"])),None)])
        self.assertEqual(len(calls),4);self.assertEqual(r["scopeCounts"],{"tariff-associations":2,"tariffs":3})
    def test_refusal_stops(self):
        r,calls=self.replay(setup()+[(429,b"rate limit","7200")],False)
        self.assertEqual(len(calls),3);self.assertEqual(r["requests"][-1]["retryAfter"],"7200")
    def test_wrong_source_stops(self):
        r,calls=self.replay(setup()+[(200,body({"items":[{"id":"1","source":"wrong"}],"total_count":1}),None)],False)
        self.assertEqual(len(calls),3)
    def test_duplicate_stops(self):
        r,calls=self.replay(setup()+[(200,body(page(["1","1"])),None)],False)
        self.assertEqual(len(calls),3)
    def test_missing_terminal_row(self):
        r,calls=self.replay(setup()+[(200,body({"items":[{"id":"1","source":SOURCE}],"total_count":2}),None)],False)
        self.assertEqual(len(calls),3)
    def test_wrong_next_path_stops_before_request(self):
        r,calls=self.replay(setup()+[(200,body({"items":[{"id":"1","source":SOURCE}],"total_count":2,"next_offset":1,"next_path":"https://other.invalid/x"}),None)],False)
        self.assertEqual(len(calls),3)
    def test_pagination_scope(self):
        path=c.PREFIX+"tariff-associations?source_uid="+SOURCE+"&sorted_by=id&limit=100&offset=1"
        a=page(["1"],total_count=2,next_offset=1,next_path=path)
        b=page(["2"],total_count=2)
        r,calls=self.replay(setup()+[(200,body(a),None),(200,body(b),None),(200,body(page(["3"])),None)])
        self.assertEqual(len(calls),5)
        self.assertEqual(r["scopeCounts"]["tariff-associations"],2)
    def test_transport_stop(self):
        r,calls=self.replay(setup(),False)
        self.assertEqual(len(calls),3);self.assertIn("transportError",r["requests"][-1])

class TestCooldown(unittest.TestCase):
    t=dt.datetime(2026,12,24,tzinfo=dt.timezone.utc)
    def receipt(self, status=None, retry=None, complete=False):
        return {"schema":"tcc/mobidata-wirelane-native-acquisition/v1",
                "retrievalEndedAt":self.t.isoformat(),"complete":complete,
                "requests":[{"status":status,"retryAfter":retry}]}
    def test_success_daily(self):
        r=self.receipt(200,complete=True)
        self.assertFalse(allowed(r,self.t+dt.timedelta(hours=22)))
        self.assertTrue(allowed(r,self.t+dt.timedelta(hours=24)))
    def test_retry_after(self):
        r=self.receipt(429,"90000")
        self.assertFalse(allowed(r,self.t+dt.timedelta(hours=24)))
        self.assertTrue(allowed(r,self.t+dt.timedelta(hours=26)))
    def test_refusal_hold(self):
        self.assertFalse(allowed(self.receipt(403),self.t+dt.timedelta(days=7)))
        self.assertFalse(allowed(self.receipt(200),self.t+dt.timedelta(days=7)))
    def test_unknown_wait(self):
        self.assertFalse(allowed(self.receipt(),self.t+dt.timedelta(hours=23)))
        self.assertTrue(allowed(self.receipt(),self.t+dt.timedelta(hours=25)))
if __name__=="__main__":unittest.main()

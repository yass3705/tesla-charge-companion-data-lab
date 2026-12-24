import json,sys,unittest,urllib.error,io
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from ionity_request_guard import Guard,AcquisitionStopped,request_json,verified_map,CountryShapeError
URL="https://example.test/data"
class GuardTests(unittest.TestCase):
    def assert_stop(self,status,reason,wait=None):
        g=Guard();calls=[]
        headers={"Retry-After":str(wait)} if wait is not None else {}
        def failed(req,**_):
            calls.append(req.full_url)
            raise urllib.error.HTTPError(URL,status,"refused",headers,io.BytesIO(b"raw sensitive response not retained"))
        with patch("urllib.request.urlopen",side_effect=failed):
            with self.assertRaises(AcquisitionStopped):request_json(URL,{},g)
            with self.assertRaises(AcquisitionStopped):request_json(URL,{},g)
        self.assertEqual(len(calls),1)
        self.assertEqual(g.report(),{"reason":reason,"httpStatus":status,"retryAfterSeconds":wait,"requestsStarted":1})
    def test_429_latches_without_retry(self):self.assert_stop(429,"provider_rate_limited",3600)
    def test_refusal_latches(self):self.assert_stop(403,"provider_refused")
    def test_retry_after_non429_honoured(self):self.assert_stop(503,"provider_retry_after",600)
    def test_queued_requests_do_not_start_after_rate_limit(self):
        g=Guard();calls=[]
        def failed(req,**_):
            calls.append(req.full_url)
            raise urllib.error.HTTPError(URL,429,"rate limited",{"Retry-After":"60"},None)
        with patch("urllib.request.urlopen",side_effect=failed):
            with self.assertRaises(AcquisitionStopped):
                verified_map(list(range(20)),lambda _:request_json(URL,{},g),1,g)
        self.assertEqual(calls,[URL])
        self.assertEqual(g.report()["reason"],"provider_rate_limited")
    def test_longest_wait_and_refusal_take_precedence(self):
        g=Guard()
        for reason,status,wait in [("provider_rate_limited",429,10),("provider_rate_limited",429,400),("provider_refused",403,None)]:
            with self.assertRaises(AcquisitionStopped):g.stop(reason,status,wait)
        self.assertEqual(g.report(),{"reason":"provider_refused","httpStatus":403,"retryAfterSeconds":400,"requestsStarted":0})
    def test_typed_shape_diagnostic_only_public_uuid_and_fixed_reason(self):
        uid="8a0d0f9b-abcd-4123-a0bc-123456789ab0"
        g=Guard()
        def malformed(item):
            raise CountryShapeError("no_usable_direct_price",item["uuid"])
        with self.assertRaises(AcquisitionStopped):
            verified_map([{"uuid":uid}],malformed,1,g)
        self.assertEqual(g.report(),{"reason":"country_data_shape","httpStatus":None,"retryAfterSeconds":None,"requestsStarted":0,"shapeReason":"no_usable_direct_price","locationUuid":uid})
        with self.assertRaises(AcquisitionStopped):g.stop("provider_refused",403)
        self.assertEqual(g.report(),{"reason":"provider_refused","httpStatus":403,"retryAfterSeconds":None,"requestsStarted":0})
    def test_unknown_shape_never_reveals_message_or_non_public_identity(self):
        g=Guard()
        def malformed(item):
            raise ValueError("arbitrary raw provider payload")
        with self.assertRaises(AcquisitionStopped):
            verified_map([{"uuid":"not-a-public-uuid"}],malformed,1,g)
        self.assertEqual(g.report(),{"reason":"country_data_shape","httpStatus":None,"retryAfterSeconds":None,"requestsStarted":0,"shapeReason":"unclassified_shape"})
if __name__=="__main__":unittest.main()

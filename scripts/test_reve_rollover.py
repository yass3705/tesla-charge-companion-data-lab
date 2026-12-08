"""Qualification through the pinned REVE checkpoint and collector entry points."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import contextlib
import io
import json
import unittest
from unittest.mock import patch

from scripts import reve_es_stream_collect as collect
from scripts.reve_rollover import eligible_for_promotion, prepare_rollover
from v9_rebuild.reve_stream import FILES, save_checkpoint, validate_checkpoint, validate_data

NOW = datetime(2026, 12, 8, 19, 0, tzinfo=timezone.utc)

def supplier(endpoint, page):
    is_tariff = endpoint.endswith("/tariffs")
    row = {"connector_id": str(page)} if is_tariff else {"id": str(page)}
    total = 4 if is_tariff else 2
    if page > total:
        raise AssertionError("Page beyond declared scope")
    return {"status":200, "transportExitCode":0, "payload":[row],
            "headers":{"total-pages":str(total), "total-count":str(total)}}

class Rollover(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.seed=self.root/"seed"; self.seed.mkdir()
        self.old=self.root/"old"; self.active=self.root/"active"
        self.last_good()
    def last_good(self, quota="2026-12-08T18:59:59Z", cooldown=None):
        state=collect.default_state()
        state.update(nextTariffPage=2,nextStatusPage=2,tariffTotalPages=1,statusTotalPages=1,
                     tariffTotalCount=1,statusTotalCount=1,tariffRowsStored=1,statusRowsStored=1,
                     tariffPagesCollected=[1],statusPagesCollected=[1],complete=True,
                     quotaUntil=quota,cooldownUntil=cooldown)
        (self.seed/FILES[0]).write_text(json.dumps(state))
        collect.save_gzip(self.seed/FILES[1],{"old":{"connector_id":"old"}})
        collect.save_gzip(self.seed/FILES[2],{"id:old":{"id":"old"}})
        (self.seed/FILES[3]).write_text(json.dumps(dict(mode="collect",requestsAttempted=2,requestsSucceeded=2,stateAfter=state)))
        save_checkpoint(self.seed,self.old)
    def test_quota_and_cooldown(self):
        for quota,cooldown in (("2026-12-08T19:00:01Z",None),
                               ("2026-12-08T18:59:59Z","2026-12-08T19:00:01Z")):
            self.last_good(quota,cooldown)
            self.assertIsNone(prepare_rollover(self.old,self.active,NOW))
            self.assertFalse(self.active.exists())
    def test_missing_window(self):
        self.last_good(None)
        with self.assertRaises(ValueError): prepare_rollover(self.old,self.active,NOW)
    def test_corrupt_last_good(self):
        (validate_checkpoint(self.old)/FILES[1]).write_bytes(b"corrupted")
        with self.assertRaises(ValueError): prepare_rollover(self.old,self.active,NOW)
    def test_cannot_overwrite_last_good(self):
        for target in (self.old,self.old/"nested"):
            with self.assertRaises(ValueError): prepare_rollover(self.old,target,NOW)
    def test_new_stores_empty_and_pages_restart(self):
        old=validate_checkpoint(self.old)
        result=prepare_rollover(self.old,self.active,NOW)
        state=validate_data(result, require_complete=False)
        self.assertEqual((state['nextTariffPage'],state['nextStatusPage']), (1,1))
        self.assertEqual((collect.load_gzip(result/FILES[1]),collect.load_gzip(result/FILES[2])), ({},{}))
        self.assertEqual(validate_checkpoint(self.old),old)
        self.assertEqual(prepare_rollover(self.old,self.active,NOW),result)
        with self.assertRaises(ValueError): eligible_for_promotion(self.active)
    def test_partial_resume_then_verified_complete(self):
        completed=validate_checkpoint(self.old)
        original=(self.old/'current.json').read_bytes()
        first=prepare_rollover(self.old,self.active,NOW)
        out=self.root/"work"; out.mkdir()
        for f in FILES: (out/f).write_bytes((first/f).read_bytes())
        calls=[]
        def fake(key, endpoint, page):
            self.assertEqual(key,'synthetic-only')
            calls.append((endpoint.rsplit('/',1)[1],page))
            return supplier(endpoint,page)
        class Clock(collect.datetime):
            current=NOW
            @classmethod
            def now(cls, tz=None): return cls.current
        with patch.multiple(collect,DATA=out,STATE=out/FILES[0],TARIFF_STORE=out/FILES[1],STATUS_STORE=out/FILES[2],
                            LAST_RUN=out/FILES[3],api_get=fake,datetime=Clock),patch.dict(collect.os.environ,REVE_API_KEY='synthetic-only'),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(collect.collect(),0)
            self.assertEqual(calls,[('tariffs',1),('tariffs',2),('tariffs',3),('operational_status',1),('operational_status',2)])
            save_checkpoint(out,self.active)
            mid=prepare_rollover(self.old,self.active,NOW)
            self.assertNotEqual(first,mid)
            self.assertEqual((self.old/'current.json').read_bytes(),original)
            with self.assertRaises(ValueError): eligible_for_promotion(self.active)
            self.assertEqual(collect.collect(),0)
            self.assertEqual(len(calls),5)
            Clock.current=NOW.replace(hour=20,minute=1)
            self.assertEqual(collect.collect(),0)
            self.assertEqual(calls[-1],('tariffs',4))
            self.assertEqual(len(calls),6)
            save_checkpoint(out,self.active)
        self.assertNotEqual(eligible_for_promotion(self.active),completed)
        self.assertEqual((self.old/'current.json').read_bytes(),original)
        self.assertTrue(validate_data(completed, require_complete=True)["complete"])

if __name__=="__main__":unittest.main()

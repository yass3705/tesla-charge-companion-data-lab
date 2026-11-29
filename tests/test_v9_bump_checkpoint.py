"""Network-free qualification of the opt-in Bump per-unit checkpoint."""
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bump_graphql_national_tariffs as graph


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "checkpoint.json"
        self.now = 1000
        self.units = [{"key": k} for k in ("a", "b", "c")]

    def open(self, sha=None, binding="source-A"):
        return graph.BumpCheckpoint(self.path, binding, sha, clock=lambda: self.now)

    def sha(self):
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    def phase(self, cp, fetch, units=None):
        return cp.phase("map", units or self.units, lambda u: u["key"], fetch, graph.valid_map_unit)

    @staticmethod
    def ok(unit):
        return {"key": unit["key"], "status": 200, "errors": [], "locations": []}

    def test_rate_limit_stops_and_resume_only_missing(self):
        seen = []
        def first(unit):
            seen.append(unit["key"])
            return {"status": 429, "retryAfterSeconds": 720} if unit["key"] == "b" else self.ok(unit)
        with self.assertRaisesRegex(RuntimeError, "HTTP 429"):
            self.phase(self.open(), first)
        self.assertEqual(seen, ["a", "b"])
        state = json.loads(self.path.read_text())
        self.assertEqual(set(state["phases"]["map"]["successes"]), {"a"})
        self.assertEqual(state["notBefore"], 1720)
        digest = self.sha()
        with self.assertRaisesRegex(ValueError, "cooldown"):
            self.open(digest)
        self.now = 1720
        seen.clear()
        def second(unit):
            seen.append(unit["key"])
            return self.ok(unit)
        self.assertEqual(len(self.phase(self.open(digest), second)), 3)
        self.assertEqual(seen, ["b", "c"])

    def test_restore_requires_trusted_sha_and_exact_binding_and_plan(self):
        self.phase(self.open(), self.ok)
        with self.assertRaisesRegex(ValueError, "trusted SHA"):
            self.open()
        with self.assertRaisesRegex(ValueError, "trusted SHA"):
            self.open("0" * 64)
        with self.assertRaisesRegex(ValueError, "input or schema"):
            self.open(self.sha(), "changed")
        with self.assertRaisesRegex(ValueError, "plan mismatch"):
            self.phase(self.open(self.sha()), self.ok, [{"key":"a"}, {"key":"z"}])

    def test_tampered_unit_rejected_even_with_new_file_digest(self):
        self.phase(self.open(), self.ok)
        data = json.loads(self.path.read_text())
        data["phases"]["map"]["successes"]["a"]["value"]["locations"] = [{"changed": True}]
        self.path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "invalid saved unit"):
            self.phase(self.open(self.sha()), self.ok)

    def test_non_429_failure_not_cached(self):
        self.phase(self.open(), lambda u: {"key":u["key"], "status":503, "errors":[], "locations":[]} if u["key"]=="b" else self.ok(u))
        seen=[]
        self.phase(self.open(self.sha()), lambda u: seen.append(u["key"]) or self.ok(u))
        self.assertEqual(seen, ["b"])

    def test_retry_after_seconds_and_http_date(self):
        self.assertEqual(graph.retry_after_seconds("900", 0), 900)
        self.assertEqual(graph.retry_after_seconds("Thu, 01 Jan 1970 00:20:00 GMT", 0), 1200)
        self.assertEqual(graph.retry_after_seconds("1", 0), 300)
        self.assertEqual(graph.retry_after_seconds("invalid", 0), 300)

    def test_checkpoint_transport_does_not_retry_or_read_429_body(self):
        error = HTTPError("https://example.invalid", 429, "limited", {"Retry-After":"900"}, io.BytesIO(b"private"))
        with patch.object(graph,"CHECKPOINT_MODE",True), patch.object(graph.urllib.request,"urlopen",side_effect=error) as call, patch.object(graph.time,"sleep") as sleep, patch.object(error,"read") as read:
            self.assertEqual(graph.post("query", {}), (429, {"retryAfterSeconds":900}))
        self.assertEqual(call.call_count,1)
        sleep.assert_not_called()
        read.assert_not_called()

    def test_graphql_http_200_error_stops_without_false_429(self):
        seen=[]
        def fetch(unit):
            seen.append(unit["key"])
            return {"key":unit["key"],"status":200,"errors":["private-example-marker"],"locations":[],"retryAfterSeconds":800} if unit["key"]=="b" else self.ok(unit)
        with self.assertRaisesRegex(RuntimeError,"GraphQL error") as caught:
            self.phase(self.open(),fetch)
        self.assertEqual(seen,["a","b"])
        self.assertNotIn("private-example-marker",str(caught.exception))
        self.assertNotIn("HTTP Error 429",str(caught.exception))
        state=json.loads(self.path.read_text())
        self.assertEqual(state["notBefore"],1800)
        self.assertEqual(set(state["phases"]["map"]["successes"]),{"a"})

    def test_forbidden_stops_without_following_unit(self):
        seen=[]
        with self.assertRaisesRegex(RuntimeError,"HTTP 403"):
            self.phase(self.open(),lambda u:seen.append(u["key"]) or {"status":403})
        self.assertEqual(seen,["a"])

    def test_graphql_retry_after_is_carried_without_raw_errors(self):
        with patch.object(graph,"CHECKPOINT_MODE",True), patch.object(graph,"post",return_value=(200,{"errors":[{"message":"limited"}],"retryAfterSeconds":900})):
            self.assertEqual(graph.fetch_tile({"key":"1:2","zone":{}})["retryAfterSeconds"],900)
            self.assertEqual(graph.fetch_tariff(("g","e"))[1]["retryAfterSeconds"],900)

    def test_exact_tariff_pair_plan_preserved(self):
        cp=self.open()
        pair=[("group","evse-a")]
        cp.phase("tariff",pair,lambda p:p[0],lambda p:{"status":200,"errors":[],"tariff":None},graph.valid_tariff_unit)
        with self.assertRaisesRegex(ValueError,"plan mismatch"):
            self.open(self.sha()).phase("tariff",[("group","evse-b")],lambda p:p[0],lambda p:None,graph.valid_tariff_unit)


if __name__ == "__main__":
    unittest.main()

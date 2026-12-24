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


class FrozenInventoryTests(unittest.TestCase):
    """Two real main() passes on consecutive days, supplier and data.gouv simulated."""
    def station(self, n):
        return {"stationKey":f"S{n}","idStationItinerance":f"S{n}","name":f"Station {n}","address":"Paris","latitude":48.0+n,"longitude":2.0,"points":[{"idPdcItinerance":f"FRBMPE{n}","suffix":str(n),"powerKw":"22"}]}

    def source(self, day):
        return {"datasetApi":graph.DATASET_API,"datasetId":"d","resourceId":"r","resourceModified":day,"headers":["nom_station"]}

    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.cp=self.root/"cp.json";self.calls=[];self.limited={"g2"}

    def tile(self, tile):
        n=round(tile["zone"]["topLeft"]["latitude"]-48);self.calls.append(tile["key"])
        return {"key":tile["key"],"status":200,"errors":[],"locations":[{"locationId":n,"name":f"Station {n}","latitude":48.0+n,"longitude":2.0,"evses":[{"evseId":f"e{n}","identifier":str(n),"suffix":str(n),"tariffGroupId":f"g{n}"}]}]}

    def tariff(self, pair):
        self.calls.append(pair[0])
        if pair[0] in self.limited:return pair,{"status":429,"retryAfterSeconds":300}
        return pair,{"status":200,"errors":[],"tariff":None}

    def run_main(self, official, now, sha=None):
        argv=["x","--checkpoint",str(self.cp)]+(["--checkpoint-sha256",sha] if sha else [])
        out={n:self.root/n for n in ("OUT_GZ","OUT_REPORT","OUT_SUMMARY")}
        cp=graph.BumpCheckpoint
        with patch.object(sys,"argv",argv),patch.object(graph,"official_stations",side_effect=official) as get,patch.object(graph,"fetch_tile",self.tile),patch.object(graph,"fetch_tariff",self.tariff),patch.object(graph,"CHECKPOINT_MODE",True),patch.multiple(graph,**out),patch.object(graph,"BumpCheckpoint",lambda a,b,c=None:cp(a,b,c,clock=lambda:now)),patch("builtins.print"):
            graph.main()
        return get

    def sha(self):return hashlib.sha256(self.cp.read_bytes()).hexdigest()

    def interrupted(self):
        with self.assertRaisesRegex(RuntimeError,"HTTP 429"):
            self.run_main(lambda _:([self.station(1),self.station(2)],self.source("day-1")),1000)

    def test_next_day_resumes_frozen_inventory_without_repeating_success(self):
        self.interrupted();self.calls.clear();self.limited=set()
        get=self.run_main(lambda _:([self.station(n) for n in (1,2,3)],self.source("day-2")),90000,self.sha())
        get.assert_not_called()
        self.assertEqual(self.calls,["g2"])
        summary=json.loads((self.root/"OUT_SUMMARY").read_text())
        self.assertEqual(summary["counts"]["officialStations"],2)

    def test_changed_frozen_inventory_breaks_the_binding(self):
        self.interrupted();state=json.loads(self.cp.read_text())
        state["inputs"]["stations"][0]["name"]="Other";self.cp.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError,"input or schema"):
            self.run_main(lambda _:self.fail("no refetch"),90000,self.sha())

    def test_legacy_state_without_inventory_is_never_adopted(self):
        self.interrupted();state=json.loads(self.cp.read_text());del state["inputs"];self.cp.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError,"input or schema"):
            self.run_main(lambda _:([self.station(1)],self.source("day-2")),90000,self.sha())

    def test_frozen_state_survives_transport(self):
        import v9_g2_bump_checkpoint_transport as t
        self.interrupted();b=self.root/"bundle"
        digest=t.export_bundle(self.cp,b,1,1,"a"*40,"live")
        self.assertEqual(t.restore_bundle(b,self.root/"back.json",digest,1,1,"a"*40,"live"),self.sha())
        state=json.loads(self.cp.read_text());state["inputs"]["stations"][0]["email"]="x";self.cp.write_text(json.dumps(state))
        with self.assertRaisesRegex(t.TransportRejected,"inputs_station"):t.validate_state(self.cp)


if __name__ == "__main__":
    unittest.main()

"""Offline integrity and rejection tests for Bump checkpoint transport."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import v9_g2_bump_checkpoint_transport as t

class TransportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.cp=self.root/"source.json"
        t.BumpCheckpoint(self.cp,t.BINDING,clock=lambda:1000).phase("map",t.UNITS,lambda u:u["key"],t.ok,t.valid_map_unit)
        self.bundle=self.root/"bundle"
        self.dest=self.root/"restored.json"
        self.head="a"*40

    def export(self):
        return t.export_bundle(self.cp,self.bundle,123,1,self.head,"fixture")

    def restore(self,digest,**kw):
        return t.restore_bundle(self.bundle,self.dest,digest,kw.get("run_id",123),kw.get("attempt",1),self.head,kw.get("mode","fixture"))

    def test_roundtrip_exact_bytes(self):
        digest=self.export()
        self.assertEqual(self.restore(digest),t.sha(self.cp))
        self.assertEqual(self.cp.read_bytes(),self.dest.read_bytes())

    def test_wrong_trusted_manifest_and_producer_rejected(self):
        digest=self.export()
        for d,kw in [("0"*64,{}),(digest,{"run_id":124}),(digest,{"attempt":2}),(digest,{"mode":"live"})]:
            with self.assertRaises(ValueError):
                self.restore(d,**kw)
        self.assertFalse(self.dest.exists())

    def test_changed_checkpoint_rejected(self):
        digest=self.export()
        path=self.bundle/"checkpoint.json"
        path.write_bytes(path.read_bytes()+b" ")
        with self.assertRaises(ValueError):
            self.restore(digest)

    def test_extra_file_rejected(self):
        digest=self.export()
        (self.bundle/"unexpected.json").write_text("{}")
        with self.assertRaises(ValueError):
            self.restore(digest)

    def test_unknown_nested_field_rejected_even_with_valid_row_hash(self):
        state=json.loads(self.cp.read_bytes())
        row=state["phases"]["map"]["successes"]["1:2"]
        row["value"]["unexpected"]="private-example-marker"
        row["sha256"]=t.canonical_sha(row["value"])
        self.cp.write_text(json.dumps(state))
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse(self.bundle.exists())

    def test_integer_location_id_exact_observed_shape(self):
        state=json.loads(self.cp.read_text())
        row=state["phases"]["map"]["successes"]["1:2"]
        row["value"]["locations"]=[{"locationId":12345,"name":"Fixture station","latitude":48.0,"longitude":2.0,"evses":[]}]
        row["sha256"]=t.canonical_sha(row["value"])
        self.cp.write_text(json.dumps(state))
        digest=self.export()
        self.assertEqual(self.restore(digest),t.sha(self.cp))
        self.assertEqual(json.loads(self.dest.read_text())["phases"]["map"]["successes"]["1:2"]["value"]["locations"][0]["locationId"],12345)

    def test_boolean_and_negative_location_id_rejected(self):
        for bad in [True,-1,0,1.5]:
            state=json.loads(self.cp.read_text())
            row=state["phases"]["map"]["successes"]["1:2"]
            row["value"]["locations"]=[{"locationId":bad,"name":"Fixture","latitude":48.0,"longitude":2.0,"evses":[]}]
            row["sha256"]=t.canonical_sha(row["value"])
            self.cp.write_text(json.dumps(state))
            with self.assertRaisesRegex(t.TransportRejected,"map_location_id"):
                t.export_bundle(self.cp,self.bundle,123,1,self.head,"fixture")

    def test_never_overwrite_destination(self):
        digest=self.export()
        self.dest.write_text("existing")
        with self.assertRaises(ValueError):
            self.restore(digest)
        self.assertEqual(self.dest.read_text(),"existing")

if __name__=="__main__":
    unittest.main()

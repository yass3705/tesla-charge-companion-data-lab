"""Exercise final export separately from checkpoint export, no provider calls."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_v9_bump_tariffs import OfflineRunner
from v9_rebuild.bump_tariffs import run, GRAPHQL, TCC
from v9_rebuild.orchestrator import ROOT, run_batch, read_sources
import v9_g2_bump_live as live
import v9_g2_bump_checkpoint_transport as t
from types import SimpleNamespace


class ExportTests(unittest.TestCase):
    def fixture(self,root):
        spec=next(s for s in read_sources() if s["id"]=="FR:bump_tariffs")
        def outer(command,**kwargs):
            run(Path(command[command.index("--out")+1]),runner=OfflineRunner(matched=True))
            return SimpleNamespace(returncode=0)
        collection=root/"collection"
        manifest=run_batch([spec],collection,workers=1,attempts=1,runner=outer)
        self.assertEqual(manifest["status"],"complete")
        return collection,manifest,manifest["sources"][0]

    def test_complete_candidate_independent_of_missing_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); collection,manifest,row=self.fixture(root)
            digest=live.export_candidate(collection,root,manifest,row,1)
            self.assertEqual(digest,row["artifact_set_sha256"])
            self.assertTrue((root/"candidate"/row["artifact"]).is_file())
            self.assertFalse((root/"checkpoint-bundle").exists())

    def test_tampered_output_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); collection,manifest,row=self.fixture(root)
            (collection/row["artifact"]).write_bytes(b"broken")
            with self.assertRaisesRegex(t.TransportRejected,"candidate_digest"):
                live.export_candidate(collection,root,manifest,row,1)
            self.assertFalse((root/"candidate").exists())

    def test_partial_or_wrong_source_never_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); collection,manifest,row=self.fixture(root)
            manifest["status"]="partial_failure"
            with self.assertRaisesRegex(t.TransportRejected,"candidate_complete"):
                live.export_candidate(collection,root,manifest,row,1)
            self.assertFalse((root/"candidate").exists())

    def test_public_scan_failure_cannot_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); collection,manifest,row=self.fixture(root)
            with patch.object(live,"scan",side_effect=t.TransportRejected("public_safety")):
                with self.assertRaisesRegex(t.TransportRejected,"public_safety"):
                    live.export_candidate(collection,root,manifest,row,1)
            self.assertFalse((root/"candidate").exists())

    def test_checkpoint_rule_is_specific_and_not_raw(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            state={"schemaVersion":1,"binding":"a"*64,"notBefore":0,"phases":{"tariff":{"plan":"b"*64,"successes":{}}}}
            tariff={k:None for k in t.TARIFF_KEYS}
            tariff["tariffId"]="fixture";tariff["currency"]="EUR"
            tariff["parkingText"]={"unexpected":"private-example-marker"}
            value={"status":200,"errors":[],"tariff":tariff}
            state["phases"]["tariff"]["successes"]["group"]={"value":value,"sha256":t.canonical_sha(value)}
            cp=root/"checkpoint.json";cp.write_text(json.dumps(state))
            with self.assertRaisesRegex(t.TransportRejected,"tariff_text_parkingText") as caught:
                t.validate_state(cp)
            self.assertNotIn("private-example-marker",str(caught.exception))

if __name__=="__main__":
    unittest.main()

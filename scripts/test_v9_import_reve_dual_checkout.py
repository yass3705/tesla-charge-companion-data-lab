"""Read-only replay of producer provenance; no provider execution or publication."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import yaml
from scripts import v9_global_import_transport as t

HEAD = "720dedf65bc8c248899634743c00a9799f024ae1"
REVE = ("ES:reve_stream", "reve")
REVE_ALIAS = {"job": "reve", "artifact": "tcc-v9-collection-ES_reve_stream",
              "reason": "unverified_reve_dual_checkout"}
FAILING_WITH_ARCHIVES = 50465626061
FAILING_WITHOUT_ARCHIVES = 50466448251
UK_PROOF = {"GB:connected_kerb_operator": 17301405108,
            "UK:validated_open_feeds": 17301094135,
            "GB:ubitricity_pcpr": 17300676969}


class RouteQualification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = t.fetch_workflow(HEAD)

    def test_exact_workflow_only_quarantines_reve(self):
        actual, unknown = t.routes(self.workflow)
        self.assertIn(REVE_ALIAS, unknown)
        self.assertNotIn(REVE, actual)
        before = yaml.load(self.workflow, Loader=yaml.BaseLoader)
        checkouts = before["jobs"]["reve"]["steps"]
        checkouts.remove(next(s for s in checkouts
                              if s.get("with", {}).get("path") == "reve-recovery-control"))
        single, single_unknown = t.routes(yaml.safe_dump(before))
        historical = single.pop(REVE, None)
        self.assertEqual(historical and historical["ref"], "9695cb6a10f5ade872716a04439d3f4e643e9c28")
        self.assertEqual(actual, single)
        self.assertEqual([x for x in unknown if x != REVE_ALIAS], single_unknown)
        self.assertTrue(set(UK_PROOF) <= {s for s,j in actual})

    def assert_quarantined(self, doc, job, source, detail):
        actual, unknown=t.routes(yaml.safe_dump(doc))
        self.assertNotIn((source,job), actual)
        self.assertFalse(any(s==source for s,j in actual))
        self.assertIn({"job":job,"source":source,
                       "artifact":t.PREFIX+source.replace(":","_"),
                       "reason":"invalid_producer_route","detail":detail}, unknown)
        self.assertTrue(set(UK_PROOF) <= {s for s,j in actual})

    def test_other_multi_checkout_still_fails_closed_for_that_source(self):
        doc=yaml.load(self.workflow,Loader=yaml.BaseLoader)
        revealing=next(s for s in doc["jobs"]["reve"]["steps"]
                       if s.get("with",{}).get("path")=="reve-recovery-control")
        revealing["with"]["path"]="untested-path"
        self.assert_quarantined(doc,"reve","ES:reve_stream","one_producer_checkout")

    def test_does_not_grant_exception_to_another_producer(self):
        doc=yaml.load(self.workflow,Loader=yaml.BaseLoader)
        doc["jobs"]["other-job"]=doc["jobs"].pop("reve")
        self.assert_quarantined(doc,"other-job","ES:reve_stream","one_producer_checkout")

    def test_malformed_pin_is_source_local(self):
        doc=yaml.load(self.workflow,Loader=yaml.BaseLoader)
        doc["jobs"]["bad-pin"]={"steps":[
             {"uses":"actions/checkout@fixture","with":{"ref":"main"}},
             {"uses":"actions/upload-artifact@fixture","with":{"name":t.PREFIX+"MA_evgo"}}]}
        self.assert_quarantined(doc,"bad-pin","MA:evgo","matrix_checkout")

    def test_duplicate_producer_is_source_local_and_cannot_rebind(self):
        doc=yaml.load(self.workflow,Loader=yaml.BaseLoader)
        step={"uses":"actions/upload-artifact@fixture","with":{"name":t.PREFIX+"MA_evgo"}}
        doc["jobs"]["bad-duplicate"]={"steps":[
             {"uses":"actions/checkout@fixture","with":{"ref":"b"*40}},step,step]}
        self.assert_quarantined(doc,"bad-duplicate","MA:evgo","duplicate_producer")
        self.assertNotIn(("MA:evgo","global-qualified-renewal"),t.routes(yaml.safe_dump(doc))[0])

    def test_unscoped_archive_ownership_blocks_globally(self):
        doc=yaml.load(self.workflow,Loader=yaml.BaseLoader)
        doc["jobs"]["unknown-scope"]={"steps":[
             {"uses":"actions/upload-artifact@fixture","with":{"name":t.PREFIX+"$"+"{{ mystery() }}"}}]}
        with self.assertRaisesRegex(ValueError,"unscoped_collection_upload"):
            t.routes(yaml.safe_dump(doc))

    def test_wrong_workflow_provenance_still_blocks(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as root:
            with patch.object(t,"gh",return_value={"id":123,"workflow_id":0,"status":"completed"}):
                with self.assertRaisesRegex(ValueError,"scheduled_run_only"):
                    t.prepare(123,HEAD,Path(root)/"bad-provenance")


def replay():
    with tempfile.TemporaryDirectory() as root:
        good = t.prepare(FAILING_WITH_ARCHIVES, HEAD, Path(root) / "with-archives",
                         expected_ids=list(UK_PROOF.values()))
        empty = t.prepare(FAILING_WITHOUT_ARCHIVES, HEAD, Path(root) / "without-archives",
                          expected_ids=[])
        for result in (good, empty):
            assert result["reviewedMain"] == HEAD
            assert REVE_ALIAS in result["unmappedProducerDefinitions"]
            assert not result["publication"] and not result["runtimeAdmission"]
            assert result["supplierCalls"] == 0
            assert "ES:reve_stream" not in result["rows"]
        assert empty["rows"] == {}
        assert set(good["rows"]) == set(UK_PROOF)
        for sid, row in good["rows"].items():
            print(json.dumps({"source": sid, "status": row["status"],
                              "artifact": (row.get("receipt") or row).get("artifactId"),
                              "reason": row.get("reason"),
                              "proof": (row.get("receipt") or {}).get("technicalValidation")},
                             sort_keys=True))
        assert any(row["status"] == "verified_import_input" for row in good["rows"].values())
        for sid, row in good["rows"].items():
            if row["status"] != "verified_import_input":
                continue
            receipt = row["receipt"]
            assert receipt["artifactId"] == UK_PROOF[sid] and receipt["technicalValidation"] == "PASS"
            assert re.fullmatch(r"[a-f0-9]{64}", receipt["artifactZipSha256"])
            assert re.fullmatch(r"[a-f0-9]{64}", receipt["artifactSetSha256"])
            assert not receipt["publication"] and not receipt["runtimeAdmission"]


if __name__ == "__main__":
    result = unittest.main(argv=[sys.argv[0]], exit=False).result
    if not result.wasSuccessful():
        sys.exit(1)
    replay()

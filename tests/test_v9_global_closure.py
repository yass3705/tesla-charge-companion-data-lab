import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.v9_global_closure import plan, safe_process, summarize
from v9_rebuild.failure_diagnostics import contract_line, contract_rows

class GlobalClosureTest(unittest.TestCase):
    def test_exact_registry_and_pending(self):
        p, registry = plan()
        self.assertEqual(len(registry), 135)
        self.assertEqual(sum(r["github_handoff"]=="unverified" for r in registry.values()),25)
        self.assertFalse(any(r["mode"]=="audit_only" for r in p["sources"] if r["handoff"]=="unverified"))
    def test_typed_progress_and_credential_injection(self):
        marker="not-for-public-artifacts"
        line=contract_line("manifest_rule",sourceIndex=0,ruleIndex=1,ruleKind="phrase",matched=False,raw=marker)
        self.assertEqual(contract_rows(line),[{"code":"manifest_rule","sourceIndex":0,"ruleIndex":1,"ruleKind":"phrase","matched":False}])
        self.assertNotIn(marker,json.dumps(safe_process({"raw":marker,"httpStatuses":[429,marker],"contractDiagnostics":[{"code":"manifest_rule","sourceIndex":0,"ruleIndex":2,"ruleKind":marker,"matched":False}]})))
    def test_partial_summary_never_claims_verified(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/"results").mkdir()
            summarize(root/"absent.json",root/"results",root/"summary.json")
            r=json.loads((root/"summary.json").read_bytes())
            self.assertEqual(len(r["sourceRows"]),135)
            self.assertEqual(r["newVerifiedHandoffs"],0)
            self.assertTrue(any(x["status"]=="source_job_not_executed_or_result_unavailable" for x in r["sourceRows"]))

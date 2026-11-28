"""Offline regression: every independent manifest source is checked, failure is closed."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
import os

from scripts import operator_manifest_runner as manifest
from v9_rebuild.failure_diagnostics import contract_rows

class ResidualManifestTests(unittest.TestCase):
    def test_failed_required_source_does_not_prevent_later_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            directory = base / "config/operator_manifests"
            directory.mkdir(parents=True)
            data = {"key": "fixture", "sources": [
                {"key": "one", "url": "fixture-one", "requiredPhrases": ["required one"]},
                {"key": "two", "url": "fixture-two", "requiredPhrases": ["required two"]},
                {"key": "three", "url": "fixture-three", "requiredPhrases": ["required three"]}]}
            (directory / "fixture.json").write_text(json.dumps(data))
            events = base / "events.jsonl"
            out = base / "out"
            def fetch(url, source_index=0):
                if source_index == 0:
                    raise RuntimeError("fixture failure")
                return 200, "required three" if source_index == 2 else "missing", "a" * 64
            old = Path.cwd()
            try:
                os.chdir(base)
                with patch.object(manifest, "fetch", side_effect=fetch) as mocked, \
                     patch.object(sys, "argv", ["manifest", "--operator", "fixture", "--out", str(out)]), \
                     patch.dict(os.environ, {"TCC_G2_DIAGNOSTIC_PATH": str(events)}):
                    with self.assertRaisesRegex(RuntimeError, "Historical manifest evidence rejected"):
                        manifest.main()
                self.assertEqual(mocked.call_count, 3)
                rows = contract_rows(events.read_text())
                self.assertIn({"code": "manifest_source_failure", "sourceIndex": 0, "reasonKind": "transport_or_parse_error"}, rows)
                self.assertIn({"code": "manifest_rule", "sourceIndex": 2, "ruleIndex": 0, "ruleKind": "phrase", "matched": True}, rows)
                self.assertFalse(out.exists())
            finally:
                os.chdir(old)

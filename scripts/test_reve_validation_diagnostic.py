"""Network-free tests of the exact collector deployed in the REVE worker."""
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class TestValidationDiagnostic(unittest.TestCase):
    def run_case(self, mode):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            data = root / "state"
            data.mkdir()
            diagnostic = root / "reve_validation_diagnostic.json"
            env = {"REVE_DATA_DIR": str(data), "REVE_API_KEY": "fixture",
                   "REVE_DIAGNOSTIC_PATH": str(diagnostic)}
            with patch.dict(os.environ, env):
                spec = importlib.util.spec_from_file_location(
                    "reve_collector_pinned", Path.cwd() / "scripts/reve_es_stream_collect.py")
                collector = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(collector)
                state = collector.default_state()
                state.update(nextTariffPage=2, tariffTotalPages=1, tariffTotalCount=2 if mode == "mismatch" else 1,
                             tariffRowsStored=1, tariffPagesCollected=[1], statusTotalPages=1, statusTotalCount=1)
                collector.STATE.write_text(json.dumps(state), encoding="utf-8")
                collector.save_gzip(collector.TARIFF_STORE, {"connector": {"connector_id": "connector"}})
                previous = collector.STATE.read_bytes()
                reply = {"status": 429 if mode == "quota" else 200,
                         "payload": None if mode == "quota" else [{"id": "test-provider-row"}],
                         "headers": {"total-pages": "1", "total-count": "1", "retry-after": "120",
                                     "authorization": "test-private-header"}, "transportExitCode": 0}
                with patch.object(collector, "api_get", return_value=reply) as get, patch("builtins.print"):
                    if mode == "mismatch":
                        with self.assertRaisesRegex(ValueError, "tariff complete count differs"):
                            collector.collect()
                    else:
                        self.assertEqual(collector.collect(), int(mode == "quota"))
                    self.assertEqual(get.call_count, 1)
                if mode == "mismatch":
                    self.assertEqual(collector.STATE.read_bytes(), previous)
                    self.assertFalse(collector.LAST_RUN.exists())
                    raw = diagnostic.read_text(encoding="utf-8")
                    self.assertNotIn("test-private-header", raw)
                    self.assertNotIn("test-provider-row", raw)
                    result = json.loads(raw)
                    self.assertEqual(result["streams"]["tariff"]["rowDifference"], 1)
                    self.assertEqual(result["requests"], [{"page": 1, "status": 200, "stream": "status"}])
                else:
                    self.assertFalse(diagnostic.exists())
                    saved = json.loads(collector.STATE.read_text(encoding="utf-8"))
                    self.assertEqual(saved["complete"], mode == "success")
                    if mode == "quota":
                        self.assertIsNotNone(saved["cooldownUntil"])
                        self.assertEqual(saved["nextStatusPage"], 1)

    def test_completed_pagination_with_wrong_count_does_not_replace_checkpoint(self):
        self.run_case("mismatch")

    def test_complete_valid_result_still_succeeds(self):
        self.run_case("success")

    def test_429_retains_cooldown_without_advancing(self):
        self.run_case("quota")


if __name__ == "__main__":
    unittest.main()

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
                if mode in {"retain","retired","still_missing"}:
                    state.update(tariffTotalCount=2, nextStatusPage=450, statusTotalPages=450,
                                 statusTotalCount=3, statusRowsStored=1, statusPagesCollected=list(range(1,450)))
                    collector.save_gzip(collector.STATUS_STORE, {"id:known": {"id": "known"}})
                collector.STATE.write_text(json.dumps(state), encoding="utf-8")
                collector.save_gzip(collector.TARIFF_STORE, {"connector": {"connector_id": "connector"}})
                previous = collector.STATE.read_bytes()
                reply = {"status": 429 if mode == "quota" else 200,
                         "payload": None if mode == "quota" else [{"id": "test-provider-row"}],
                         "headers": {"total-pages": "1", "total-count": "1", "retry-after": "120",
                                     "authorization": "test-private-header"}, "transportExitCode": 0}
                if mode == "retain":
                    reply["headers"].update({"total-pages": "450", "total-count": "3"})
                if mode in {"retired", "still_missing"}:
                    reply.update(payload=[])
                    reply["headers"].update({"total-pages": "449" if mode == "retired" else "450",
                                              "total-count": "44891"})
                with patch.dict(os.environ, {"REVE_RETAIN_UNRECONCILED_STATUS": "1" if mode == "retain" else "0"}), patch.object(collector, "api_get", return_value=reply) as get, patch("builtins.print"):
                    if mode == "mismatch":
                        with self.assertRaisesRegex(ValueError, "tariff complete count differs"):
                            collector.collect()
                    else:
                        self.assertEqual(collector.collect(), int(mode in {"quota", "still_missing"}))
                    self.assertEqual(get.call_count, 1)
                    if mode == "retain":
                        self.assertEqual(get.call_args.args[-2:], ("/evses/operational_status", 450))
                if mode == "mismatch":
                    self.assertEqual(collector.STATE.read_bytes(), previous)
                    self.assertFalse(collector.LAST_RUN.exists())
                    raw = diagnostic.read_text(encoding="utf-8")
                    self.assertNotIn("test-private-header", raw)
                    self.assertNotIn("test-provider-row", raw)
                    result = json.loads(raw)
                    self.assertEqual(result["streams"]["tariff"]["rowDifference"], 1)
                    self.assertEqual(result["requests"], [{"page": 1, "status": 200, "stream": "status"}])
                elif mode in {"retired", "still_missing"}:
                    saved = json.loads(collector.STATE.read_bytes())
                    rep = json.loads(collector.LAST_RUN.read_bytes())
                    self.assertFalse(saved["complete"])
                    self.assertEqual(saved["statusPagesCollected"], list(range(1,450)))
                    self.assertEqual(saved["statusTotalPages"], 449 if mode == "retired" else 450)
                    if mode == "retired":
                        self.assertTrue(saved["reconciliationRequired"])
                        self.assertEqual(collector.build_plan(saved), [])
                        self.assertTrue(rep["requests"][0]["pageRetired"])
                    else:
                        self.assertTrue(rep["stoppedAfterError"])
                        self.assertFalse(saved.get("reconciliationRequired", False))
                elif mode == "retain":
                    saved = json.loads(collector.STATE.read_bytes())
                    self.assertFalse(saved["complete"])
                    self.assertTrue(saved["reconciliationRequired"])
                    self.assertEqual(saved["statusPagesCollected"], list(range(1,451)))
                    self.assertEqual(saved["nextStatusPage"], 451)
                    self.assertEqual(collector.build_plan(saved), [])
                    self.assertEqual(set(collector.load_gzip(collector.STATUS_STORE)), {"id:known", "id:test-provider-row"})
                    self.assertEqual(set(collector.load_gzip(collector.TARIFF_STORE)), {"connector"})
                    self.assertTrue(diagnostic.exists())
                else:
                    self.assertFalse(diagnostic.exists())
                    saved = json.loads(collector.STATE.read_text(encoding="utf-8"))
                    self.assertEqual(saved["complete"], mode == "success")
                    if mode == "quota":
                        self.assertIsNotNone(saved["cooldownUntil"])
                        self.assertEqual(saved["nextStatusPage"], 1)

    def test_completed_pagination_with_wrong_count_does_not_replace_checkpoint(self):
        self.run_case("mismatch")

    def test_recovery_keeps_page_without_certifying_or_relaunching_it(self):
        self.run_case("retain")

    def test_confirmed_terminal_contraction(self):
        self.run_case("retired")

    def test_unconfirmed_empty_page_still_fails(self):
        self.run_case("still_missing")

    def test_complete_valid_result_still_succeeds(self):
        self.run_case("success")

    def test_429_retains_cooldown_without_advancing(self):
        self.run_case("quota")


if __name__ == "__main__":
    unittest.main()

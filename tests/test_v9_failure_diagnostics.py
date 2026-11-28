import json
import subprocess
import unittest
from v9_rebuild.failure_diagnostics import process_failure

class FailureDiagnostics(unittest.TestCase):
    def test_http_error_is_diagnosable_without_credentials_or_provider_text(self):
        secret='never-export-this-credential'
        result=process_failure(subprocess.CompletedProcess([],1,
            stdout=json.dumps({'offset':1000,'page':1,'nextOffset':2000,'locations':3,
                               'token':secret,'response':secret})+'\n'+secret,
            stderr='Traceback (most recent call last):\n  File "/private/project/collector.py", line 42, in fetch_page\n'+
                   'urllib.error.HTTPError: HTTP Error 429: '+secret+f'\nAuthorization: Bearer {secret}'))
        self.assertEqual(result['httpStatuses'],[429])
        self.assertEqual(result['exceptionType'],'urllib.error.HTTPError')
        self.assertEqual(result['frames'],[{'file':'collector.py','line':42,'function':'fetch_page'}])
        self.assertEqual(result['progress'],[{'offset':1000,'page':1,'nextOffset':2000,'locations':3}])
        self.assertNotIn(secret,json.dumps(result));self.assertNotIn('/private',json.dumps(result))
    def test_unknown_logs_and_tainted_numeric_fields_are_not_copied(self):
        result=process_failure(subprocess.CompletedProcess([],2,stdout='{"offset":0,"nextOffset":"secret","locations":true}\nnot json',stderr='private header'))
        self.assertEqual(result['progress'],[{'offset':0}]);self.assertIsNone(result['exceptionType'])
        self.assertEqual(result['httpStatuses'],[]);self.assertFalse(result['rawLogsStored'])

    def test_nested_known_source_frame_is_retained_without_raw_error(self):
        from v9_rebuild.failure_diagnostics import historical_failure
        marker = "private-example-text-not-for-artifacts"
        inner = subprocess.CompletedProcess([], 1, stdout="",
            stderr='Traceback (most recent call last):\n  File "/private/source/etotem_official.py", line 52, in fetch\n'
                   '  File "/private/other/unrelated.py", line 99, in unrelated\n'
                   'urllib.error.HTTPError: HTTP Error 404: ' + marker)
        wrapped = historical_failure("Historical official method failed", inner,
                                     source_file="etotem_official.py")
        outer = process_failure(subprocess.CompletedProcess([], 1, stdout="",
                                stderr="RuntimeError: " + str(wrapped)))
        self.assertEqual(outer["httpStatuses"], [404])
        self.assertEqual(outer["frames"], [
            {"file": "etotem_official.py", "line": 52, "function": "fetch"}])
        self.assertNotIn(marker, str(wrapped))
        self.assertNotIn("/private", str(wrapped))
        self.assertNotIn("unrelated.py", str(wrapped))
        self.assertFalse(outer["rawLogsStored"])

    def test_contract_marker_is_typed_and_nested(self):
        from v9_rebuild.failure_diagnostics import contract_line, historical_failure
        secret = "never-export-this-credential"
        line = contract_line("avia_unit_failure", stage="map", httpStatus=429,
                             stationUuid=secret, priceReason=secret, raw=secret)
        inner = subprocess.CompletedProcess([], 1, stdout="", stderr=line)
        wrapped = historical_failure("Historical method failed", inner)
        outer = process_failure(subprocess.CompletedProcess([], 1, stdout="", stderr=str(wrapped)))
        self.assertEqual(outer["contractDiagnostics"], [{"code":"avia_unit_failure", "stage":"map", "httpStatus":429}])
        self.assertNotIn(secret, str(wrapped))
        self.assertNotIn(secret, json.dumps(outer))
        forged = 'TCC_CONTRACT_DIAGNOSTIC {"code":"unknown","secret":"'+secret+'"}'
        self.assertEqual(process_failure(subprocess.CompletedProcess([],1,stdout="",stderr=forged))["contractDiagnostics"], [])

    def test_curl_status_is_numeric_without_raw_text(self):
        from v9_rebuild.failure_diagnostics import observed_http_statuses
        self.assertEqual(observed_http_statuses("curl: (22) The requested URL returned error: 503"), [503])
        self.assertEqual(observed_http_statuses("HTTP Error 429: arbitrary secret"), [429])
        self.assertEqual(observed_http_statuses("unknown"), [])

    def test_fixed_core_report_keeps_changed_failed_and_safe_reason(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        from v9_rebuild.failure_diagnostics import record_fixed_core_report, record_failed_fixed_core_report, contract_rows
        marker = "private-marker-never-export"
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            report = {"results": [{"operator": "STATIONS-E", "status": "changed"},
                       {"operator": "Repsol", "status": "failed_keep_last_valid", "error": "HTTP Error 403: " + marker},
                       {"operator": marker, "status": marker, "error": marker}]}
            with patch.dict("os.environ", {"TCC_G2_DIAGNOSTIC_PATH": str(path)}):
                record_fixed_core_report(report, 3)
                record_failed_fixed_core_report(Path(tmp) / "absent.json", 3)
            result = contract_rows(path.read_text())
            self.assertIn({"code": "fixed_core_status", "sourceIndex": 0, "operator": "STATIONS-E", "status": "changed"}, result)
            self.assertIn({"code": "fixed_core_failure", "sourceIndex": 1, "operator": "Repsol", "reasonKind": "http_error", "httpStatus": 403}, result)
            self.assertIn({"code": "fixed_core_report_unavailable"}, result)
            self.assertNotIn(marker, path.read_text())

    def test_uk_guard_events_reject_unreviewed_fields(self):
        from v9_rebuild.failure_diagnostics import contract_line, contract_rows
        marker = "private-marker-never-export"
        line = contract_line("ubitricity_identity_failure", stationIndex=3, evseIndex=0, connectorIndex=1,
                             previousStationIndex=2, reasonKind="duplicate_across_locations", publicEvseId=marker)
        self.assertEqual(contract_rows(line), [{"code": "ubitricity_identity_failure", "stationIndex": 3, "evseIndex": 0,
                         "connectorIndex": 1, "previousStationIndex": 2, "reasonKind": "duplicate_across_locations"}])
        line = contract_line("connected_kerb_guest_failure", stationIndex=2, reasonKind="app_http_error", httpStatus=429, raw=marker)
        self.assertEqual(contract_rows(line), [{"code": "connected_kerb_guest_failure", "stationIndex": 2, "reasonKind": "app_http_error", "httpStatus": 429}])
        self.assertNotIn(marker, line)

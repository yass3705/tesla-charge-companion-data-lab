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

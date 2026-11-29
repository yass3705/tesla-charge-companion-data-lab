"""Offline final residual diagnostics and strict no-call hold behavior."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from email.message import Message
from scripts.suc_tracker import core
from scripts import v9_g2_final_eleven as final
from v9_rebuild import shell_official
from v9_rebuild.failure_diagnostics import contract_rows, safe_contract_row
from test_v9_shell_official import fixture_runner

class FinalResidualTests(unittest.TestCase):
    def test_shell_changed_price_preserved_but_not_admitted(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError) as caught:
                shell_official.run(Path(tmp)/"candidate",runner=fixture_runner(changed_price=True))
            rows=contract_rows(str(caught.exception))
            self.assertIn({"code":"shell_contract_rule","ruleIndex":7,"matched":False},rows)
            price=next(r for r in rows if r["code"]=="shell_review_price")
            self.assertEqual(price["observedPriceMicros"]-price["archivedPriceMicros"],10000)
            self.assertEqual(price["sampleCount"],5)

    def test_suc_invalid_html_metadata_not_body(self):
        class Response:
            status=200
            headers={"Content-Type":"text/html; private-fixture"}
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def read(self,*args): return b"<html>private-fixture</html>"
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"lastgood.json"
            target.write_text("{}")
            with patch.object(core,"urlopen",return_value=Response()):
                with self.assertRaises(ValueError) as caught: core.fetch_source(target)
            rows=contract_rows(str(caught.exception))
            self.assertIn({"code":"suc_response","httpStatus":200,"responseBytes":28,"declaredType":"html","bodyClass":"html"},rows)
            self.assertNotIn("private-fixture",str(caught.exception))
            self.assertEqual(target.read_text(),"{}")

    def test_suc_http_429_single_attempt_and_no_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"output.json"
            headers=Message()
            headers["Content-Type"]="application/json"
            error=HTTPError(core.SOURCE_URL,429,"private-fixture",headers,None)
            with patch.object(core,"urlopen",side_effect=error) as mocked:
                with self.assertRaises(RuntimeError) as caught: core.fetch_source(target)
            mocked.assert_called_once()
            self.assertEqual(contract_rows(str(caught.exception)),[{"code":"suc_response","httpStatus":429,"declaredType":"json","bodyClass":"not_read"}])
            self.assertFalse(target.exists())

    def test_typed_sanitizer_and_nine_holds(self):
        self.assertEqual(safe_contract_row({"code":"suc_response","httpStatus":403,"bodyClass":"private-fixture","body":"private-fixture"}),{"code":"suc_response","httpStatus":403})
        plan,_=final.load()
        held=[r for r in plan["sourceRows"] if r["mode"]=="diagnostic_only"]
        self.assertEqual(len(held),9)
        with tempfile.TemporaryDirectory() as tmp, patch.object(final,"run_source") as run, patch.object(final,"active_overlap") as overlap:
            root=Path(tmp)
            for i,row in enumerate(held):
                final.collect(row["sourceId"],root/str(i)/"collection",root/str(i)/"result")
                value=json.loads((root/str(i)/"result/result.json").read_text())
                self.assertEqual(value["attempts"],0)
                self.assertEqual(value["status"],"documented_block_not_retried")
                self.assertFalse(value["publication"])
            run.assert_not_called()
            overlap.assert_not_called()

if __name__=="__main__":
    unittest.main()

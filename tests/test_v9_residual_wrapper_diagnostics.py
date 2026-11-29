"""Offline regression: wrapper diagnostic retention and BUMP checkpoint isolation."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from v9_rebuild import evadea_official, izivia_official, powerdot_official, mobisdec_official, bump_tariffs
from v9_rebuild.failure_diagnostics import contract_line, contract_rows, observed_http_statuses
from tests.test_v9_bump_tariffs import graph


class WrapperDiagnostics(unittest.TestCase):
    def test_four_wrappers_keep_safe_nested_failure_only(self):
        for module, name in [(evadea_official,"evadea_official.py"),(izivia_official,"izivia_official.py"),(powerdot_official,"powerdot_official.py"),(mobisdec_official,"mobisdec_official.py")]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                marker = contract_line("manifest_source_failure", sourceIndex=2, reasonKind="http_error", httpStatus=429)
                stderr = '  File "/tmp/private/'+name+'", line 41, in fetch\nHTTP Error 429: private-example-marker\n'+marker
                def run(command, **kw):
                    return subprocess.CompletedProcess(command,1,stdout="",stderr=stderr)
                with self.assertRaises(RuntimeError) as caught:
                    module.run(Path(tmp)/"source",runner=run)
                text=str(caught.exception)
                self.assertIn('File "scripts/'+name+'", line 41, in fetch',text)
                self.assertEqual(observed_http_statuses(text),[429])
                self.assertEqual(contract_rows(text),[{"code":"manifest_source_failure","sourceIndex":2,"reasonKind":"http_error","httpStatus":429}])
                self.assertNotIn("private-example-marker",text)
                self.assertNotIn("/tmp/private",text)

    def test_bump_wrapper_passes_checkpoint_only_to_first_collector_and_never_finalizes_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); seen=[]
            def run(command, **kw):
                seen.append(command)
                return subprocess.CompletedProcess(command,1,stdout="",stderr="HTTP Error 429: private-example-marker")
            with self.assertRaisesRegex(RuntimeError,"HTTP Error 429"):
                bump_tariffs.run(root/"out",checkpoint=root/"resume.json",checkpoint_sha256="a"*64,runner=run)
            self.assertEqual(len(seen),1)
            self.assertEqual(seen[0][-4:],["--checkpoint",str(root/"resume.json"),"--checkpoint-sha256","a"*64])
            self.assertFalse((root/"out"/bump_tariffs.TCC).exists())

    def test_bump_checkpoint_cannot_be_mixed_into_output_or_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"out"
            for checkpoint in (out/"resume.json",bump_tariffs.ROOT/"resume.json"):
                with self.subTest(checkpoint=checkpoint), self.assertRaisesRegex(ValueError,"separate"):
                    bump_tariffs.run(out,checkpoint=checkpoint)
            with self.assertRaisesRegex(ValueError,"without checkpoint"):
                bump_tariffs.run(out,checkpoint_sha256="a"*64)

    def test_bump_malformed_200_is_not_a_valid_checkpoint_unit(self):
        tile={"key":"a","zone":{}}
        with patch.object(graph,"CHECKPOINT_MODE",True), patch.object(graph,"post",return_value=(200,{})):
            self.assertFalse(graph.valid_map_unit(tile,graph.fetch_tile(tile)))
            pair=("g","e")
            self.assertFalse(graph.valid_tariff_unit(pair,graph.fetch_tariff(pair)[1]))
        with patch.object(graph,"CHECKPOINT_MODE",True), patch.object(graph,"post",return_value=(200,{"data":{"tariffs":{"detail":None}}})):
            self.assertTrue(graph.valid_tariff_unit(("g","e"),graph.fetch_tariff(("g","e"))[1]))


if __name__=="__main__":
    unittest.main()

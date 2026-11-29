"""Network-free checkpoint integration against historical collector fixtures."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import importlib.util
import os

from tests.test_v9_waat_monta_public import WaatMontaPublicTests, archived_fixture
from v9_rebuild.waat_monta_public import run as waat_run, validate_output as waat_validate, OUTPUT
from v9_rebuild.orchestrator import ROOT
sys.path.insert(0,str(ROOT/"scripts"))
from soc_exact_checkpoint import SocCheckpoint,digest,sha_bytes

class WaatResumeTests(unittest.TestCase):
    def test_map_reused_after_group_children_throttled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);inventory,fixture=WaatMontaPublicTests().setup_input(root)
            data=json.loads(fixture.read_text())
            children=next(k for k in data if "charge_point_group_id=" in k)
            good=data[children]
            data[children]={"status":429,"data":None,"retryAfterSeconds":720}
            fixture.write_text(json.dumps(data))
            cp=root/"state"/"waat.json"
            with self.assertRaises(RuntimeError):
                waat_run(root/"first",inventory,fixture_map=fixture,checkpoint=cp,fixture_clock=1000)
            self.assertFalse((root/"first"/OUTPUT).exists())
            state=json.loads(cp.read_text());self.assertEqual(state["notBefore"],1720)
            self.assertEqual(len(state["phases"]["map"]["successes"]),1)
            self.assertEqual(len(state["phases"]["group"]["successes"]),0)
            digest=sha_bytes(cp.read_bytes())
            # No map fixture at all: a replay would return 404, so success proves reuse.
            data.pop("map:48.85,2.35");data[children]=good;fixture.write_text(json.dumps(data))
            with self.assertRaises(RuntimeError):
                waat_run(root/"early",inventory,fixture_map=fixture,checkpoint=cp,checkpoint_sha256=digest,fixture_clock=1719)
            with self.assertRaises(RuntimeError):
                waat_run(root/"tampered",inventory,fixture_map=fixture,checkpoint=cp,checkpoint_sha256="0"*64,fixture_clock=1720)
            waat_run(root/"resumed",inventory,fixture_map=fixture,checkpoint=cp,checkpoint_sha256=digest,fixture_clock=1720)
            self.assertEqual(waat_validate(root/"resumed")["counts"]["directWaatGroupCount"],1)
            state=json.loads(cp.read_text());self.assertEqual(len(state["phases"]["group"]["successes"]),1)
            # Complete checkpoint must not replay even the successful group.
            fixture.write_text("{}")
            waat_run(root/"replayed",inventory,fixture_map=fixture,checkpoint=cp,checkpoint_sha256=sha_bytes(cp.read_bytes()),fixture_clock=1721)
            self.assertEqual(waat_validate(root/"replayed")["counts"]["directWaatGroupCount"],1)

class SocResumeTests(unittest.TestCase):
    def test_exact_unit_and_cooldown(self):
        with tempfile.TemporaryDirectory() as tmp:
            cp=Path(tmp)/"cp.json"
            plan={"0:0":{"stationId":"S","chargePoint":{"power":22,"plug":"T2"}},
                  "0:1":{"stationId":"S","chargePoint":{"power":50,"plug":"CCS"}}}
            value={"chargePoint":plan["0:0"]["chargePoint"],"status":200,"directTariffs":[],"error":None}
            c=SocCheckpoint(cp,"a"*64,plan,clock=lambda:1000);c.put("0:0",value);c.halt(720)
            sha=sha_bytes(cp.read_bytes())
            with self.assertRaisesRegex(ValueError,"cooldown"):SocCheckpoint(cp,"a"*64,plan,sha,clock=lambda:1719)
            with self.assertRaisesRegex(ValueError,"digest"):SocCheckpoint(cp,"a"*64,plan,"0"*64,clock=lambda:1720)
            with self.assertRaisesRegex(ValueError,"plan mismatch"):SocCheckpoint(cp,"b"*64,plan,sha,clock=lambda:1720)
            c=SocCheckpoint(cp,"a"*64,plan,sha,clock=lambda:1720)
            self.assertEqual(c.get("0:0"),value);self.assertIsNone(c.get("0:1"))
            with self.assertRaisesRegex(ValueError,"unit rejected"):
                c.put("0:1",value)
    def test_collector_resumes_only_missing_exact_point(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/"out";out.mkdir();cp=root/"state"/"soc.json"
            spec=importlib.util.spec_from_file_location("soc_fixture",ROOT/"scripts/collect_swiss_atlas_cpo.py")
            mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
            mod.extract_public_key=lambda:"fixture"
            mod.station_pages=lambda *a:[{"id":"S1","attributes":{"name":"SOC","evse_ids":["CH*SOC*E1"],"evse_operator":"CH*SOC","charge_points":[{"power":22,"plug":"T2"},{"power":50,"plug":"CCS"}]}}]
            calls=[]
            def request(url,key,method,body,**kw):
                power=body["data"]["attributes"]["station"]["charge_point"]["power"];calls.append(power)
                return (429,{"retryAfterSeconds":720}) if power==50 else (200,{"data":[],"included":[]})
            mod.api_call=request
            argv=[str(mod.__file__),"--operator","CH*SOC","--name","SOC","--output",str(out/"soc.json"),"--provider-customer-tariffs","--checkpoint",str(cp)]
            cwd=Path.cwd()
            try:
                os.chdir(out)
                with patch.object(sys,"argv",argv),patch("soc_exact_checkpoint.time.time",return_value=1000),patch("soc_exact_checkpoint.SocCheckpoint.__init__",autospec=True,side_effect=lambda self,path,binding,plan,expected=None: original_init(self,path,binding,plan,expected,clock=lambda:1000)):
                    with self.assertRaises(SystemExit):mod.main()
                self.assertEqual(calls,[22,50]);self.assertFalse((out/"soc.json").exists())
                self.assertEqual(len(json.loads(cp.read_text())["successes"]),1)
                def success(url,key,method,body,**kw):
                    power=body["data"]["attributes"]["station"]["charge_point"]["power"];calls.append(power)
                    return 200,{"data":[],"included":[]}
                calls.clear();mod.api_call=success
                with patch.object(sys,"argv",argv+["--checkpoint-sha256",sha_bytes(cp.read_bytes())]),patch("soc_exact_checkpoint.SocCheckpoint.__init__",autospec=True,side_effect=lambda self,path,binding,plan,expected=None: original_init(self,path,binding,plan,expected,clock=lambda:1720)):
                    mod.main()
                self.assertEqual(calls,[50]);self.assertEqual(len(json.loads((out/"soc.json").read_text())["stations"][0]["chargePoints"]),2)
            finally:os.chdir(cwd)
original_init=SocCheckpoint.__init__
class SocPublicProjectionTests(unittest.TestCase):
    def test_only_technical_url_removed(self):
        from soc_tariff_public_projection import project_soc_tariffs
        old=[{"detailId":"public-id","attributes":{"is_roaming":False},"tariff":{"attributes":{"url":"https://example.invalid/?key=fixture","energy":0.41,"is_direct_payment":True}},"emp":{"id":"SOC"},"cpo":{"id":"SOC"}}]
        new=project_soc_tariffs(old)
        self.assertIn("url",old[0]["tariff"]["attributes"])
        self.assertEqual(new[0]["tariff"]["attributes"],{"energy":0.41,"is_direct_payment":True})
        self.assertEqual(new[0]["emp"],old[0]["emp"])
        self.assertEqual(new[0]["cpo"],old[0]["cpo"])
if __name__=="__main__":unittest.main()

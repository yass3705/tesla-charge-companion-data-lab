import copy
import unittest

from scripts import test_reve_runner_candidate as integration
from scripts.reve_admission_candidate import prepare, stage
from v9_rebuild.canonical import validate
from v9_rebuild.canonical_spain_reve import normalize_spain_reve


class Admission(unittest.TestCase):
    def setUp(self):
        self.runner=integration.Runner(); self.runner.setUp(); self.addCleanup(self.runner.temp.cleanup)
        self.runner.one(101,integration.NOW)
        self.runner.one(103,integration.NOW.replace(hour=20,minute=1))
    def api(self,rid=103,event="workflow_dispatch",**changes):
        run=dict(self.runner.metadata(rid),event=event,**changes)
        job={"name":"reve","status":"completed","conclusion":"success","run_id":rid,"head_sha":integration.HEAD}
        return run,job
    def load(self,rid=103,event="workflow_dispatch",previous=100):
        return prepare(*self.api(rid,event),approved_head=integration.HEAD,get=self.runner.fake_api,previous_run_id=previous)
    def test_completed_both_origins_and_replay(self):
        self.assertEqual(self.load()[0]["runId"],103)
        self.assertEqual(self.load(event="schedule")[0]["runId"],103)
        with self.assertRaises(ValueError):self.load(previous=103)
        with self.assertRaises(ValueError):self.load(101)
        with self.assertRaises(ValueError):self.load(event="push")
    def test_corrupt_envelope_rejected(self):
        self.runner.payloads[1030]+=b"corrupt"
        with self.assertRaisesRegex(ValueError,"ZIP integrity"):
            self.load()
    def test_missing_real_connector_cannot_price_pseudo_connector(self):
        ref=normalize_spain_reve({"rows":[["station","s","a",40,-3,"operator",1,[],
            [["ES*ABC*E1","e","AC",22,1,[],[]]],None,"OPERATIONAL","operator"]]},artifact_sha256="b"*64)
        self.assertIsNone(ref["connectors"][0]["officialConnectorId"])
        receipt,t,s=self.load()
        tariffs={"1":dict(t["1"],evse_id="1",tariffs=[{"currency":"EUR","elements":[
                    {"price_components":[{"type":"ENERGY","vat":21,"price":"0.30","step_size":1}]}]}])}
        statuses={"id:1":dict(s["id:1"],evse_id="ES*ABC*E1")}
        result,why=stage(receipt,tariffs,statuses,ref,source_contract_price_excludes_vat=True)
        self.assertEqual(result,ref)
        self.assertEqual(why,{"1":"no_unique_official_connector"})
        exact=copy.deepcopy(ref)
        exact["connectors"].append(dict(exact["connectors"][0],id="official-physical-plug",sourceConnectorId="1",officialConnectorId="1"))
        old=copy.deepcopy(exact)
        result,why=stage(receipt,tariffs,statuses,exact,source_contract_price_excludes_vat=True)
        validate(result)
        self.assertEqual(exact,old)
        self.assertEqual(result["connectors"],exact["connectors"])
        self.assertEqual(why,{"1":"simple_energy_validated"})
        self.assertEqual(result["offers"][0]["scope"]["connectorId"],"official-physical-plug")
        self.assertEqual(result["offers"][0]["calculationStatus"],"not_evaluated")
        self.assertEqual(stage(receipt,tariffs,statuses,result,source_contract_price_excludes_vat=True)[0],result)

if __name__=="__main__":unittest.main()

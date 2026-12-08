import copy
import unittest
from reve_exact_connector_guard import connector_binding, inspect_energy, offer_index

P={"stationId":"station-one","evseId":"ES*ABC*E1"}
O={"evseIds":["ES*ABC*E1"],"metadata":{"reveConnectorId":"connector","reveLocationId":"station-one","channel":"operator_direct"}}
T=[{"currency":"EUR","elements":[{"price_components":[{"type":"ENERGY","vat":21,"price":"0.30","step_size":1}]}]}]

class Exact(unittest.TestCase):
    def test_connector_requires_existing_evse_and_station(self):
        ref=offer_index([O])
        self.assertEqual(connector_binding(ref,"connector",P),"exact_reference_connector")
        self.assertEqual(connector_binding(ref,"other",P),"missing_reference_connector")
        self.assertEqual(connector_binding(ref,"connector",dict(P,stationId="other")),"reference_station_or_evse_conflict")
        self.assertEqual(connector_binding(ref,"connector",None),"missing_public_evse_binding")
    def test_repeated_connector_rejected(self):
        self.assertEqual(connector_binding(offer_index([O,O]),"connector",P),"ambiguous_reference_connector")
    def test_vat_and_energy_step_preserved(self):
        reason,price=inspect_energy(T,source_contract_price_excludes_vat=True)
        self.assertEqual(reason,"simple_energy_validated")
        self.assertEqual(price,{"pricePerKwhIncludingVat":"0.3630","energyStepWh":1,"currency":"EUR"})
        self.assertEqual(inspect_energy(T,source_contract_price_excludes_vat=False)[0],"price_tax_contract_unverified")
        t=copy.deepcopy(T); del t[0]["elements"][0]["price_components"][0]["vat"]
        self.assertEqual(inspect_energy(t,source_contract_price_excludes_vat=True)[0],"vat_unproven")
    def test_never_simplify_nonenergy_or_restrictions(self):
        t=copy.deepcopy(T);t[0]["elements"][0]["price_components"][0]["type"]="PARKING_TIME"
        self.assertEqual(inspect_energy(t,source_contract_price_excludes_vat=True)[0],"component_requires_validation")
        t=copy.deepcopy(T); t[0]["elements"][0]["restrictions"]={"min_duration":3600}
        self.assertEqual(inspect_energy(t,source_contract_price_excludes_vat=True)[0],"restriction_requires_validation")
        t=copy.deepcopy(T); t[0]["start_date_time"]="2026-12-01T00:00:00Z"
        self.assertEqual(inspect_energy(t,source_contract_price_excludes_vat=True)[0],"dated_rule_requires_validation")

if __name__=="__main__":unittest.main()

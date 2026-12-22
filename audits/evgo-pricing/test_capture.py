import copy
import importlib.util
import json
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('audit',Path(__file__).with_name('capture.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class PricingAuditTests(unittest.TestCase):
    def sample(self):
        return {'id':'7','zones':[{'id':'71','evses':[{'id':'15',
             'tariffId':'2','connectors':[{'id':'15','name':'Type 2'}]}]}]}
    def test_reference_only_is_not_a_price(self):
        r=m.capture_location(self.sample())
        self.assertEqual(len(r['rows']),1)
        self.assertEqual(r['rows'][0]['scope'],{'locationId':'7','zoneId':'71','evseId':'15'})
        self.assertEqual(r['rows'][0]['fields'],{'tariffId':'2'})
        self.assertFalse(r['sourceSchemaVerified'])
        self.assertFalse(r['publication'])
    def test_real_historical_capture_no_native_numeric_grid_assigned(self):
        real=json.loads(Path('reports/morocco/evgo/latest-pin-hydration.json').read_text())
        count=0
        for version in real['versions'].values():
            for record in version['locations']:
                if not record.get('location'):
                    continue
                r=m.capture_location(record['location'])
                self.assertFalse(r['sourceSchemaVerified'])
                self.assertFalse(r['publication'])
                count+=1
                for row in r['rows']:
                    self.assertFalse(set(row['fields']) & {'price','pricing','tariff','pricePerMinute'})
        self.assertGreater(count,0)
        print(f'{count} real historical sanitized locations: no captured native amount')
    def test_nested_business_fields_preserved_without_account_data(self):
        data=self.sample();e=data['zones'][0]['evses'][0]
        e['tariff']={'id':'2','currency':'MAD','elements':[{'price_components':[
          {'type':'TIME','price':30,'vat':0,'step_size':60,'accountId':'SENSITIVE'},
          {'type':'PARKING_TIME','price':30,'vat':0,'step_size':60,'customerToken':'SENSITIVE'}
        ],'restrictions':{'min_duration':0}}],'privateNote':'SENSITIVE'}
        e['futurePriceShape']={'value':'SENSITIVE'}
        e['pricingToken']='SENSITIVE'
        data['value']=9876543 # unrelated location-level scalar
        r=m.capture_location(data)
        row=r['rows'][0]
        self.assertEqual(row['fields']['tariff']['elements'][0]['price_components'][0],{'type':'TIME','price':30,'vat':0,'step_size':60})
        s=json.dumps(r)
        self.assertNotIn('SENSITIVE',s)
        self.assertNotIn('9876543',s)
        self.assertIn('futurePriceShape',row['uninterpreted_field_names'])
        self.assertNotIn('pricingToken',s)
        self.assertFalse(r['sourceSchemaVerified'])
    def test_refuse_duplicate_evses_and_missing_ids(self):
        data=self.sample();zone=data['zones'][0];zone['evses'].append(copy.deepcopy(zone['evses'][0]))
        with self.assertRaises(ValueError): m.capture_location(data)
    def ocpi_example(self):
        return {'id':'example','currency':'MAD','elements':[{'price_components':[
            {'type':'TIME','price':30,'vat':0,'step_size':60},
            {'type':'PARKING_TIME','price':30,'vat':0,'step_size':60}
        ]}]}
    def test_documented_standard_fixture_arithmetic_only(self):
        tariff=self.ocpi_example()
        with self.assertRaises(ValueError): m.qualify_documented_ocpi_fixture(tariff,documented_format='EVGO native')
        result=m.qualify_documented_ocpi_fixture(tariff,documented_format='OCPI 2.2.1 Tariff')
        for d in ['TIME','PARKING_TIME']:
            self.assertEqual(m.Decimal(result['components'][d]['perMinute']),m.Decimal('0.50'))
            self.assertEqual(result['components'][d]['stepSeconds'],60)
        self.assertFalse(result['publication']);self.assertFalse(result['admissible'])
        tariff['elements'][0]['price_components'][0]['price']=36
        changed=m.qualify_documented_ocpi_fixture(tariff,documented_format='OCPI 2.2.1 Tariff')
        self.assertEqual(m.Decimal(changed['components']['TIME']['perMinute']),m.Decimal('0.60'))
    def test_refuse_unexplained_conditions_even_if_prices_match(self):
        for mutate in [
            lambda t:t['elements'][0].update(restrictions={'min_duration':60}),
            lambda t:t['elements'][0]['price_components'][1].pop('step_size'),
            lambda t:t['elements'][0]['price_components'][0].pop('vat'),
            lambda t:t['elements'][0]['price_components'][1].update(type='TIME'),
            lambda t:t['elements'][0]['price_components'][1].update(price=None),
            lambda t:t.update(currency=''),
            lambda t:t.update(min_price={'excl_vat':10}),
        ]:
            tariff=self.ocpi_example();mutate(tariff)
            with self.assertRaises(ValueError):m.qualify_documented_ocpi_fixture(tariff,documented_format='OCPI 2.2.1 Tariff')

if __name__=='__main__': unittest.main()

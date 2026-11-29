import gzip,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts.atlante import extract_atlante as e

class UnifiedAtlanteTest(unittest.TestCase):
    def fixture(self,path):
        if path.startswith('/map-locations?'):
            country='IT' if 'ITATE' in path else 'FR'
            return {'locations':[{'id':country+'-station','countryCode':country,'partyId':'ATE' if country=='IT' else 'ATL'}],'locationSummaries':[]}
        country='IT' if 'IT-station' in path else 'FR';party='ATE' if country=='IT' else 'ATL';eid=country+'*'+party+'*E1'
        if path.endswith('/tariffs'):
            return [{'identifiers':{'evseId':eid,'connectorId':'1'},'priceComponents':[{'priceDimension':'ENERGY','currency':'EUR','price':{'incl_vat':0.5}}]}]
        return {'id':country+'-station','countryCode':country,'partyId':party,'operatorName':'Atlante','coordinates':'45,7','evses':[{'evseId':eid,'connectors':[{'evseConnectorId':'1','evseCommonConnectorType':'CCS','evsePowerType':'DC','max_electric_power':150}]}]}
    def test_direct_single_file_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as t,patch.object(e,'request',side_effect=self.fixture),patch.object(e,'OFFLINE',False),patch.object(e,'RESUME',False):
            root=Path(t);f=root/'atlante_direct_fr_it.json.gz'
            data=e.collect_unified(root/'raw',f,1)
            self.assertEqual(len(data['locations']),2)
            self.assertEqual(data['countryReports']['FR']['boundingBox'],[41,-6,52,10])
            self.assertEqual(data['countryReports']['IT']['boundingBox'],[35,6,48,19])
            self.assertEqual(json.loads(gzip.decompress(f.read_bytes())),data)
            self.assertEqual(list(root.rglob('*.gz')),[f])
            self.assertFalse(list(root.rglob('stations.json')))
            self.assertFalse(list(root.rglob('report.json')))
            self.assertEqual(e.country_view(data,'FR')['locations'][0]['countryCode'],'FR')
            self.assertEqual(e.country_view(data,'IT')['locations'][0]['countryCode'],'IT')
            self.assertEqual(e.validate_unified(data),data['countryReports'])
            bad=json.loads(json.dumps(data));bad['locations'][0]['connectors'][0]['pricePerKwhEur']=0.99
            with self.assertRaises(ValueError):e.validate_unified(bad)
    def test_incomplete_country_no_output(self):
        def fail(path):
            if 'IT-station' in path and path.endswith('/tariffs'):raise OSError('fixture')
            return self.fixture(path)
        with tempfile.TemporaryDirectory() as t,patch.object(e,'request',side_effect=fail),patch.object(e,'OFFLINE',False),patch.object(e,'RESUME',False):
            root=Path(t);f=root/'atlante_direct_fr_it.json.gz'
            with self.assertRaises(ValueError):e.collect_unified(root/'raw',f,1)
            self.assertFalse(f.exists())
if __name__=='__main__':unittest.main()

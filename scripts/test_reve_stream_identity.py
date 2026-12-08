import unittest
from reve_stream_identity import resolve

def site(station,*evses):
    return [station,None,None,None,None,None,None,None,[[v] for v in evses]]

class Identity(unittest.TestCase):
    def test_require_exact_internal_then_public(self):
        tariffs=[{'connector_id':'c','evse_id':'internal'}]
        self.assertEqual(list(resolve(tariffs,[{'id':'internal','evse_id':'ES*ABC*E1'}],
                         [site('s1','ES*ABC*E1')])),[('c','unique_public_evse',{'stationId':'s1','evseId':'ES*ABC*E1'})])
        self.assertEqual(list(resolve([{'connector_id':'c','evse_id':'ES*ABC*E1'}],[],[site('s1','ES*ABC*E1')])),
                         [('c','no_internal_status',None)])
    def test_ambiguity_fails_closed(self):
        c={'connector_id':'c','evse_id':'internal'}
        status=[{'id':'internal','evse_id':'X'}]
        self.assertEqual(list(resolve([c],status,[site('one','X'),site('two','X')]))[0][1],'ambiguous_public_evse')
        self.assertEqual(list(resolve([c],status+[{'id':'internal','evse_id':'Y'}],[site('one','X','Y')]))[0][1],'ambiguous_internal')
        self.assertEqual(list(resolve([c,c],status,[site('one','X')]))[0][1],'ambiguous_connector')
    def test_no_normalization_guess(self):
        c={'connector_id':'c','evse_id':'internal'}
        rs=list(resolve([c],[{'id':'internal','evse_id':'ES*ABC*E1'}],[site('one','ESABCE1')]))
        self.assertEqual(rs,[('c','no_static_evse',None)])

if __name__=='__main__':unittest.main()

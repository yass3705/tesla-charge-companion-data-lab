from datetime import datetime,timedelta,timezone
from unittest import TestCase
from ev_native_fr import admit


class Gate(TestCase):
    def test_isolated(self):
        now=datetime.now(timezone.utc)
        ledger=dict(completed=[0,2],mode='full')
        ids=list('abcd')
        stamps={k:now.isoformat() for k in ids}
        rows={k:dict(tariffHash='test',tariff=dict(evses=[{}])) for k in ids}
        def check(offset):
            return admit(offset,ids,ledger,stamps,rows,now,2)
        good=check(2)
        stamps['a']=(now-timedelta(days=7)).isoformat()
        check(0)
        stamps['a']=(now-timedelta(days=7,microseconds=1)).isoformat()
        with self.assertRaises(ValueError): check(0)
        self.assertEqual(check(2),good)
        ledger['pending']=dict(pks=['c'])
        with self.assertRaises(ValueError): check(2)
        ledger.pop('pending')
        stamps.pop('c')
        with self.assertRaises(ValueError): check(2)
        stamps['c']=now.isoformat()
        rows.pop('d')
        with self.assertRaises(ValueError): check(2)

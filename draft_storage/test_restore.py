from tempfile import TemporaryDirectory
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest import TestCase
from restore_group import restore
from ev_native_fr import admit
from store import sha,encode


class Restore(TestCase):
    def test_synthetic(self):
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        ids=list(map(str,range(6000)))
        times={k:now.isoformat() for k in ids}
        rows={k:dict(tariffHash='test',tariff=dict(evses=[{}])) for k in ids}
        r=admit(0,ids,dict(mode='full',completed=[0]),times,rows,now,6000)
        r.update(country='FR',channel='Electroverse',publication=False,issuedAt=now.isoformat(),
                 decision='admit-for-offline-qualification')
        files={'native.json':r,'irve.json':[dict(electroverseLocationPk=k) for k in ids],
               'checked.json':list(times.items()),'excluded.json':[]}
        for n in range(6):
            files[f'group-{n}.json']=list(rows.items())[n*1000:n*1000+1000]
        with TemporaryDirectory() as d:
            p=Path(d)
            for k,v in files.items():
                (p/k).write_bytes(encode(v))
            index=encode(dict(schema='private-fr-group-v1',publication=False,offset=0,count=6000,
                              files={k:sha(encode(v)) for k,v in files.items()}))
            (p/'index.json').write_bytes(index)
            def read(t):
                return restore(p,sha(index),sha(encode(r)),t)
            self.assertEqual(len(read(now+timedelta(days=7))[1]),6000)
            self.assertIsNone(read(now+timedelta(days=7,seconds=1)))
            (p/'group-2.json').write_bytes(b'[]')
            with self.assertRaises(ValueError): read(now)

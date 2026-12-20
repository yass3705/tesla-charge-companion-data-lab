import unittest
from tempfile import TemporaryDirectory
from datetime import datetime,timezone,timedelta
from pathlib import Path
from issue_exact import admit, calculate, encode, group, head, sha, subprocess


def seed(folder,now):
    folder.mkdir()
    ids=list(map(str,range(6000)))
    times={k:now.isoformat() for k in ids}
    rows={k:dict(electroverseLocationPk=k,tariffHash='a'*64,fetchedAt=times[k],
                 tariff=dict(evses=[])) for k in ids}
    connector=dict(pk='c',isChargingFree=False,kilowatts=22,standard=dict(name='IEC_62196_T2'),
                   priceComponents=[{'__typename':'ConsumptionRate','formattedValue':'2 EUR'}])
    rows['0']['tariff']['evses']=[dict(pk='e',physicalReference='FRTEST',connectors=[connector])]
    mappings=[dict(electroverseLocationPk=k,irvePdcIds=[]) for k in ids]
    mappings[0].update(irvePdcIds=['FRTEST'],irveStationId='FRSITE',irve=dict(operator='op'),
                       electroverse=dict(lat=44.7,lon=-0.8,operatorId='op'))
    old=admit(0,ids,dict(mode='full',completed=[0]),times,rows,now,6000)
    old.update(schema='data-lab/ev-fr-batch/v1',country='FR',channel='Electroverse',publication=False,
               decision='admit-for-offline-qualification',issuedAt=now.isoformat(),issuerRun=2,
               run=4,head='c'*40,job=3,cycle=dict(baselineSetSha256='e'*64),artifacts=[[5]])
    files={'native.json':old,'irve.json':mappings,'excluded.json':[],'checked.json':list(times.items())}
    for i in range(6):
        files[f'group-{i}.json']=list(rows.items())[1000*i:1000*(i+1)]
    for name,obj in files.items():
        (folder/name).write_bytes(encode(obj))
    index=encode(dict(schema='private-fr-group-v1',publication=False,offset=0,count=6000,
                      files={k:sha(encode(v)) for k,v in files.items()}))
    (folder/'index.json').write_bytes(index)
    for args in [['init','-q'],['add','.'],['-c','user.name=Fixture','-c','user.email=test@example.invalid','commit','-qm','synthetic']]:
        subprocess.run(['git',*args],cwd=folder,check=True)
    return dict(archive=head(folder),index=sha(index),receipt=sha(encode(old)),sourceRun=4,sourceHead=old['head'],offset=0)


class Issuer(unittest.TestCase):
    def test_origin(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'bundle'
            now=datetime.now(timezone.utc)
            origin=seed(p,now)
            restored=group(p,origin,now)
            r=calculate(restored,origin,dict(run=8,head='d'*40),now,True)
            self.assertNotEqual(sha(encode(r)),origin['receipt'])
            for field in ['archive','receipt','index','sourceHead']:
                with self.assertRaises(ValueError):
                    group(p,dict(origin,**{field:'0'*len(origin[field])}),now)
            with self.assertRaises(ValueError):
                group(p,origin,now+timedelta(days=8))
            (p/'group-1.json').write_bytes(b'[]')
            with self.assertRaises(ValueError):
                group(p,origin,now)

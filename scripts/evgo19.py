import hashlib,json,zipfile
from pathlib import Path
base=Path('live/snapshot-inputs/MA/sources/evgo-production.json').read_bytes()
assert hashlib.sha256(base).hexdigest()=='e2d362cc6c5456f55a2e9615bc89e0f3f0002c995f73f1316efcfb5c8a5550f3'
with zipfile.ZipFile('source.zip') as z:
    print('FILES',z.namelist()[:6])
    f,=[p for p in z.namelist() if p.endswith('latest-production-stations.json')]
    raw=z.read(f)
def index(doc):
    stations,evses={},{}
    for s in doc['stations']:
        sid=s['locationId']
        assert sid not in stations
        stations[sid]=s
        for e in s['evses']:
            assert e['id'] not in evses
            evses[e['id']]=sid
    return stations,evses
old,op=index(json.loads(base))
d=json.loads(raw)
new,np=index(d)
assert old.keys()<=new.keys() and op.items()<=np.items()
extra=[{k:s.get(k) for k in ['locationId','name','latitude','longitude','updatedAt','timezone']} for i,s in new.items() if i not in old]
points=[dict(station=i,**{k:e.get(k) for k in ['id','identifier','status','currentType','maxPower','tariffId','isFree','priceMAD']}) for i,s in new.items() for e in s['evses'] if e['id'] not in op]
report=dict(sha256=hashlib.sha256(raw).hexdigest(),date=d['source_generated_at'],before=[len(old),len(op)],after=[len(new),len(np)],extra=extra,points=points)
print('DELTA',json.dumps(report))
Path('evgo19.json').write_text(json.dumps(report))

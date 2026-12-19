from scripts.read_completed_groups import latest,gh,hashlib,zipfile,io,json
from collections import Counter
import gzip
r,a=latest('tcc-v9-collection-MA_evgo')
raw=gh('actions/artifacts/'+str(a['id'])+'/zip',binary=True)
assert 'sha256:'+hashlib.sha256(raw).hexdigest()==a['digest']
z=zipfile.ZipFile(io.BytesIO(raw))
for k in z.namelist():
    if not k.endswith(('.json','.json.gz')):continue
    data=json.loads(gzip.decompress(z.read(k)) if k.endswith('.gz') else z.read(k))
    if not isinstance(data,dict) or not data.get('stations'):continue
    evses=[e for s in data['stations'] for e in s.get('evses',[])]
    print('EVGO',k.split('/')[-1],data.get('source_generated_at'),len(data['stations']),len(evses),Counter((e.get('isFree'),str(e.get('tariffId')),e.get('priceMAD')) for e in evses))

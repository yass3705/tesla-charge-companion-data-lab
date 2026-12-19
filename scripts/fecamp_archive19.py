"""Read one public station in a previously captured Electra archive, offline."""
import gzip,hashlib,json,zipfile
from pathlib import Path
file=Path('source.zip')
digest=hashlib.sha256(file.read_bytes()).hexdigest()
assert digest=='828aaa617c7d773f38d321a3d89dbc9691a2968fabd0197ee57fe1aef0d5b833'
with zipfile.ZipFile(file) as z:
    key,=[f for f in z.namelist() if f.endswith('/source-locations.json.gz')]
    raw=z.read(key)
sites=json.loads(gzip.decompress(raw))['locations']
site,=[s for s in sites if s['id']=='069cc584-3292-4939-88c3-9a763107f809']
ids={e['evseId'] for e in site['evses']}
assert len(ids)==len(site['evses'])==8
assert sum(e.get('evseId') in ids for s in sites for e in s['evses'])==8
proof=dict(artifact=16813384995,sha256=digest,sourceSha256=hashlib.sha256(raw).hexdigest(),site=site)
print('ARCHIVE',json.dumps(proof,sort_keys=True,ensure_ascii=False))
Path('fecamp.json').write_text(json.dumps(proof,sort_keys=True,ensure_ascii=False))

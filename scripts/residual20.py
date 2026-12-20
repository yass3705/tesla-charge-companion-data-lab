"""Inspect residual EVSE references, never infer price."""
import collections,json,sys,gzip,re,hashlib
from pathlib import Path
def key(s):
    return re.sub('[ *-]','',s.upper()) if isinstance(s,str) and re.fullmatch('[A-Za-z0-9 *-]+',s) else ''
p=Path(sys.argv[1])
assert hashlib.sha256(p.read_bytes()).hexdigest()=='d32ba15a7a7d353336470de58181f9b6a9a4f6ff9366e3878f52c62ae1818e7d'
owners=collections.defaultdict(list)
for row in json.loads(gzip.decompress(p.read_bytes())):
    for g in row[8]:
        for k in g[6]:
            if key(k):owners[key(k)].append((row[0],k))
out=[]
for r in json.loads(Path(sys.argv[2]).read_bytes())['locations']:
    for e in r['evses']:
        k=e.get('evseId')
        hits=owners[key(k)]
        why='missing_id' if not key(k) else 'no_match' if not hits else 'collision' if len(hits)>1 else 'exact' if k==hits[0][1] else 'normalized'
        out.append([r['electraLocationId'],e['id'],k,r['reason'],why,hits])
print(len(out),collections.Counter(x[4] for x in out))
Path(sys.argv[3]).write_text(json.dumps(out))

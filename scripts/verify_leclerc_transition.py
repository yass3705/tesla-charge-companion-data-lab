"""Reclassify only the reviewed pair of station renumberings in an offline copy."""
from pathlib import Path
import collections, gzip, hashlib, json, math, re
def norm(code):
    return re.sub(r'[.*\s-]','',code.upper())
def inventory(path,digest):
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==digest
    rows=json.load(gzip.open(path))
    counts=collections.Counter()
    for r in rows:
        counts.update({norm(p) for c in r[8] for p in c[6]})
    return {r[0]:r for r in rows},counts
def validate(x,y,before,after):
    assert x[1:3]==y[1:3] and x[5:9]==y[5:9] and x[5]=='E.LECLERC | FR*LE2'
    dist=111320*math.hypot(x[3]-y[3],(x[4]-y[4])*math.cos(math.radians(x[3])))
    assert dist<2
    ids={p for c in x[8] for p in c[6]}
    assert len(ids)==x[6] and all(p.startswith('FRLE2E') and before[norm(p)]==after[norm(p)]==1 for p in ids)
    return ids,dist
path=Path('data/snapshot-inputs/FR/irve-source-review.json.gz')
review=json.load(gzip.open(path))
old,before=inventory('oct.gz',review['comparisonNational']['allSha256'])
new,after=inventory('data/runtime/data/v9/france-static/all.json.gz','123afe4d273354b82cb8e84a9bc81d3dc8215ed93722c81b530f7815604296ac')
approved={}
for a,b in [('FRLE2P4689578814665588176','FRLE2P2065861108419868068'),('FRLE2P7638053399659327319','FRLE2P4956359327496492646')]:
    ids,dist=validate(old[a],new[b],before,after)
    print('IDENTITY',a,b,len(ids),round(dist,2))
    for p in ids:
        approved[p]=(a,b)
    for i,value in [(5,'other'),(3,0),(8,[]),(2,'other')]:
        changed=new[b].copy()
        changed[i]=value
        try: validate(old[a],changed,before,after)
        except AssertionError: continue
        raise AssertionError('unsafe transition')
for name in ['electra','electroverse']:
    platform=review['platforms'][name]
    held=[]
    released=[]
    for r in platform['review']:
        if len(r['evseIds'])==1 and r['evseIds'][0] in approved:
            a,b=approved[r['evseIds'][0]]
            assert r['reason']=='relocated_unique' and r['previousStationIds']==[a] and r['currentStationIds']==[b]
            released.append(r)
        else:
            held.append(r)
    assert len(released)==len(approved)==26 and {r['evseIds'][0] for r in released}==set(approved)
    platform['review']=held
    platform['offlineReviewedTransitions']=released
with gzip.open(path,'wt') as f: json.dump(review,f)

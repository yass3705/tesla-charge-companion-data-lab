"""Offline, additive replacement of strictly identical scope. No live writer."""
from pathlib import Path
import re,gzip,hashlib,json,collections,datetime,copy
live=Path('live')
prefix='snapshot-inputs/FR/platforms/electroverse/'
def sha(b):return hashlib.sha256(b).hexdigest()
def get(path):
    b=path.read_bytes()
    if path.is_relative_to(live):assert sha(b)==catalogue['files'][str(path.relative_to(live))]
    return json.loads(gzip.decompress(b) if path.suffix=='.gz' else b)
pointer=json.loads((live/'current.json').read_bytes())
blob=(live/'data-manifest.json').read_bytes()
assert sha(blob)==pointer['manifestSha256']
catalogue=json.loads(blob)
def offers(folder):
    for t in get(folder/'manifest.json')['tiles']:
        p=folder/t['file']
        assert sha(p.read_bytes())==t['sha256']
        yield from get(p)['emspOffers']
def stamp(v):return datetime.datetime.fromisoformat(v.replace('Z','+00:00'))
def terms(o):
    p=copy.deepcopy(o['pricing'])
    for r in p.get('rules',[]):
        kwh=r.pop('pricePerKwh',None)
        if type(kwh) not in (int,float) or not 0<kwh<float('inf'):return None
    return p if p.get('rules') else None
def scope(o):
    m=o['metadata']
    return [o['evseIds'],o['provider'],o['countries'],o['currency'],o['verifiedScope'],m.get('physicalReference'),m.get('electroverseLocationPk'),m.get('electroverseEvsePk'),m.get('connectorPks')]
groups=get(Path('groups.json'))
source=collections.defaultdict(list)
for r in offers(Path('compiled')):source[r['id']].append(r)
base=list(offers(live/prefix))
freq=collections.Counter(o['id'] for o in base)
def norm(s):return re.sub(r'[ *-]','',s.upper()) if isinstance(s,str) and re.fullmatch(r'[A-Za-z0-9 *-]+',s) else ''
owners=collections.defaultdict(set)
samples=[]
for row in get(live/'runtime/data/v9/france-static/all.json.gz'):
    for g in row[8]:
        for k in g[6]:owners[norm(k)].add((row[0],k))
mapping={str(r['electroverseLocationPk']):r['irveStationId'] for r in get(Path('state/pending/state/data/electroverse/irve_location_mapping.json'))['mappings']}
before=[o['id'] for o in base]
memo=set()
for group in groups['groups']:
    ids=set(group['ids'])
    assert not memo&ids
    memo.update(ids)
    log=[]
    def apply():
        def note(reason):
            counts[reason]+=1
            log.append([b['id'],b['evseIds'],reason])
        counts=collections.Counter()
        for i,b in enumerate(base):
            loc=b['metadata'].get('electroverseLocationPk')
            if loc not in ids:continue
            hits=source[b['id']]
            if len(hits)!=1 or freq[b['id']]!=1:note('missing_source_id' if not hits else 'id_collision');continue
            a=hits[0];m=a['metadata']
            if (scope(a)!=scope(b) or a['currency']!='EUR' or a['countries']!=['FR'] or a['provider']!='Electroverse'
                or a['verifiedScope']!='exact_evse' or not m.get('connectorPks') or None in m['connectorPks']
                or len(a['evseIds'])!=1 or not norm(a['evseIds'][0]).startswith('FR')
                or len(owners[norm(a['evseIds'][0])])!=1 or {norm(site) for site,_ in owners[norm(a['evseIds'][0])]}!={norm(mapping[loc])}
                or not b['metadata'].get('verified') or b['metadata'].get('incompletePricingReason')):
                note('identity_review');continue
            if not m.get('fetchedAt') or not b['metadata'].get('fetchedAt') or stamp(m['fetchedAt'])<=stamp(b['metadata']['fetchedAt']):
                note('not_newer');continue
            if a['pricing']==b['pricing']:note('same');continue
            if not terms(a) or terms(a)!=terms(b):note('terms_review');continue
            base[i]={**b,'pricing':a['pricing'],'metadata':{**b['metadata'],'tariffHash':m['tariffHash'],'fetchedAt':m['fetchedAt'],'sourceRun':groups['run'],'sourceArtifact':groups['artifact'],'groupOffset':group['offset']}}
            samples.append([b,base[i]])
            note('candidate')
        return counts
    counts=apply()
    first=log[:]
    for key,rows in source.items():
        for o in rows:
            if key in freq or o['metadata'].get('electroverseLocationPk') not in ids:continue
            ks=o['evseIds']
            reason=('source_collision' if len(rows)!=1 else 'not_unique_irve' if len(ks)!=1 or len(owners[norm(ks[0])])!=1 else 'unverified_terms' if not terms(o) else 'requires_independent_scope_proof')
            first.append([key,ks,'new_'+reason])
    print('NEW',dict(collections.Counter(r for _,_,r in first if r.startswith('new_'))))
    Path('group-receipts',str(group['offset'])+'.ids.json').write_text(json.dumps(first))
    assert not apply()['candidate']
    assert [o['id'] for o in base]==before
    folder=Path('group-receipts')
    folder.mkdir(exist_ok=True)
    receipt={'source':'FR:electroverse_full','parent':groups['parent'],'run':groups['run'],'artifact':groups['artifact'],
             'base':pointer,'offset':group['offset'],'size':len(ids),'decisions':counts,'offers':len(base),
             'digest':sha(json.dumps([b for a,b in samples if b['metadata']['groupOffset']==group['offset']],sort_keys=True).encode()),
             'publication':False}
    (folder/(str(group['offset'])+'.json')).write_text(json.dumps(receipt,sort_keys=True))
    print('GROUP DELTA',group['offset'],dict(counts),'replay 0','preserved',len(before))
print('PUBLIC BASE',pointer['revision'],'REVE',catalogue.get('reveOverlay'),'untouched, offline only')

Path('quotes.json').write_text(json.dumps(samples))

# Private replay workspace only. Bind input before copying any candidate.
renew=get(live/'snapshot-inputs/FR/irve-renewal.json')
assert (renew['state'],renew['runId'],renew['artifactId'],renew['allSha256'])==('accepted',50600555197,17355926405,catalogue['files']['runtime/data/v9/france-static/all.json.gz'])
existing={norm(k) for o in base for k in o['evseIds']}
locations=collections.Counter(norm(k) for rows in source.values() for o in rows for k in o['evseIds'])
review=[]
for key,rows in source.items():
    for o in rows:
        m=o['metadata']
        loc=m['electroverseLocationPk']
        if loc not in memo or freq[key]:continue
        k=norm(o['evseIds'][0])
        reason=('duplicate_source' if len(rows)!=1 or locations[k]!=1 else
          'already_covered_other_id' if k in existing else
          'missing_irve' if not owners[k] else 'ambiguous_irve' if len(owners[k])!=1 else
          'station_mismatch' if not norm(mapping[loc]) or norm(mapping[loc])!=norm(next(iter(owners[k]))[0]) else
          'scope_missing' if not k.startswith('FR') or not m.get('verified') or not m.get('electroverseEvsePk') or not all(m.get('connectorPks') or [None]) or o['currency']!='EUR' or not terms(o) else
          'requires_current_connector_and_access_check')
        review.append([key,k,reason])
print('ADDITIONS',dict(collections.Counter(x[-1] for x in review)))
Path('group-receipts/new.json').write_text(json.dumps(review))
import shutil
dst=Path('candidate')/prefix
shutil.copytree(live/prefix,dst)
changes={b['id']:b for a,b in samples}
manifest=get(dst/'manifest.json')
for tile in manifest['tiles']:
    p=dst/tile['file']
    payload=get(p)
    if not any(o['id'] in changes for o in payload['emspOffers']):continue
    payload['emspOffers']=[changes.get(o['id'],o) for o in payload['emspOffers']]
    p.write_bytes(gzip.compress(json.dumps(payload).encode(),mtime=0))
    tile['sha256']=sha(p.read_bytes())
(dst/'manifest.json').write_text(json.dumps(manifest))
assert list(offers(dst))==base
Path('actual.json').write_text(json.dumps({b['id']:next(iter(owners[norm(b['evseIds'][0])]))[1] for a,b in samples}))
points={}
for row in get(live/'runtime/data/v9/france-static/all.json.gz'):
    for g in row[8]:
        for k in g[6]:
            points[k]=[row[3],row[4],row[5],g[2],g[3]]
actual=get(Path('actual.json'))
from collections import defaultdict
sites=defaultdict(list)
for b,k in actual.items():
    sites[tuple(points[k][:2])].append(k)
Path('sites.json').write_text(json.dumps(sorted([[*s,ks] for s,ks in sites.items()],key=lambda x:-len(x[2]))))
print('SITES',len(sites))
for path in Path('state/pending/state/data/electroverse/tariff_cache').glob('shard-*.json'):
    for k,v in get(path)['stations'].items():
        if any(str(x['metadata']['electroverseLocationPk'])==k for _,x in samples):
            e=v['tariff']['evses'][0]
            print('KEYS',list(v),list(v['tariff']),list(e),list(e['connectors'][0]))
            break
    else:continue
    break
# Qualify physical evidence against current IRVE; preserve all rejected rows.
import math
rawroot=Path('state/pending/state/data/electroverse')
linked={str(r['electroverseLocationPk']):r for r in get(rawroot/'irve_location_mapping.json')['mappings']}
raw={}
for path in (rawroot/'tariff_cache').glob('shard-*.json'):
    for k,v in get(path)['stations'].items():
        for e in v['tariff']['evses']:
            raw[(k,str(e.get('pk')))]=e
irve=collections.defaultdict(list)
for row in get(live/'runtime/data/v9/france-static/all.json.gz'):
    for g in row[8]:
        for k in g[6]:irve[norm(k)].append((row,g,k))
def gate(b):
    key=norm(b['evseIds'][0])
    if len(irve[key])!=1 or locations[key]!=1:return 'collision'
    row,g,k=irve[key][0]
    m=b['metadata']
    loc=m['electroverseLocationPk']
    site=linked[loc]
    if norm(row[0])!=norm(site['irveStationId']):return 'station'
    op=site['irve'].get('operator')
    if not op or op.casefold() not in [str(x).casefold() for x in (row[5],row[10])] or not site['electroverse'].get('operatorId'):return 'operator'
    geo=site['electroverse']
    if not geo.get('lat') or not geo.get('lon') or math.hypot((geo['lat']-row[3])*111320,(geo['lon']-row[4])*111320*math.cos(math.radians(row[3])))>15:return 'distance'
    e=raw.get((loc,str(m['electroverseEvsePk'])))
    if not e or norm(e.get('physicalReference'))!=key or not e.get('connectors'):return 'physical'
    for c in e['connectors']:
        if c.get('pk') not in m['connectorPks'] or c.get('isChargingFree') is not False:return 'contract'
        t=(c.get('standard') or {}).get('name')
        if not ((t=='IEC_62196_T2' and g[2]=='AC' and 'Type 2' in g[1]) or (t=='IEC_62196_T2_COMBO' and g[2]=='DC' and 'CCS' in g[1])):return 'type'
        if not c.get('kilowatts') or c['kilowatts']!=g[3]:return 'power'
    return 'pass'
print('PHYSICAL',dict(collections.Counter(gate(b) for a,b in samples)))
print('ADDITION PHYSICAL',dict(collections.Counter(gate(source[i][0]) for i,k,r in review if r.startswith('requires'))))
base0=list(offers(live/prefix))
occupancy=collections.Counter(norm(k) for b in base0 for k in b['evseIds'])
allow={b['id']:b for a,b in samples if gate(b)=='pass' and occupancy[norm(b['evseIds'][0])]==1}
print('ALLOWED',len(allow))
Path('allow.json').write_text(json.dumps([actual[id] for id in allow]))
# Ablation control: same 129 replacements without the scoped PDC identity change.
ctrl=Path('priceonly')/prefix
shutil.copytree(live/prefix,ctrl)
manifest=get(ctrl/'manifest.json')
for tile in manifest['tiles']:
    p=ctrl/tile['file']
    payload=get(p)
    if not any(o['id'] in allow for o in payload['emspOffers']):continue
    payload['emspOffers']=[allow.get(o['id'],o) for o in payload['emspOffers']]
    p.write_bytes(gzip.compress(json.dumps(payload).encode(),mtime=0))
    tile['sha256']=sha(p.read_bytes())
(ctrl/'manifest.json').write_text(json.dumps(manifest))
assert len(allow)==len(set(actual[k] for k in allow))
for k,v in catalogue['files'].items():
    assert sha((live/k).read_bytes())==v
print('GATE',len(catalogue['files']),len(allow))
checks=get(rawroot/'tariff_cache/checked-at.json')['checkedAt']
dates=[]
for b in allow.values():
    m=b['metadata']
    t=stamp(checks[m['electroverseLocationPk']])
    if t<stamp(m["fetchedAt"]): print("CHECK_PRIOR", (stamp(m["fetchedAt"])-t).total_seconds())
    dates.append(t)
print('CHECKED',len(dates),str(min(dates)),str(max(dates)),collections.Counter(str(d.date()) for d in dates))
# Reproduce previously withheld sites as anonymous station and provider keys.
targets=[s for s in get(Path('sites.json')) if set(s[2])&set(get(Path('allow.json')))]
assert len(targets)==26
held={k for i in (5,13,22) for k in targets[i][2]}
assert len(held)==16
print('DENY',sorted({(sha(norm(row[0]).encode()),sha(str(b['metadata']['electroverseLocationPk']).encode())) for key,b in allow.items() if actual[key] in held for row,_,_ in irve[norm(actual[key])]}))

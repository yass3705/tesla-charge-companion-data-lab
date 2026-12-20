"""Read-only census. No network, no implicit tariff assignments, no raw exports."""
from collections import Counter,defaultdict
from pathlib import Path
import gzip,json,zipfile,hashlib
from audit_electra_france_residuals import pdc,grid,audit
sha=lambda b:hashlib.sha256(b).hexdigest()
live=Path('live')
ptr=json.loads((live/'current.json').read_bytes())
manifest=(live/'data-manifest.json').read_bytes()
assert sha(manifest)==ptr['manifestSha256']
files=json.loads(manifest)['files']
def read(k):
    b=(live/k).read_bytes()
    assert sha(b)==files[k]
    return json.loads(gzip.decompress(b) if k.endswith('.gz') else b)
national=read('runtime/data/v9/france-static/all.json.gz')
receipt=read('snapshot-inputs/FR/irve-renewal.json')
assert receipt['state']=='accepted' and receipt['allSha256']==files['runtime/data/v9/france-static/all.json.gz']
root='snapshot-inputs/FR/platforms/electra/'
rv=read('snapshot-inputs/FR/irve-source-review.json.gz')['platforms']['electra']
assert rv['manifestSha256']==files[root+'manifest.json']
held={r['offerId'] for r in rv['review']}
offers=defaultdict(list)
for t in read(root+'manifest.json')['tiles']:
    for o in read(root+t['file'])['emspOffers']:
        assert o['provider']=='Electra'
        for code in o['evseIds']:offers[pdc(code)].append(o)
def state(k):
    a=offers.get(k,[])
    return 'outside_review' if any(o['id'] not in held for o in a) else 'review' if a else 'no_tile'
irve=defaultdict(list)
for row in national:
    for g in row[8]:
        for k in g[6]:
            if pdc(k):irve[pdc(k)].append((row[0],k,g[2],g[3]))
z=zipfile.ZipFile('16813384995.zip')
def raw(name):
    path,=[k for k in z.namelist() if k.endswith('/'+name+'.json.gz')]
    return json.loads(gzip.decompress(z.read(path)))
for zz in (z,zipfile.ZipFile('16816595430.zip')):
    assert zz.testzip() is None
    print('FILES',len(zz.namelist()),[Path(k).name for k in zz.namelist() if not Path(k).name.startswith('t_')][:22])
data=raw('source-locations')
sites=data['locations']
old=read(root+'source-locations.json.gz')['locations']
proof=audit(national,sites,raw('residuals')['locations'])
print('RESIDUAL',proof['countsByLocationAndPdc'])
def index(items):
    ix=defaultdict(list)
    for s in items:
        assert s['country']=='FR'
        for e in s['evses']:
            if pdc(e.get('evseId')):ix[pdc(e['evseId'])].append((s,e))
    return ix
ix=index(sites)
prev=index(old)
def fields(items):
    names=defaultdict(set)
    def visit(v,path):
        if isinstance(v,list):
            for x in v:visit(x,path)
        if isinstance(v,dict):
            names[path].update(v)
            for k,x in v.items():
                if isinstance(x,(dict,list)):visit(x,path+'.'+k)
    visit(items,'site')
    return {k:sorted(v) for k,v in names.items()}
def parts(s):
    return [p for t in s['chargeTariffs'] for e in t['elements'] for p in e['priceComponents']]
def fees(s):
    return any(p['type']!='ENERGY' and (p['price'] or 0)>0 for p in parts(s))
def status(k):
    if len({x[0] for x in irve[k]})!=1:return 'national_collision'
    if not ix.get(k):return 'not_observed'
    if len(ix[k])!=1:return 'source_collision'
    s,e=ix[k][0]
    if not s['chargeTariffs']:return 'no_grid_observed'
    if len(s['chargeTariffs'])>1:return 'multiple'
    return 'single_simple' if grid(s) else 'single_complex'
cross=Counter()
bycpo=defaultdict(Counter)
flags=Counter()
for k,h in irve.items():
    category=state(k)+'/'+status(k)
    cross[category]+=1
    if len(ix.get(k,[]))!=1:continue
    s,e=ix[k][0]
    bycpo[(s.get('cpo') or {}).get('name') or '?'][category]+=1
    if state(k)!='no_tile':continue
    flags['exact_raw' if any(x[1]==e['evseId'] for x in h) else 'normalized']+=1
    flags['fees']+=fees(s)
    flags['one_lane']+=len(h)==1
    flags['not_october']+=not prev.get(k)
    flags['available']+=e['status']=='AVAILABLE'
out={'pointer':ptr,'retrieved':receipt['sourceRetrievedAt'],'archive':data['generatedAt'],'cross':cross,'flags':flags,'networks':bycpo}
for name,items in [('oct',old),('dec',sites)]:
    keys=fields(items)
    out[name]=keys
    print('KEYS',name,len(items),sum(len(s['evses']) for s in items),keys)
print('CROSS',len(irve),len(ix),cross)
print('FLAGS',flags)
print('SOURCE',Counter('in_irve' if k in irve else 'outside' for k in ix))
print('COMPONENTS',Counter(p['type'] for s in sites for p in parts(s)))
manual=Counter()
for site in json.loads(Path('data/platforms/electra/verified-app-evse-tariff-map.json').read_bytes())['verifiedLinks']:
    for link in site['mappings']:
        k=pdc(link['evseId'])
        matches=[t for s,e in ix.get(k,[]) if s['id']==site['locationId'] for t in s['chargeTariffs'] if t['chargeTariffId']==link['chargeTariffId']]
        manual[state(k)+'/'+str(len(matches))]+=1
print('EXPLICIT',manual)
out['manual']=manual
for k in ['FRBMPEBMP10486','FRBMPEBMP10487']+['FRALLEGO'+i for i in '9004281 9004282 9004341 9004342 9007021 9007022 9007331 9007332'.split()]:
    s,e=ix[k][0]
    alias=k.replace('FRALLEGO','FREVCE')
    print('PILOT',k,state(k),len(irve[k]),len(irve[alias]),state(alias),s['city'],len(s['chargeTariffs']),fees(s),e['status'])
    if k in ('FRBMPEBMP10486','FRALLEGO9004281'):print('TERMS',k,[(p['type'],p['price']) for p in parts(s)][:14])
assert sum(cross.values())==len(irve)
Path('scope20.json').write_text(json.dumps(out,sort_keys=True))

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
print('EXTRA BASE',ptr,receipt['sourceRetrievedAt'],receipt['runId'],receipt['artifactId'],data['generatedAt'])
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
print('FILES2',[Path(k).name for k in z.namelist() if not Path(k).name.startswith('t_')][22:])
for name in ('quarantined-offers','all'):
    a,=[k for k in z.namelist() if k.endswith('/'+name+'.json.gz')]
    doc=json.loads(gzip.decompress(z.read(a)))
    print('EXTRA',a,type(doc).__name__,list(doc)[:14] if type(doc)==dict else len(doc))
    if type(doc)==dict:
        print('EXTRA LISTS',[(k,len(v),list(v[0])[:25] if v and isinstance(v[0],dict) else []) for k,v in doc.items() if isinstance(v,list)][:8])
    del doc
archived=defaultdict(list)
for k in z.namelist():
    if Path(k).name.startswith('t_') and k.endswith('.json.gz'):
        tile=json.loads(gzip.decompress(z.read(k)))
        for o in tile.get('emspOffers',[]):
            for code in o['evseIds']:archived[pdc(code)].append(o)
loose=Counter()
for k in irve:
    if state(k)!='no_tile':continue
    for o in archived.get(k,[]):
        m=o['metadata']
        loose['compiled_rows']+=1
        loose[m.get('tariffAttributionEvidence') or 'no_attribution_evidence']+=1
pairs=Counter()
for s in sites:
    for e in s['evses']:
        k=pdc(e.get('evseId'))
        if not k or k not in irve or state(k)!='no_tile':continue
        for t in s['chargeTariffs']:
            r=[elem.get('restrictions') or {} for elem in t['elements']]
            if r and all(x.get('minPower') is not None or x.get('maxPower') is not None for x in r):
                pairs['explicit_power_rows']+=1
            if t['chargeTariffId'] in ('9d3380b6-bfef-4f52-a50e-11f72cff552c','6f46ce9f-5f71-4266-a07e-0e07231670d9','deb8f441-4306-4735-9990-3165dbeefffc'):
                pairs['family_tariff_rows']+=1
        if any(t.get('chargeTariffId') and t.get('chargeTariffId') in (e.get('physicalReference'),e.get('id'),e.get('evseId')) for t in s['chargeTariffs']):pairs['token_overlap']+=1
physical=defaultdict(set)
for code,values in ix.items():
    for s,e in values:
        phys=pdc(e.get('physicalReference'))
        if phys and phys!=code and phys in irve and state(phys)=='no_tile':physical[phys].add(code)
print('LINKS',len(archived),loose,pairs,len(physical))
missing=Counter()
for k in irve:
    if state(k)!='no_tile':continue
    missing['archive_compiled' if k in archived else 'archive_not_compiled']+=1
    if len(ix.get(k,[]))==1:
        s,e=ix[k][0]
        prior=prev.get(k,[])
        missing['new_to_oct' if not prior else 'location_stable' if any(o['id']==s['id'] for o,_ in prior) else 'location_changed']+=1
        missing['non_energy_'+status(k)]+=fees(s)
print('EXTRA missing',missing)
print('EXTRA coverage',Counter(state(k) for k in irve))
print('EXTRA archive evidence',Counter(o['metadata'].get('tariffAttributionEvidence') or 'none' for a in archived.values() for o in a))
out.update(archiveMissing=missing,compiledRows=loose,scopeSignals=pairs,physicalCandidates=len(physical))
Path('scope20.json').write_text(json.dumps(out,sort_keys=True))
testsites=[]
for tag,ids in [('BUMP',['FRBMPP790620P']),('CARREFOUR',['FRALLPEVCARSFCAMP','FREVCP000155']),('LECLERC',['FRLE2P2065861108419868068','FRLE2P4956359327496492646'])]:
    rows=[r for r in national if r[0] in ids]
    codes=sorted({k for row in rows for g in row[8] for k in g[6]})
    testsites.append([tag,rows[0][3],rows[0][4],codes])
    print('PROOF',tag,len(codes),Counter(state(k) for k in codes),sum(k in archived for k in codes))
Path('witness.json').write_text(json.dumps(testsites))
def member(filename):
    name,=[x for x in z.namelist() if x.endswith('/'+filename)]
    return z.read(name)
script=member('electra_france_platform_snapshot.mjs')
manualfile=member('verified-app-evse-tariff-map.json')
print('EXTRA PIN',sha(script),sha(manualfile),sha(Path('scripts/electra_france_platform_snapshot.mjs').read_bytes()))
print('EXTRA META',sorted(next(iter(archived.values()))[0]['metadata']))
q=raw('quarantined-offers')
print('EXTRA HELD',q['reason'],len(q['offerIds']),len(q['withheldRows']),Counter(state(pdc(k)) for r in q['withheldRows'] for k in r['offer']['evseIds']))
saved,=[k for k in z.namelist() if k.endswith('/all.json.gz')]
original={pdc(k) for row in json.loads(gzip.decompress(z.read(saved))) for g in row[8] for k in g[6]}
stats=Counter()
for k in irve:
    if state(k)!='no_tile':continue
    if k in archived:
        stats['overlay/'+status(k)]+=1
        stats['overlay/unique' if len(archived[k])==1 else 'overlay/multiple_rows']+=1
    if k in ix and k not in original:stats['archive_irve_missing']+=1
    if k in ix and k in original and k not in archived:stats['archive_irve_present_no_offer']+=1
    if k in physical:
        stats['physical/unique_alternative' if len(physical[k])==1 else 'physical/multiple']+=1
    if k not in ix and k in physical:stats['physical/no_primary']+=1
print('EXTRA JOIN',stats)
print('EXTRA PILOTS',[(k,k in original,len(archived.get(k,[]))) for k in ['FRBMPEBMP10486','FRBMPEBMP10487','FRALLEGO9004281','FREVCE9004281']])
manual2=Counter()
byid={s['id']:s for s in sites}
for site in json.loads(manualfile)['verifiedLinks']:
    loc=byid.get(site['locationId'])
    for link in site['mappings']:
        k=pdc(link['evseId'])
        manual2['no_location' if not loc else 'no_evse' if k not in {pdc(e['evseId']) for e in loc['evses']} else 'no_tariff_id' if link['chargeTariffId'] not in {t['chargeTariffId'] for t in loc['chargeTariffs']} else 'match']+=1
print('EXTRA PROOFS',manual2)
print('EXTRA FAMILY',sum(1 for s in sites for t in s['chargeTariffs'] if t['chargeTariffId'] in ('9d3380b6-bfef-4f52-a50e-11f72cff552c','6f46ce9f-5f71-4266-a07e-0e07231670d9','deb8f441-4306-4735-9990-3165dbeefffc')))
for name,table in [('oct',prev),('dec',ix)]:
    sig=Counter()
    for c in ('FRBMPEBMP10486','FRBMPEBMP10487'):
        for s,e in table.get(c,[]):
            sig['evses']+=1
            sig['exact_physical']+=pdc(e['physicalReference'])==c
            sig['single_32']+=grid(s) and parts(s)[0]['price']==.32
    print('EXTRA BUMP',name,sig)
for s in sites:
    if s['id']=='069cc584-3292-4939-88c3-9a763107f809':
        print('EXTRA FEE',[[[(e.get('restrictions') or {}).get('minDuration'),(e.get('restrictions') or {}).get('maxDuration'),[(p['type'],p['price']) for p in e['priceComponents']]] for e in t['elements']] for t in s['chargeTariffs']])
out.update(join=stats,explicitChecks=manual2,archiveScript=sha(script),archiveManual=sha(manualfile))
Path('scope20.json').write_text(json.dumps(out,sort_keys=True))
import re
def projection(b):
    q=re.search(rb'query Rich.*?\x60',b,re.S)
    return b' '.join(q[0].split()) if q else b''
arch_query=projection(script)
print('EXTRA QUERY',bool(arch_query),arch_query==projection(Path('scripts/electra_france_platform_snapshot.mjs').read_bytes()),b'locations.push(x)' in script)
def observed_class(k):
    if k in archived:return 'compiled'
    if k not in ix:return 'not_observed'
    if k not in original:return 'missing_old_irve'
    return 'uncompiled'
flow=Counter(observed_class(k) for k in irve if state(k)=='no_tile')
print('EXTRA FLOW',flow)
print('EXTRA POWER',Counter(name for s in sites for t in s['chargeTariffs'] for e in t['elements'] for name in ['minPower','maxPower'] if (e.get('restrictions') or {}).get(name) is not None))
print('EXTRA PRICE',Counter('positive' if len(parts(s)) and any(p['type']=='ENERGY' and (p['price'] or 0)>0 for p in parts(s)) else 'energy_zero_or_missing' for s in sites))
for k in ('FRBMPEBMP10486','FRBMPEBMP10487','FRALLEGO9004281','FREVCE9004281'):
    print('EXTRA LOC',k,len(prev.get(k,[])),len(ix.get(k,[])),len(physical.get(k,[])),len(archived.get(k,[])))
out.update(flow=flow,sameQuery=bool(arch_query and arch_query==projection(Path('scripts/electra_france_platform_snapshot.mjs').read_bytes())))
Path('scope20.json').write_text(json.dumps(out,sort_keys=True))

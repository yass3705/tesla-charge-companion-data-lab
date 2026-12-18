"""Offline candidate. Keep October if December evidence is not conclusive."""
import collections
import gzip
import json
import math
import re
import zipfile
from pathlib import Path

root = Path('data/snapshot-inputs/FR/platforms/electra')
report = Path('report')
report.mkdir(exist_ok=True)
archive = zipfile.ZipFile('source.zip')
assert archive.testzip() is None

def key(value):
    return re.sub(r'[.*\s-]', '', str(value or '').upper())

def load(file):
    return json.load(gzip.open(file))

def distance(a, b):
    lat, lon = map(math.radians, a)
    y, x = map(math.radians, b)
    return 12742000 * math.asin(math.sqrt(math.sin((lat-y)/2)**2 +
        math.cos(lat)*math.cos(y)*math.sin((lon-x)/2)**2))

def index(offers):
    mapping = collections.defaultdict(list)
    for offer in offers:
        assert offer['provider']=='Electra'
        for code in set(map(key,offer['evseIds'])):
            mapping[code].append(offer)
    return mapping

december = []
locations = []
residuals = {}
for name in archive.namelist():
    blob = archive.read(name)
    if blob.startswith(b'\x1f\x8b'):
        blob = gzip.decompress(blob)
    try:
        obj = json.loads(blob)
    except ValueError:
        continue
    if not isinstance(obj,dict):
        continue
    december.extend(obj.get('emspOffers',[]))
    for site in obj.get('locations',[]):
        if 'chargeTariffs' in site:
            locations.append(site)
        elif 'reason' in site:
            residuals[site['electraLocationId']] = site['reason']
assert len(december)==107272 and len(locations)==42489
source = collections.defaultdict(list)
for site in locations:
    for evse in site['evses']:
        source[key(evse.get('evseId'))].append((site,evse))
irve = collections.defaultdict(dict)
for row in load('data/runtime/data/v9/france-static/all.json.gz'):
    for config in row[8]:
        for code in config[6] or []:
            irve[key(code)][(row[0],code)]=row
manifest=json.loads((root/'manifest.json').read_text())
october=[o for tile in manifest['tiles'] for o in load(root/tile['file'])['emspOffers']]
old,new=index(october),index(december)
counts=collections.Counter()
pairs=[]
selected=[]
def classify(code):
    if code not in irve:
        return 'absent_irve'
    if len(irve[code])!=1 or len(new[code])!=1 or len(source[code])>1 or len(old.get(code,[]))>1:
        return 'ambigu'
    if not source[code]:
        return 'sans_reference_brute_unique'
    site,evse=source[code][0]
    offer=new[code][0]
    meta=offer['metadata']
    row=next(iter(irve[code].values()))
    if site['country']!='FR' or offer['countries']!=['FR'] or meta.get('electraLocationId')!=site['id']:
        return 'identite_incompatible'
    if meta.get('identityMode')!='exact_national_irve_evse' or len(offer['evseIds'])!=1:
        return 'portee_a_verifier'
    if old.get(code) and old[code][0]['metadata'].get('electraLocationId')!=site['id']:
        return 'changement_site'
    if old.get(code) and old[code][0]['pricing']==offer['pricing']:
        return 'exact_prix_identique'
    gps=site['coordinates']
    if distance(row[3:5],(gps['latitude'],gps['longitude']))>10:
        return 'exact_distance'
    if key(row[5]) not in {key(site[k].get('name')) for k in ['operator','cpo'] if site.get(k)}:
        return 'exact_operateur'
    if len(site['chargeTariffs'])!=1 or len(site['connectorTypes'])!=1:
        return 'exact_portee_multiple'
    configs=[c for c in row[8] if code in map(key,c[6])]
    if len(configs)!=1 or len(site['evses'])!=1 or evse.get('status')!='AVAILABLE':
        return 'exact_configuration'
    cfg=configs[0]
    if not site['maxPower'] or round(site['maxPower']/1000,1)!=round(cfg[3],1):
        return 'exact_puissance'
    plug={'type2':'Type 2','combo-ccs-eu':'CCS'}.get(site['connectorTypes'][0])
    if not plug or plug not in cfg[1] or cfg[2]!=('AC' if plug=='Type 2' else 'DC'):
        return 'exact_prise'
    tariff=site['chargeTariffs'][0]
    rules=offer['pricing'].get('rules',[])
    if len(rules)!=1 or rules[0].get('scope')!='allDay' or tariff.get('currency')!='EUR':
        return 'exact_regle'
    price=rules[0].get('pricePerKwh')
    if not price or price<=0 or price!=tariff.get('currentPricePerKwh') or len(tariff.get('elements',[]))!=1:
        return 'exact_montant'
    element=tariff['elements'][0]
    if element['priceComponents']!=[{'type':'ENERGY','price':price}] or any(element.get('restrictions',{}).values()):
        return 'exact_restriction'
    selected.append(offer)
    return 'remplacement_simule' if code in old else 'ajout_simule'

for code in new:
    counts[classify(code)]+=1
for suffix in ['9004281','9004282','9004341','9004342','9007021','9007022','9007331','9007332']:
    a,b='FRALLEGO'+suffix,'FREVCE'+suffix
    x,y=[next(iter(irve[c].values())) for c in (a,b)]
    assert len(source[a])==1 and not source[b] and len(irve[a])==len(irve[b])==1
    site,evse=source[a][0]
    gps=site['coordinates']
    def types(row,code):
        return [cfg[1] for cfg in row[8] if code in map(key,cfg[6])]
    pairs.append(dict(pdc=[a,b],stations=[x[0],y[0]],operateurs=[x[5],y[5],site['operator']['name']],
        pays=site['country'],rue_commune=all('LEBORGNE' in key(v) for v in [x[2],y[2],site['address']]),
        distances_m=[round(distance(r[3:5],(gps['latitude'],gps['longitude'])),1) for r in (x,y)],
        configurations=[types(x,a),types(y,b)],ref_physique_compatible=key(evse['physicalReference'])==a,
        statut=evse.get('status'),types_site=site['connectorTypes'],puissance_max_site_W=site['maxPower'],
        evse_fournisseur=[len(source[a]),len(source[b])],tarifs_site=len(site['chargeTariffs']),motif=residuals.get(site['id']),
        offres=[len(new.get(c,[])) for c in (a,b)],alias_valide=False))
summary=dict(references=len(new),classes=dict(counts),octobre_absent_decembre=len(set(old)-set(new)),
             carrefour=pairs)
print('SUMMARY',counts,pairs[0],summary['octobre_absent_decembre'])
assert len(pairs)==8 and all(p['offres']==[0,0] and p['ref_physique_compatible'] and p['rue_commune'] and p['motif']=='tariff_attribution_missing_evse_evidence' for p in pairs)
summary.update(archive=16813384995,sha_pages='97fefac2234a3e908f0094d3c26166390aa05104',offres_decembre=len(december),offres_octobre=len(october),retenues=len(selected),intersection_irve=len(new.keys() & irve.keys()),references_octobre=len(old))
print('DETAIL',[(p['pdc'][0],p['configurations'],p['statut']) for p in pairs])
(report/'qualification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
replace={key(o['evseIds'][0]) for o in selected}
candidate=[o for o in october if not any(key(c) in replace for c in o['evseIds'])]
candidate.extend(selected)
assert set(old)<=set(index(candidate))
with gzip.open(root/'simulation.json.gz','wt') as out:
    json.dump({'country':'FR','emspOffers':candidate},out)
manifest['tiles']=[dict(file='simulation.json.gz',minLat=-90,maxLat=90,minLon=-180,maxLon=180)]
(root/'manifest.json').write_text(json.dumps(manifest))

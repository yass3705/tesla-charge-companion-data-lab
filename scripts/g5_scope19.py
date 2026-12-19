"""Historical connector evidence only. Never contacts providers or writes runtime data."""
import collections,gzip,hashlib,json,math,re,sys
from pathlib import Path
from audit_electra_france_residuals import pdc as norm

def read(p):
    return json.loads(gzip.decompress(p.read_bytes()) if p.suffix=='.gz' else p.read_bytes())
def same_price(c,o):
    rules=o['pricing']['rules']
    if len(rules)!=1:return False
    r=rules[0]
    price=r.get('pricePerKwh')
    if not (type(price) in (int,float) and 0<price and r.get('scope')=='allDay' and r.get('billing')=='kwh' and r.get('currency')=='EUR'):return False
    if any(r.get(k) for k in ['connectionFee','idlePerMinute','afterMinutesRate','chargePerMinute','ocpiDurationBands','days']):return False
    detail=c.get('complexPricingDetail') or {}
    restrictions=detail.get('restrictions') or []
    if c.get('isChargingFree') is not False or detail.get('currency')!='EUR' or len(restrictions)!=1:return False
    part=restrictions[0]
    if any(v for k,v in part.items() if k!='priceComponents'):return False
    components={p['__typename']:p['formattedValue'] for p in c['priceComponents']}
    energy=components.get('ConsumptionRate','')
    if len(components)!=len(c['priceComponents']) or not re.fullmatch(r'Consumption rate: €[0-9]+\.[0-9]+ kWh',energy):return False
    if float(energy.split('€')[1].split()[0])!=price:return False
    if part['priceComponents']!=[{'__typename':'ConsumptionRate','formattedValue':energy}]:return False
    allowed={'TimeRate':'Time rate: €0.00/min','ParkingTimeRate':'Time rate: €0.00/min','VAT':'VAT rate: 0%','ConnectionFee':'Connection fee: €0.00'}
    return all(k=='ConsumptionRate' or (k in allowed and allowed[k]==v) for k,v in components.items())
def national(path):
    rows=read(path);index=collections.defaultdict(list)
    for r in rows:
        for g in r[8]:
            for code in g[6] or []:index[norm(code)].append((r,g))
    return index
def clean(s):return ' '.join(s.upper().split())
def reason(o,r,old,new,cache,maps,aliases):
    m=o['metadata']
    if r['reason']!='relocated_unique':return r['reason']
    if len(r['evseIds'])!=1 or len(o['evseIds'])!=1:return 'group'
    code=r['evseIds'][0]
    if not code.startswith('FR') or len(old[code])!=1 or len(new[code])!=1:return 'collision'
    (a,_),=old[code];(b,g),=new[code]
    if a[1:9]!=b[1:9] or a[10:]!=b[10:] or not a[2] or not a[5]:return 'site_profile_change'
    if not (a[0]!=b[0] and a[0][:5]==b[0][:5]==code[:5] and a[0].startswith('FR') and a[0][5]=='P' and b[0][5]=='P'):return 'operator_prefix'
    if (m.get('verified') is not True or o.get('verifiedScope',m.get('verifiedScope'))!='exact_evse' or o['countries']!=['FR'] or o['currency']!='EUR'):return 'scope'
    if o['provider']=='Electra':
        if (m.get('electraLocationId'),code) not in aliases:return 'no_explicit_app_link'
        return 'manual_recheck'
    if o['provider']!='Electroverse' or m.get('identityMode')!='exact_unique_national_irve_pdc' or norm(m.get('physicalReference'))!=code:return 'not_exact'
    if len(cache.get(code,[]))!=1:return 'source_collision_or_missing'
    sid,x,e=cache[code][0]
    if str(m.get('electroverseLocationPk'))!=sid or e['pk']!=m.get('electroverseEvsePk') or x['tariffHash']!=m.get('tariffHash'):return 'source_changed'
    if len(maps[sid])!=1:return 'mapping'
    z=maps[sid][0]
    if not (z['irveStationId']==x['irveStationId'] and code in x['irvePdcIds'] and code in z['irvePdcIds'] and z['confidence']=='high' and z['evidence']['distanceM']<=10):return 'mapping'
    if clean(z['irve']['operator'])!=clean(a[5]) or clean(z['irve']['address'])!=clean(a[2]):return 'cpo_address'
    ev=z['electroverse']
    if not ev.get('operatorId') or not a[5].endswith('FR*'+code[2:5]):return 'operator_unverified'
    if 111320*math.hypot(ev['lat']-b[3],(ev['lon']-b[4])*math.cos(math.radians(b[3])))>10:return 'gps'
    if z['electroverse']['status']!='AVAILABLE':return 'status_unconfirmed'
    if len(e['connectors'])!=1 or m.get('connectorCount')!=1:return 'multiple'
    c=e['connectors'][0]
    if m.get('connectorPks')!=[c['pk']] or c['kilowatts']!=g[3]:return 'power'
    if (c['standard']['name'],g[2]) not in [('IEC_62196_T2','AC'),('IEC_62196_T2_COMBO','DC')]:return 'type'
    if ('Type 2' if g[2]=='AC' else 'CCS') not in g[1]:return 'type'
    if not same_price(c,o):return 'price'
    return 'exact'
def audit(live,previous):
    root=live/'snapshot-inputs/FR'
    old=national(previous);new=national(live/'runtime/data/v9/france-static/all.json.gz')
    lab=Path('data/electroverse')
    cache=collections.defaultdict(list);maps=collections.defaultdict(list)
    for z in read(lab/'irve_location_mapping.json')['mappings']:maps[z['electroverseLocationPk']].append(z)
    for file in sorted((lab/'tariff_cache').glob('shard-*.json')):
        for sid,x in read(file)['stations'].items():
            for e in x['tariff']['evses']:cache[norm(e['physicalReference'])].append((sid,x,e))
    aliases={(s['locationId'],norm(e['evseId'])) for s in read(Path('data/platforms/electra/verified-app-evse-tariff-map.json'))['verifiedLinks'] for e in s['mappings']}
    report=read(root/'irve-source-review.json.gz')
    result={}
    for name,platform in report['platforms'].items():
        multiplicity=collections.Counter(x['offerId'] for x in platform['review'])
        seen=collections.Counter()
        held={x['offerId']:x for x in platform['review']}
        counts=collections.Counter();rows=[];owners=collections.Counter()
        folder=root/'platforms'/name
        for tile in read(folder/'manifest.json')['tiles']:
            path=folder/tile['file']
            assert hashlib.sha256(path.read_bytes()).hexdigest()==tile['sha256']
            for o in read(path)['emspOffers']:
                owners.update(norm(i) for i in o['evseIds'])
                if o['id'] not in held:continue
                r=held[o['id']]
                seen[o['id']]+=1
                why='duplicate_offer' if multiplicity[o['id']]!=1 else reason(o,r,old,new,cache,maps,aliases)
                counts[why]+=1
                if why=='exact':rows.append([r['evseIds'][0],o['id'],r['previousStationIds'][0],r['currentStationIds'][0]])
        good=[x for x in rows if owners[x[0]]==1]
        print(name,counts,len(good),collections.Counter(new[x[0]][0][0][5] for x in good).most_common(6))
        assert multiplicity==seen
        result[name]=dict(counts=counts,moves=sorted(good))
        for code in ['FRBMPEBMP10486','FRBMPEBMP10487']:
            print('BUMP',name,code,'tile',owners[code],'ev-cache',len(cache.get(code,[])))
    for suffix in ['9004281','9004282','9004341','9004342','9007021','9007022','9007331','9007332']:
        for sid,x,e in cache.get('FRALLEGO'+suffix,[]):print('CAR',suffix,sid,x['irveStationId'],e['pk'],[(c['pk'],c['kilowatts'],c['priceComponents'][0]['formattedValue']) for c in e['connectors']])
    if Path('source.zip').exists():
        import zipfile
        with zipfile.ZipFile('source.zip') as z:
            file,=[p for p in z.namelist() if p.endswith('/source-locations.json.gz')]
            locations=json.loads(gzip.decompress(z.read(file)))['locations']
            links=collections.Counter()
            for s in locations:
                if s.get('country')!='FR':continue
                for e in s['evses']:
                    links.update(e.keys())
                for t in s['chargeTariffs']:links.update('grid.'+key for key in t)
            print('ELECTRA_FIELDS',links)
            app,=[p for p in z.namelist() if p.endswith('/verified-app-evse-tariff-map.json')]
            links=json.loads(z.read(app))['verifiedLinks']
            mapped={(s['locationId'],norm(e['evseId'])) for s in links for e in s['mappings']}
            print('APP_LINKS',len(mapped),len(mapped-aliases),len(aliases-mapped))
            for loc,code in sorted(mapped):
                if code.startswith(('FRBMPEBMP1048','FRALLEGO900','FREVCE900')):print('APP_WITNESS',code)
            quarantine,=[p for p in z.namelist() if p.endswith('/quarantined-offers.json.gz')]
            q=json.loads(gzip.decompress(z.read(quarantine)))
            print('QUARANTINE',list(q)[:10] if isinstance(q,dict) else len(q),str(q)[:170])
            print('CATALOGUES',sorted(set(Path(p).name for p in z.namelist() if '/t_' not in p))[:25])
    return result
if __name__=='__main__':
    Path(sys.argv[3]).write_text(json.dumps(audit(Path(sys.argv[1]),Path(sys.argv[2])),sort_keys=True,indent=2))

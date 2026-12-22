from audit_electra_france_residuals import audit,pdc
from pathlib import Path
import json,gzip,zipfile,hashlib,collections,math
z=zipfile.ZipFile('source.zip')
assert z.testzip() is None
def raw(name):
    f,=[p for p in z.namelist() if p.endswith('/'+name+'.json.gz')]
    return json.loads(gzip.decompress(z.read(f)))['locations']
def sha(b):return hashlib.sha256(b).hexdigest()
body=Path('live/data-manifest.json').read_bytes()
assert sha(body)=='3190fe2244a39979253298c2678c1194c712eb1f4e3629c9a60f43c9a59c6493'
def read(name):
    b=Path('live',name).read_bytes()
    assert sha(b)==json.loads(body)['files'][name]
    return json.loads(gzip.decompress(b) if name.endswith('.gz') else b)
national=read('runtime/data/v9/france-static/all.json.gz')
sites=raw('source-locations')
report=audit(national,sites,raw('residuals'))
print('RESIDUAL',report['countsByLocationAndPdc'])
loc={s['id']:s for s in sites}
rows={r[0]:r for r in national}
review=read('snapshot-inputs/FR/irve-source-review.json.gz')
platforms={}; electra_offer_by_id={}; electra_tile_ids=collections.defaultdict(set)
for k in ['electra','electroverse']:
    held={r['offerId'] for r in review['platforms'][k]['review']}
    prefix='snapshot-inputs/FR/platforms/'+k+'/'
    manifest=read(prefix+'manifest.json')
    idx=collections.defaultdict(set)
    for tile in manifest['tiles']:
        for o in read(prefix+tile['file'])['emspOffers']:
            for code in o['evseIds']:
                idx[pdc(code)].add('held' if o['id'] in held else 'admitted')
                if k=='electra':electra_tile_ids[pdc(code)].add(o['id'])
            if k=='electra':electra_offer_by_id[o['id']]=o
    platforms[k]=idx
    print('CHANNEL',k,manifest.get('generatedAt'),len(idx))
counts=collections.Counter()
signals=collections.Counter()
out=[]
for c in report['candidates']:
    s=loc[c['electraLocationId']]
    r=rows[c['station']]
    code=c['pdc']
    e,=[e for e in s['evses'] if pdc(e['evseId'])==code]
    cfg=[g for g in r[8] if code in map(pdc,g[6])]
    gps=s['coordinates']
    d=111320*math.hypot(gps['latitude']-r[3],(gps['longitude']-r[4])*math.cos(math.radians(r[3])))
    op=any(pdc(r[5]) and pdc(r[5])==pdc((s.get(k) or {}).get('name')) for k in ('operator','cpo'))
    power=len(cfg)==1 and s.get('maxPower')==cfg[0][3]*1000
    types=len(cfg)==1 and s.get('connectorTypes')==({'AC':['type2'],'DC':['combo-ccs-eu']}.get(cfg[0][2])) and ('Type 2' if cfg[0][2]=='AC' else 'CCS') in cfg[0][1]
    checks={'operator':op,'gps10':d<=10,'unique_config':len(cfg)==1,'power_site':power,'type_site':types,'status_available':e.get('status')=='AVAILABLE','physical':pdc(e.get('physicalReference'))==code,'explicit_link':bool(e.get('tariffId') or e.get('tariffIds') or e.get('connectors'))}
    signals.update(k for k,v in checks.items() if v)
    reason=next((k for k,v in checks.items() if not v),'review')
    state=sorted(platforms['electra'][code])
    counts[('served' if 'admitted' in state else 'held' if state else reason)]+=1
    if code in ['FRBMPEBMP10486','FRBMPEBMP10487']:
        print('BUMP',code,checks,round(d,1),s.get('address'),s.get('operator'),s.get('cpo'),list(e),list(s),list(s['chargeTariffs'][0]),state,sorted(platforms['electroverse'][code]),s['chargeTariffs'][0]['elements'][0]['priceComponents'][0]['price']==.32)
    out.append(dict(id=code,checks=checks,distance=round(d,1),electra=state,electroverse=sorted(platforms['electroverse'][code])))
print('CLASS',counts,signals)
Path('proof19.json').write_text(json.dumps(dict(counts=counts,signals=signals,rows=out)))

from audit_electra_france_residuals import grid
irve=collections.defaultdict(set)
archive=collections.defaultdict(list)
for r in national:
    for g in r[8] or []:
        if len(g)>6 and isinstance(g[6],list):
            for value in g[6]:
                if pdc(value):irve[pdc(value)].add(r[0])
for s in sites:
    if s.get('country')=='FR':
        for e in s.get('evses',[]):
            if pdc(e.get('evseId')):archive[pdc(e['evseId'])].append(s)
ev_archive=collections.defaultdict(list)
ez=zipfile.ZipFile('ev.zip')
for name in ez.namelist():
    if '/tariff_cache/shard-' not in name or not name.endswith('.json'):continue
    for loc_id,entry in json.loads(ez.read(name))['stations'].items():
        for evse in (entry.get('tariff') or {}).get('evses') or []:
            key=pdc(evse.get('physicalReference'))
            if key:
                ev_archive[key].append((loc_id,evse.get('pk'),entry.get('fetchedAt'),bool(evse.get('connectors'))))
def classify(code,k):
    states=platforms[k].get(code,set())
    if len(irve[code])!=1 or len(states)>1:return 'collision_or_mixed'
    if states:return next(iter(states))
    if k=='electroverse':
        records=ev_archive.get(code,[])
        if not records:return 'no_exact_id_in_partial_archive'
        if len(records)!=1:return 'multiple_exact_raw_occurrences'
        return 'historical_raw_has_connectors_needs_current_proof' if records[0][3] else 'historical_raw_without_connectors'
    matches=archive.get(code,[])
    if not matches:return 'no_exact_archive_id'
    if len(matches)>1:return 'multiple_archive_rows'
    s=matches[0]
    if not s.get('chargeTariffs'):return 'no_grid_in_record'
    return 'simple_site_only' if grid(s) else 'other_grid_unqualified'
census={}
for k in platforms:
    census[k]=collections.Counter(classify(c,k) for c in irve)
    print('CENSUS',k,len(irve),census[k])
for ref in ('9004281','9004282','9004341','9004342','9007021','9007022','9007331','9007332'):
    print('CARREFOUR',ref,[(c,len(irve.get(c,[])),[len(s.get('chargeTariffs') or []) for s in archive.get(c,[])]) for c in set(irve)|set(archive) if c.endswith(ref) and c.startswith(('FRALLEGO','FREVCE'))])
for code in ['FRBMPEBMP10486','FRBMPEBMP10487']:
    s,=archive[code]
    print('TYPE',code,s.get('connectorTypes'),s.get('maxPower'),[g[1:4] for g in rows[next(iter(irve[code]))][8]])
Path('proof19.json').write_text(json.dumps(dict(counts=counts,signals=signals,rows=out,census=census)))

bench={'Carrefour': {'FRALLEGO'+i for i in ('9004281','9004282','9004341','9004342','9007021','9007022','9007331','9007332')} | {'FREVCE'+i for i in ('9004281','9004282','9004341','9004342','9007021','9007022','9007331','9007332')},
       'Bump': {'FRBMPEBMP10486','FRBMPEBMP10487'},
       'Leclerc': {pdc(v) for station in ('FRLE2P2065861108419868068','FRLE2P4956359327496492646') for g in rows[station][8] for v in g[6]}}
assert len(bench['Leclerc'])==26
cases={site:{channel:dict(collections.Counter(classify(c,channel) for c in ids if c in irve)) for channel in platforms} for site,ids in bench.items()}
print('BENCHMARKS',json.dumps(cases,sort_keys=True))
assert cases['Leclerc']=={'electra':{'admitted':26},'electroverse':{'admitted':26}}
Path('proof19.json').write_text(json.dumps(dict(revision='52ee8176af72078e61408f775905ac4003d36560',counts=counts,signals=signals,rows=out,census=census,benchmarks=cases),sort_keys=True))

# Diagnostic only: replay the historical compiler's singleton-grid branch;
# its technical reading is not a provider contract or a freshness assertion.
bump_ids=sorted(bench['Bump'])
bs=archive[bump_ids[0]][0]
assert bs is archive[bump_ids[1]][0] and all(len(archive[c])==1 for c in bump_ids)
assert bs['country']=='FR' and bs['cpo']['name']==bs['operator']['name']=='Bump'
assert grid(bs)
tariff,=bs['chargeTariffs']
price=tariff['elements'][0]['priceComponents'][0]['price']
assert price==.32 and all(len(irve[c])==1 and 'FRBMPP790620P' in irve[c] for c in bump_ids)
assert all(any(pdc(e.get('evseId'))==c for e in bs['evses']) for c in bump_ids)
assert all(not any(e.get(k) for k in ('tariffId','tariffIds','connectors')) for e in bs['evses'])
assert set(bs['connectorTypes'])=={'schuko','type2'}
bump_scope={'location':bs['id'],'historicalReceipt':16813384995,'matchingPdcIds':bump_ids,
            'rawEvseCount':len(bs['evses']),'locationConnectorTypes':bs['connectorTypes'],'tariffId':tariff['chargeTariffId'],
            'historicalSingleGridEurKwh':price,'perEvseProviderLinks':False,'currentApplicabilityProved':False,
            'disposition':'historical_join_model_passes_site_grid_not_current_evse_proof'}
p=Path('proof19.json')
doc=json.loads(p.read_bytes())
doc['bumpScope']=bump_scope
p.write_text(json.dumps(doc,sort_keys=True))
print('BUMP_SCOPE',json.dumps(bump_scope,sort_keys=True))

# All 1,764 (or current recensus count) site-only simple grids, not the
# narrower former residual cohort. One row per absent exact PDC code.
def group_reason(s, r, keys):
    raw_ids=[pdc(e.get('evseId')) for e in s.get('evses') or []]
    if not raw_ids or not all(raw_ids) or len(raw_ids)!=len(set(raw_ids)) or set(raw_ids)!=keys:
        return 'evse_inventory_not_bijective'
    if any(len(archive[k])!=1 or irve[k]!={r[0]} for k in keys):
        return 'collision_between_locations'
    if not any(pdc(r[5])==pdc((s.get(x) or {}).get('name')) and pdc(r[5]) for x in ('operator','cpo')):
        return 'operator_conflict'
    gps=s.get('coordinates') or {}
    if not all(isinstance(gps.get(k),(float,int)) for k in ('latitude','longitude')):
        return 'no_coordinates'
    d=111320*math.hypot(gps['latitude']-r[3],(gps['longitude']-r[4])*math.cos(math.radians(r[3])))
    if d>10:return 'coordinate_conflict'
    profiles={(g[2],g[3],g[1]) for g in r[8] if any(pdc(v) in keys for v in g[6])}
    if len(profiles)!=1:return 'multiple_irve_profiles'
    kind,kw,label=next(iter(profiles))
    expect={'AC':('type2','Type 2'),'DC':('combo-ccs-eu','CCS')}.get(kind)
    if not expect or s.get('connectorTypes')!=[expect[0]] or expect[1] not in label:
        return 'location_type_not_homogeneous'
    if s.get('maxPower')!=kw*1000:return 'power_conflict'
    if any(pdc(e.get('physicalReference'))!=pdc(e.get('evseId')) for e in s['evses']):
        return 'unproven_physical_reference'
    return 'historical_bijective_site_group'

by_group=collections.Counter(); good=[]
for code in sorted(irve):
    if classify(code,'electra')!='simple_site_only':continue
    s,=archive[code]
    station,=irve[code]
    r=rows[station]
    keys={pdc(v) for g in r[8] for v in g[6] if pdc(v)}
    reason=group_reason(s,r,keys)
    by_group[reason]+=1
    if reason=='historical_bijective_site_group':
        good.append({'station':station,'location':s['id'],'pdc':code,'tariffId':s['chargeTariffs'][0]['chargeTariffId'],'recordDate':'2026-12-14','rankableNow':False,'scope':'historical location only'})
assert sum(by_group.values())==census['electra'].get('simple_site_only',0)
doc=json.loads(Path('proof19.json').read_bytes())
doc['electraGroupProof']={'counts':by_group,'qualifiedForHistoricalSiteOnly':good,'publicationAllowed':False}
Path('proof19.json').write_text(json.dumps(doc,sort_keys=True))
print('GROUP_SCREEN',dict(by_group),'historical sites',len({x['station'] for x in good}))

# Diagnostic alternatives only: never generate a tariff association.
# Dot/spacing separators are separate from discarded punctuation/truncation.
def separator_key(x):
    v=unicodedata.normalize("NFKC", x or "").upper()
    return re.sub(r"[ .*-]", "", v) if re.fullmatch(r"[A-Z0-9 .*-]+",v) else ""
import re,unicodedata
strict_variants=collections.defaultdict(list);physical_only=collections.defaultdict(list);prefixes=collections.defaultdict(set)
for s in sites:
    if s.get('country')!='FR': continue
    for e in s.get('evses') or []:
        code=pdc(e.get('evseId'))
        sep=separator_key(e.get('evseId'))
        phys=pdc(e.get('physicalReference'))
        if sep and not code:strict_variants[sep].append(s['id'])
        if phys and phys!=code:physical_only[phys].append((s['id'],code))
        if code:
            for n in (1,2):
                if len(code)-n>=10:prefixes[code[:-n]].add(code)
variant=collections.Counter()
for code in irve:
    if classify(code,'electra')!='no_exact_archive_id':continue
    alias=code in bench['Carrefour'] and code.startswith('FREVCE')
    if alias: category='reviewed_carrefour_alias_without_exclusive_price_grid'
    elif code in strict_variants:category='separator_only_candidate'
    elif code in physical_only:category='different_provider_evse_id_physical_ref_candidate'
    else:
        matches=set()
        for n in (1,2):
            matches.update(s['id'] for s in archive.get(code[:-n],[])) if len(code)-n>=10 else None
        longer=prefixes.get(code,set())
        if matches or longer:category='truncation_candidate_requires_exact_proof'
        else:category='no_tested_identity_candidate_in_archive'
    variant[category]+=1
assert sum(variant.values())==census['electra'].get('no_exact_archive_id',0)
doc=json.loads(Path('proof19.json').read_bytes())
doc['electraAlternateDiagnostic']={'counts':variant,'tariffAssociationsAdded':0}
Path('proof19.json').write_text(json.dumps(doc,sort_keys=True))
print('ALTERNATE_SCREEN',dict(variant))

# Structural verification for alternative physical refs; never manufacture EVSE identity.
ledger=json.loads(Path('verified-electra.json').read_text())
verified={(entry['locationId'],pdc(link['evseId'])):(entry,link) for entry in ledger['verifiedLinks'] for link in entry['mappings']}
alt_reasons=collections.Counter(); alt_cases=[]
for code in sorted(irve):
    if classify(code,'electra')!='no_exact_archive_id' or code not in physical_only:continue
    records=physical_only[code]
    station=next(iter(irve[code]))
    row=rows[station]
    locid,provider_code=records[0]
    site=loc[locid]
    group=[g for g in row[8] if code in {pdc(v) for v in g[6]}]
    coords=site.get('coordinates') or {}
    d=111320*math.hypot(coords['latitude']-row[3],(coords['longitude']-row[4])*math.cos(math.radians(row[3]))) if all(type(coords.get(k)) in (int,float) for k in ('latitude','longitude')) else math.inf
    owner=any(pdc(row[5]) and pdc(row[5])==pdc((site.get(k) or {}).get('name')) for k in ('operator','cpo'))
    peers={pdc(e.get('evseId')) for e in site['evses']}
    peer_anchor=any(k and k!=provider_code and set(irve[k])=={station} and len(archive[k])==1 for k in peers.intersection(irve))
    types=({'AC':['type2'],'DC':['combo-ccs-eu']}.get(group[0][2]) if len(group)==1 else None)
    matched=next((e for e in site['evses'] if pdc(e.get('evseId'))==provider_code and pdc(e.get('physicalReference'))==code),{})
    if len(records)!=1: reason='ambiguous_raw_physical_reference'
    elif provider_code and provider_code in irve and irve[provider_code]!={station}:reason='conflicting_published_evse_id'
    elif not owner or d>10:reason='operator_or_location_disagrees'
    elif not peer_anchor:reason='no_independent_exact_site_anchor'
    elif not types or site.get('maxPower')!=group[0][3]*1000 or types!=site.get('connectorTypes'):reason='type_power_or_connector_group_not_proven'
    else:
        scope=matched.get('tariffId') or matched.get('tariffIds') or (verified.get((locid,provider_code)) or [None,None])[1]
        reason='requires_tariff_and_channel_validation' if scope else 'no_scoped_tariff_in_approved_evidence'
    alt_reasons[reason]+=1
    alt_cases.append({'pdc':code,'station':station,'providerId':provider_code,'sourceLocation':locid,'classification':reason})
doc=json.loads(Path('proof19.json').read_bytes())
doc['electraPhysicalEvidence']={'counts':alt_reasons,'cases':alt_cases,'publicationAllowed':False}
Path('proof19.json').write_text(json.dumps(doc,sort_keys=True))
print('PHYSICAL_ALTERNATE_PROOF',dict(alt_reasons))

def reason_of(row):
    for k in ('reason','reasons','status','disposition'):
        if k in row:
            v=row[k]
            if isinstance(v,str):return v
            if isinstance(v,list):return '|'.join(sorted(str(x) for x in v))
    return 'review_reason_not_documented'
held_rows=collections.defaultdict(list)
for item in review['platforms']['electra']['review']:
    held_rows[item['offerId']].append(item)
held_profile=collections.Counter(); held_codes=collections.Counter()
for code in irve:
    if classify(code,'electra')!='held':continue
    reasons={reason_of(item) for offer in electra_tile_ids[code] for item in held_rows[offer]}
    held_codes['|'.join(sorted(reasons)) or 'no_held_offer_found']+=1
    matches=archive.get(code,[])
    if not matches: held_profile['no_exact_id_in_Dec14_archive']+=1
    elif len(matches)!=1: held_profile['multiple_exact_dec14_occurrences']+=1
    elif not matches[0].get('chargeTariffs'): held_profile['exact_dec14_no_grid']+=1
    else: held_profile['exact_dec14_has_location_grid_review_not_automatically_releasable']+=1
assert sum(held_codes.values())==census['electra'].get('held',0)==sum(held_profile.values())
def power_scope(t):
    es=t.get('elements') or []
    if not es:return None
    bs=[]
    for e in es:
        r=e.get('restrictions') or {}
        lo,hi=r.get('minPower'),r.get('maxPower')
        if lo is None and hi is None:return None
        try:lo,hi=0.0 if lo is None else float(lo),math.inf if hi is None else float(hi)
        except (ValueError,TypeError):return None
        if not math.isfinite(lo) or lo<0 or math.isnan(hi) or hi<=0:return None
        bs.append((lo,hi))
    a,b=max(x[0] for x in bs),min(x[1] for x in bs)
    return (a,b) if a<=b else None
other=collections.Counter()
fields=collections.Counter()
for code in irve:
    if classify(code,'electra')!='other_grid_unqualified':continue
    site,=archive[code]; groups=[g for g in rows[next(iter(irve[code]))][8] if code in {pdc(v) for v in g[6]}]
    tariff=site.get('chargeTariffs') or []; evse,=[e for e in site['evses'] if pdc(e.get('evseId'))==code]
    has_direct=any(evse.get(k) for k in ('tariffId','tariffIds','connectors'))
    if len(tariff)==1:
        k='single_complex_grid_needs_complete_components_and_scope'
    elif has_direct:k='explicit_evse_scope_needs_grid_validation'
    elif len({g[3] for g in groups})!=1:k='power_ambiguous'
    else:
        scopes=[power_scope(t) for t in tariff]
        if any(s is None for s in scopes):k='missing_explicit_power_scope_in_some_tariffs'
        else:
            kw=groups[0][3]
            matches=sum(lo<=kw<=hi for lo,hi in scopes)
            k='exclusive_power_scope_requires_components_and_channel' if matches==1 else 'no_unique_power_grid'
    other[k]+=1
    if not has_direct:fields['no_evse_tariff_id_or_connector_scope']+=1
    if not any(t.get('planId') or t.get('subscriptionId') or t.get('appliesToAllEvses') for t in tariff):fields['no_explicit_plan_or_whole_location_applicability']+=1
assert sum(other.values())==census['electra'].get('other_grid_unqualified',0)

truncation=collections.Counter()
for code in irve:
    if classify(code,'electra')!='no_exact_archive_id' or (code in bench['Carrefour'] and code.startswith('FREVCE')) or code in physical_only or code in strict_variants:continue
    all_candidates=set(prefixes.get(code,set()))
    all_candidates.update(code[:-n] for n in (1,2) if len(code)-n>=10 and code[:-n] in archive)
    if not all_candidates:continue
    if len(all_candidates)!=1:
        truncation['identifier_collision']+=1;continue
    raw_code=next(iter(all_candidates)); hits=archive[raw_code]
    if len(hits)!=1:
        truncation['raw_owner_collision']+=1;continue
    site,=hits
    station,=irve[code]; row=rows[station]
    if raw_code in irve and irve[raw_code]!={station}:
        truncation['published_irve_conflict']+=1;continue
    coords=site.get('coordinates') or {}
    d=111320*math.hypot(coords['latitude']-row[3],(coords['longitude']-row[4])*math.cos(math.radians(row[3]))) if all(type(coords.get(k)) in (int,float) for k in ('latitude','longitude')) else math.inf
    if d>10 or not any(pdc(row[5]) and pdc(row[5])==pdc((site.get(k) or {}).get('name')) for k in ('operator','cpo')):
        truncation['operator_or_location_disagrees']+=1;continue
    gs=[g for g in row[8] if code in {pdc(v) for v in g[6]}]
    if len(gs)!=1 or site.get('maxPower')!=gs[0][3]*1000 or site.get('connectorTypes')!={'AC':['type2'],'DC':['combo-ccs-eu']}.get(gs[0][2]):
        truncation['no_exact_type_power_group']+=1;continue
    peer=any(pdc(e.get('evseId'))!=raw_code and irve.get(pdc(e.get('evseId')))=={station}
             and len(archive.get(pdc(e.get('evseId')),[]))==1 for e in site['evses'])
    if not peer:truncation['no_exact_site_peer']+=1;continue
    # A true raw physical reference for the target would have entered the earlier
    # exact alternative screen. At this point it still needs independent evidence.
    truncation['site_corroborated_but_no_exact_physical_identity_or_price_scope']+=1
assert sum(truncation.values())==variant.get('truncation_candidate_requires_exact_proof',0)
doc=json.loads(Path('proof19.json').read_bytes())
doc['electraEvidenceLoss']={'heldReviewReasons':held_codes,'heldRawProfile':held_profile,
                          'otherGridScreen':other,'sourceBusinessFieldGaps':fields,
                          'truncationScreen':truncation,'publicationAllowed':False}
Path('proof19.json').write_text(json.dumps(doc,sort_keys=True))
print('HELD_REASON',dict(held_codes))
print('HELD_RAW',dict(held_profile))
print('OTHER_GRID',dict(other),'FIELDS',dict(fields))
print('TRUNCATION',dict(truncation))

# Rebind only an already scoped, explicit offer when station identity alone changed.
# Receipt is held unless all independent facts agree, and no new offer can be made.
old_body=Path('old-irve/all.json.gz').read_bytes()
old_manifest=json.loads(Path('old-irve/manifest.json').read_bytes())
assert sha(old_body)==old_manifest['allSha256']
old_rows=json.loads(gzip.decompress(old_body))
oldby={r[0]:r for r in old_rows}
def profiles(row,code):
    return {(g[1],g[2],g[3]) for g in row[8] if code in {pdc(v) for v in g[6]}}
def dist(a,b):
    return 111320*math.hypot(a[3]-b[3],(a[4]-b[4])*math.cos(math.radians(a[3])))
def clean(v):
    return ''.join(ch for ch in unicodedata.normalize("NFKC", v or "").upper() if ch.isalnum())
def norm_irve_scope(meta,code):
    return meta.get("verified") is True and meta.get("verifiedScope")=="exact_evse" and pdc(meta.get("nationalEvseId"))==code

hroot=Path('historical')
hp=json.loads((hroot/'current.json').read_bytes())
assert hp['revision']=='14a1d6229332ecb6e483a7c50d58a5d34f9006cb'
hb=(hroot/'data-manifest.json').read_bytes()
assert hp['manifestSha256']==sha(hb)=='64e19ce9927c607ecce9ce05f1d9beb8976ee408517ea8ba1495a2e6945641e1'
hfiles=json.loads(hb)['files']
def old_served_read(path):
    body=(hroot/path).read_bytes()
    assert hfiles[path]==sha(body)
    return json.loads(gzip.decompress(body) if path.endswith('.gz') else body)
root_e='snapshot-inputs/FR/platforms/electra/'
hheld={row['offerId'] for row in old_served_read('snapshot-inputs/FR/irve-source-review.json.gz')['platforms']['electra']['review']}
hprior={}
for tile in old_served_read(root_e+'manifest.json')['tiles']:
    for offer in old_served_read(root_e+tile['file'])['emspOffers']:
        o_id=offer['id']
        hprior[o_id]=None if o_id in hprior else offer
howners=collections.defaultdict(list)
for row in old_served_read('runtime/data/v9/france-static/all.json.gz'):
    for c in {pdc(v) for g in row[8] for v in g[6]}:
        if c:howners[c].append(row)
historic_acceptance=collections.Counter()
historic_verified_ids=[]

rebind=collections.Counter(); rebind_candidates=[]
for code in irve:
    if classify(code,'electra')!='held':continue
    for offer_id in electra_tile_ids[code]:
      for entry in held_rows[offer_id]:
        if entry.get('reason') not in ('relocated_unique','new_unique'):continue
        reason=entry['reason']
        if reason=='new_unique':
            rebind['new_unique_no_old_anchor']+=1; continue
        oldids=entry.get('previousStationIds') or []
        if len(oldids)!=1 or oldids[0] not in oldby:
            rebind['missing_previous_row']+=1;continue
        oldr=oldby[oldids[0]]; newr=rows[next(iter(irve[code]))]
        if not clean(oldr[5]) or clean(oldr[5])!=clean(newr[5]) or not clean(oldr[2]) or clean(oldr[2])!=clean(newr[2]) or dist(oldr,newr)>10:
            rebind['operator_address_or_coordinates_changed']+=1;continue
        a,b=profiles(oldr,code),profiles(newr,code)
        if len(a)!=1 or a!=b:
            rebind['connector_profile_changed_or_ambiguous']+=1;continue
        oldset={pdc(v) for g in oldr[8] for v in g[6]}
        newset={pdc(v) for g in newr[8] for v in g[6]}
        if oldset!=newset or not oldset:
            rebind['whole_site_inventory_changed']+=1;continue
        o=electra_offer_by_id[offer_id]; meta=o.get('metadata') or {}
        if o.get('countries')!=['FR'] or o.get('provider')!='Electra' or o.get('evseIds') is None or list(map(pdc,o['evseIds']))!=[code] or norm_irve_scope(meta,code) is False:
            rebind['offer_not_exact_scoped']+=1;continue
        link=verified.get((meta.get('electraLocationId'),code))
        # Existing 'verifiedScope' can be identity-only, including inherited
        # default singleton location pricing. Require the proven application ledger.
        hist=hprior.get(offer_id)
        hw=howners[code]
        if not hist:why='not_unique_in_historical_served_tiles'
        elif offer_id in hheld:why='already_held_in_historical_public_revision'
        elif len(hw)!=1:why='no_unique_IRVE_owner_in_historical_public_revision'
        elif hist.get('pricing')!=o.get('pricing') or hist.get('evseIds')!=o.get('evseIds'):why='published_offer_or_scope_changed'
        elif profiles(hw[0],code)!=a or clean(hw[0][5])!=clean(oldr[5]) or dist(hw[0],oldr)>10:why='historical_served_identity_changed'
        else:
            evt=(hist.get('metadata') or {}).get('tariffAttributionEvidence')
            why='previously_admitted_with_'+(evt or 'no_explicit_tariff_attribution')
            if evt in {'user_electra_app_verified_per_power','powerdot_verified_acdc_family_exact_evse_connector_kind'}:
                historic_verified_ids.append({'offerId':offer_id,'priorEvidenceType':evt,'pdc':code,'station':newr[0]})
        historic_acceptance[why]+=1
        if not link or meta.get('tariffAttributionEvidence')!='user_electra_app_verified_per_power':
            rebind['identity_confirmed_no_independent_tariff_scope']+=1;continue
        rebind['review_existing_scope_candidate']+=1
        rebind_candidates.append({'offerId':offer_id,'pdc':code,'previousStation':oldids[0],'newStation':newr[0]})
doc=json.loads(Path('proof19.json').read_bytes())
doc['electraRebindProof']={'counts':rebind,'candidates':rebind_candidates,'publicationAllowed':False}
Path('proof19.json').write_text(json.dumps(doc,sort_keys=True))
print('EXACT_REBIND_SCREEN',dict(rebind))

doc=json.loads(Path('proof19.json').read_bytes()); doc['historicalTccOfferAdmission']={'counts':historic_acceptance,'scopedCandidates':historic_verified_ids,'publicationAllowed':False}
Path('proof19.json').write_text(json.dumps(doc,sort_keys=True)); print('HISTORICAL_SERVED_SCOPE',dict(historic_acceptance),len(historic_verified_ids))

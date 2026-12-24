import collections as C, gzip,json,hashlib,zipfile,math
from pathlib import Path
import audit as a
import alias as b
from collections import Counter,defaultdict
L=Path('live'); mraw=(L/'data-manifest.json').read_bytes(); assert a.sha(mraw)=='56859bbbcda3282231a1c6c68beafd9fda16be25eaaf14ba3f4f7ee9e2f3db78'
m=json.loads(mraw)['files']
def read(p):
 raw=(L/p).read_bytes(); assert a.sha(raw)==m[p],p
 return json.loads(gzip.decompress(raw) if p.endswith('.gz') else raw)
raw=a.zip_member(Path('electra.zip'),a.PARTIAL_ZIP_SHA,'partial-source-locations.json.gz')
assert a.sha(raw)==a.PARTIAL_GZIP_SHA
data=json.loads(gzip.decompress(raw)); locs=data['locations']; assert len(locs)==43192 and len({s['id'] for s in locs})==43192
national=read('runtime/data/v9/france-static/all.json.gz')
review=read('snapshot-inputs/FR/irve-source-review.json.gz')['platforms']['electra']['review']; held={x['offerId']:x for x in review}
pre='snapshot-inputs/FR/platforms/electra/'; em=read(pre+'manifest.json')
offers=defaultdict(list)
for t in em['tiles']:
 for o in read(pre+t['file'])['emspOffers']:
  for code in o['evseIds']:
   if k:=a.norm(code): offers[k].append(o)
irve=defaultdict(list);stations=defaultdict(list)
for row in national:
 stations[row[0]].append(row)
 for g in row[8] or []:
  for code in g[6] or []:
   if k:=a.norm(code):irve[k].append((row,g,code))
source=defaultdict(list)
for s in locs:
 for ev in s.get('evses') or []:
  if k:=a.norm(ev.get('evseId')):source[k].append((s,ev))
with zipfile.ZipFile('irve.zip') as z:
 dyn=json.loads(gzip.decompress(z.read(next(n for n in z.namelist() if n.endswith('france-irve-dynamic-status-v9.json.gz')))))
positive={a.norm(k) for k in dyn['enServicePdcIds']};excluded={a.norm(x['id_pdc_itinerance']) for x in dyn['records']}
assert not positive&excluded
def state(k):
 os=offers[k]; return ('collision' if len(os)>1 else 'missing' if not os else 'held' if os[0]['id'] in held else 'admitted')
def pure(t):
 return type(t.get('currentPricePerKwh')) in (int,float) and a.matches_app_economics(t,{'rateEurPerKwh':t['currentPricePerKwh'],'components':['ENERGY']})
def sameprice(o,rate):
 p=o.get('pricing',{}); rs=p.get('rules',[])
 return p.get('type')=='rules' and bool(rs) and all(z.get('pricePerKwh')==rate and z.get('scope')=='allDay' and z.get('start')=='00:00' and z.get('end')=='24:00' and z.get('currency')=='EUR' and z.get('billing')=='kwh' and not z.get('days') and not any(z.get(q,0) for q in ('chargePerMinute','connectionFee','idlePerMinute','afterMinutesRate','congestionTimePerMinute')) and not z.get('ocpiDurationBands') and not z.get('ocpiCongestionDurationBands') for z in rs)
cnt=Counter(); groupcnt=Counter(); result=[]
for k,v in source.items():
 if len(v)!=1:cnt['source_code_collision']+=1;continue
 if len(irve[k])!=1:cnt['irve_missing_or_conflict']+=1;continue
 s,e=v[0];row,g,_=irve[k][0];p=a.profile(g)
 if not p or not a.operator_proof(row,s,k) or a.distance(s,row)>10 or p[0] not in(s.get('connectorTypes') or []) or type(s.get('maxPower')) not in (int,float) or s['maxPower']<1000*p[1] or k in excluded or a.source_status_policy(e)=='confirmed_nonactive':cnt['strict_identity_rejected']+=1;continue
 cnt['strict_'+state(k)]+=1
 if not s.get('chargeTariffs'):cnt['strict_'+state(k)+'_no_grid']+=1
 if k in positive:cnt['strict_'+state(k)+'_irve_confirmed_active']+=1
for s in locs:
 units=s.get('evses') or []; codes=[a.norm(e.get('evseId')) for e in units]
 if not codes or not all(codes) or len(set(codes))!=len(codes) or any(len(source[k])!=1 or len(irve[k])!=1 for k in codes):continue
 targets=[irve[k][0] for k in codes]; row=targets[0][0];sid=row[0]
 if len(stations[sid])!=1 or any(r[0]!=sid for r,g,k in targets):continue
 raw_codes=[a.norm(c) for g in row[8] for c in g[6]]
 if len(raw_codes)!=len(set(raw_codes)) or set(codes)!=set(raw_codes):continue
 profiles={a.profile(g) for r,g,c in targets}
 if len(profiles)!=1 or None in profiles:continue
 p=next(iter(profiles))
 if s.get('connectorTypes')!=[p[0]] or s.get('maxPower')!=1000*p[1] or not a.operator_proof(row,s,codes[0]) or a.distance(s,row)>10:continue
 grids=s.get('chargeTariffs') or []; 
 if not grids:groupcnt['no_grid']+=1;continue
 if not all(pure(t) for t in grids) or len({a.canonical(a.economic_policy(t)) for t in grids})!=1:groupcnt['nonpure_or_mixed']+=1;continue
 rate=grids[0]['currentPricePerKwh']
 physical=[a.norm(e.get('physicalReference')) for e in units]
 # A provider-local asset label is not a second eMI3 identity. Exact EVSE codes are kept,
 # but no physical mapping is inferred when a label is absent/different. Any contradictory
 # national/country-like code is held, even if it is in the same station.
 if any(x and x!=k and (x.startswith('FR') or x in irve) for k,x in zip(codes,physical)):groupcnt['conflicting_national_physical_ref']+=1;continue
 if not all(x==k for x,k in zip(physical,codes)) and not b.candidate_identity(s,row):groupcnt['missing_physical_corroboration']+=1;continue
 if any(state(k)=='collision' or (offers[k] and (offers[k][0].get('metadata',{}).get('electraLocationId')!=s['id'] or not sameprice(offers[k][0],rate))) for k in codes):groupcnt['incumbent_conflict']+=1;continue
 eligible=[(k,state(k),'IRVE_active' if k in positive else 'IRVE_status_unknown') for k,e in zip(codes,units) if k not in excluded and a.source_status_policy(e)!='confirmed_nonactive' and state(k) in ('missing','held')]
 if not eligible:groupcnt['all_existing_or_inactive']+=1;continue
 groupcnt['eligible_groups']+=1
 for k,st,ac in eligible:groupcnt[st+'_'+ac]+=1
 result.append({'location':s['id'],'station':sid,'name':s.get('name'),'irveName':row[1],'operator':row[5],'profile':p,'rate':rate,'grids':len(grids),'members':len(codes),'physicalExact':all(x==k for x,k in zip(physical,codes)),'eligible':[(k,st,ac,held.get(offers[k][0]['id'],{}).get('reason') if offers[k] else None) for k,st,ac in eligible]})
print('offer keys',len(offers),'total offers',sum(sum(1 for _ in read(pre+t['file'])['emspOffers']) for t in em['tiles']),'held review',len(held))
print('strict',cnt);print('group',groupcnt)
print('operators',Counter({})+Counter((g['operator'],x[1],x[2]) for g in result for x in g['eligible']))
print('samples',result[:5])
Path('census-v2.json').write_text(json.dumps({'strictCounts':dict(cnt),'groupCounts':dict(groupcnt),'groups':result},ensure_ascii=False))

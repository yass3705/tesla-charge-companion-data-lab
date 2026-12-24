"""Re-review exact current homogeneous Electra offers whose price already exists but IRVE review holds it."""
import json,gzip,zipfile,collections
from pathlib import Path
import audit as a, alias as b, stage as c
base=Path('live');mraw=(base/c.DATA).read_bytes();assert a.sha(mraw)=='56859bbbcda3282231a1c6c68beafd9fda16be25eaaf14ba3f4f7ee9e2f3db78'
outer=json.loads(mraw);f=outer['files']
idx,tiles=c.tiles(base,f); rows=c.read(base,f,c.STATIC); by,bys=c.national(rows)
rev=c.read(base,f,c.REVIEW)['platforms']['electra']; assert rev['manifestSha256']==f[c.INDEX]
reviews=collections.defaultdict(list); offers=collections.defaultdict(list)
for x in rev['review']:reviews[x['offerId']].append(x)
for name,t in tiles.items():
 for o in t['emspOffers']:
  for k in o['evseIds']:offers[a.norm(k)].append((name,o))
raw=a.zip_member(Path('electra.zip'),a.PARTIAL_ZIP_SHA,'partial-source-locations.json.gz');assert a.sha(raw)==a.PARTIAL_GZIP_SHA
source=json.loads(gzip.decompress(raw));locations={s['id']:s for s in source['locations']}
source_codes=collections.defaultdict(list)
for s in locations.values():
 for e in s.get('evses') or []:
  if k:=a.norm(e.get('evseId')):source_codes[k].append((s,e))
with zipfile.ZipFile('irve.zip') as z:
 dyn=z.read(next(n for n in z.namelist() if n.endswith('france-irve-dynamic-status-v9.json.gz')))
assert a.sha(dyn)==f['runtime/data/v9/france-irve-dynamic-status.json.gz']
d=json.loads(gzip.decompress(dyn));active={a.norm(k) for k in d['enServicePdcIds']};excluded={a.norm(r['id_pdc_itinerance']) for r in d['records']};assert not (active&excluded)
out=[]
for g in json.loads(Path('census.json').read_bytes())['groups']:
 targets=[k for k,st,ac,_ in g['eligible'] if st=='held' and ac=='IRVE_active']
 if not targets:continue
 assert g['physicalExact'] and g['grids']==1
 s=locations[g['location']]; sid=g['station']; units=s['evses'];codes=[a.norm(e['evseId']) for e in units];p=tuple(g['profile'])
 assert len(codes)==len(set(codes))==len(units)==g['members'] and set(codes)==bys[sid]
 assert all(len(by[k])==len(source_codes[k])==1 for k in codes)
 assert s['country']=='FR' and s['connectorTypes']==[p[0]] and s['maxPower']==1000*p[1] and len(s['chargeTariffs'])==1
 tariff=s['chargeTariffs'][0];assert c.pure_energy(tariff)==g['rate']
 assert set(targets)<=active and not set(targets)&excluded
 members=[]
 for k,e in zip(codes,units):
  row,group,evse=by[k][0]
  assert row[0]==sid and c.profile(group)==p and a.norm(e['physicalReference'])==k and b.candidate_identity(s,row)
  member={"pdc":k,"irveRawCode":evse,"sourceEvseId":e["evseId"],"physicalRef":e["physicalReference"],"sourceStatus":e["status"],"nationalActive":k in active,"confirmedNonActive":a.source_status_policy(e)=="confirmed_nonactive"}
  if k in targets:
   assert member['nationalActive'] and not member['confirmedNonActive'] and len(offers[k])==1
   t,o=offers[k][0]; assert o['metadata']['electraLocationId']==s['id'] and o['pricing']==c.price(g['rate'])
   assert len(reviews[o['id']])==1
   review=reviews[o['id']][0]
   assert review['currentStationIds']==[sid] and review['reason'] in ('connector_or_operator_changed','new_unique')
   assert review['evseIds']==[k]
   member.update({'offerId':o['id'],'offerCanonicalSha256':a.sha(c.encode(o)),'review':review,'tile':t,'pricing':o['pricing']})
  members.append(member)
 out.append({'locationId':s['id'],'stationId':sid,'sourceName':s['name'],'sourceAddress':s['address'],'sourceCoordinates':[s['coordinates']['latitude'],s['coordinates']['longitude']],'operator':s['operator']['name'],'cpo':s['cpo']['name'],'nationalStationFields':by[codes[0]][0][0][:8],'connector':p[0],'powerKw':p[1],'groupCount':len(codes),'tariff':tariff,'members':members,'eligibleMembers':targets,'availabilityInferred':False})
assert len(out)==4 and sum(len(g['eligibleMembers']) for g in out)==13
proof={'mode':'review_only','sourceRunId':51341324432,'sourceArtifactId':17670985073,'sourceGzipSha256':a.PARTIAL_GZIP_SHA,'sourceGeneratedAt':source['generatedAt'],'nationalRunId':51549774498,'nationalArtifactId':17752707080,'nationalDynamicSha256':a.sha(dyn),'liveRevision':'079b123984be2c6fa2b9821a373d25ebb28eb726','liveManifestSha':a.sha(mraw),'groups':out,'eligible':13}
p=Path('hold-qualified-review.json');p.write_bytes(c.encode(proof)+b'\n')
print('groups',len(out),'matches',sum(len(g['eligibleMembers']) for g in out),'SHA',a.sha(p.read_bytes()),'rates',collections.Counter({r:sum(len(g['eligibleMembers']) for g in out if g['tariff']['currentPricePerKwh']==r) for r in {g['tariff']['currentPricePerKwh'] for g in out}}))

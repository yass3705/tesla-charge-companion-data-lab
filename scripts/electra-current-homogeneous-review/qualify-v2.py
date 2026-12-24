import json,gzip,zipfile,collections,shutil
import audit as a, alias as b, stage
from pathlib import Path
src=Path('live'); outer=json.loads((src/'data-manifest.json').read_bytes());f=outer['files']
manifestSha=a.sha((src/'data-manifest.json').read_bytes());assert manifestSha=='56859bbbcda3282231a1c6c68beafd9fda16be25eaaf14ba3f4f7ee9e2f3db78'
rows=stage.read(src,f,stage.STATIC);by,bys=stage.national(rows)
idx,td=stage.tiles(src,f)
offers=collections.defaultdict(list)
for t in td.values():
 for o in t['emspOffers']:
  for k in o['evseIds']:offers[a.norm(k)].append(o)
held={r['offerId'] for r in stage.read(src,f,stage.REVIEW)['platforms']['electra']['review']}
raw=a.zip_member(Path('electra.zip'),a.PARTIAL_ZIP_SHA,'partial-source-locations.json.gz');assert a.sha(raw)==a.PARTIAL_GZIP_SHA
data=json.loads(gzip.decompress(raw)); locations={s['id']:s for s in data['locations']}
raw_code=collections.defaultdict(list)
for s in locations.values():
 for e in s.get('evses') or []:
  if k:=a.norm(e.get('evseId')):raw_code[k].append((s,e))
with zipfile.ZipFile('irve.zip') as z:
 dyn=z.read(next(n for n in z.namelist() if n.endswith('france-irve-dynamic-status-v9.json.gz')))
assert a.sha(dyn)==f['runtime/data/v9/france-irve-dynamic-status.json.gz']
positive={a.norm(k) for k in json.loads(gzip.decompress(dyn))['enServicePdcIds']}
groups=[]
for c in json.loads(Path('census-v2.json').read_bytes())['groups']:
 if c['grids']!=1:continue
 eligible=[x[0] for x in c['eligible'] if x[1:3]==['missing','IRVE_active']]
 if not eligible:continue
 s=locations[c['location']];units=s['evses'];p=tuple(c['profile']); codes=[a.norm(e['evseId']) for e in units];sid=c['station']
 assert len(codes)==len(set(codes))==len(units)==c['members'] and set(codes)==bys[sid]
 assert s['country']=='FR' and s['connectorTypes']==[p[0]] and s['maxPower']==p[1]*1000 and len(s['chargeTariffs'])==1
 tariff=s['chargeTariffs'][0];assert stage.pure_energy(tariff)==c['rate']
 assert all(k in positive and not offers[k] for k in eligible)
 proof=[]
 for k,e in zip(codes,units):
  assert len(raw_code[k])==len(by[k])==1 and raw_code[k][0][0]['id']==s['id'] 
  phys=a.norm(e.get('physicalReference')); assert not (phys and phys!=k and (phys.startswith('FR') or phys in by))
  row,g,raw=by[k][0]; assert row[0]==sid and stage.profile(g)==p and a.operator_proof(row,s,k) and a.distance(s,row)<=10 and b.candidate_identity(s,row)
  prev=offers[k];assert len(prev)<=1
  if prev:
   assert prev[0]['metadata']['electraLocationId']==s['id'] and prev[0]['pricing']==stage.price(c['rate'])
  state='held' if prev and prev[0]['id'] in held else 'already_admitted' if prev else 'missing'
  active=k in positive
  nonactive=a.source_status_policy(e)=='confirmed_nonactive'
  if k in eligible:assert active and not nonactive and state=='missing'
  proof.append({'pdc':k,'status':state,'irveStation':sid,'irveName':row[1],'irveAddress':row[2],'irveOperator':row[5],'irveCoordinates':row[3:5],'sourceEvseId':e['evseId'],'sourcePhysicalReference':e.get('physicalReference'),'physicalCorrespondenceInferred':False,'distanceM':round(a.distance(s,row),3),'connector':p[0],'powerKw':p[1],'availabilityNotPublished':True,'confirmedNonActive':nonactive,'irveActive':active})
 # Guard existing retention receipt: no prior location overwritten.
 assert not any(x['locationId']==s['id'] for x in idx.get('nativeHomogeneousScopeReceipts',[])),s['id']
 groups.append({'schemaVersion':1,'scope':stage.SCOPE,'evidenceSha256':[],'sourceArtifactId':17670985073,'sourceRunId':51341324432,'sourceGzipSha256':a.PARTIAL_GZIP_SHA,'sourceGeneratedAt':data['generatedAt'],'liveRevision':'079b123984be2c6fa2b9821a373d25ebb28eb726','liveManifestSha':manifestSha,'locationId':s['id'],'stationId':sid,'sourceName':s['name'],'address':s['address'],'operator':(s.get('operator') or s['cpo'])['name'],'cpo':s['cpo']['name'],'sourceCoordinates':[s['coordinates']['latitude'],s['coordinates']['longitude']],'connector':p[0],'powerKw':p[1],'groupCount':len(codes),'tariffId':tariff['chargeTariffId'],'tariff':tariff,'memberProofs':proof,'eligibleMembers':eligible,'publicationScope':'homogeneous complete single-grid exact normalized national EVSE inventory; physical reference absent or local label, no physical mapping or availability inference; signed national active PDC'})
assert sum(len(g['eligibleMembers']) for g in groups)==236
Path('qualified-review-v2.json').write_text(json.dumps({'mode':'review_only','sourceRunId':51341324432,'sourceArtifactId':17670985073,'nationalRunId':51549774498,'nationalArtifactId':17752707080,'nationalDynamicSha256':a.sha(dyn),'groups':groups,'eligible':236},ensure_ascii=False,sort_keys=True)+'\n')
# Candidate only: copy signed input subset, preserve all original files unchanged.
out=Path('candidate-v2')
if out.exists():raise ValueError('candidate exists')
for p in [stage.DATA,stage.REVIEW,stage.STATIC, stage.INDEX]+[stage.PREFIX+t['file'] for t in idx['tiles']]:
 q=out/p;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src/p,q)
before=f.copy();report=stage.apply(out,outer,groups);assert report['added']==236 and not report['held']
assert len(f)==len(before) and all(k.startswith(stage.PREFIX) or k==stage.REVIEW for k in report['paths'])
(out/stage.DATA).write_bytes(stage.encode(outer)+b'\n')
Path('qualification-result-v2.json').write_text(json.dumps(report,ensure_ascii=False,sort_keys=True)+'\n')
print(json.dumps(report,ensure_ascii=False))

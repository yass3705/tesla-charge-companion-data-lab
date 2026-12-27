import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { gzipSync, gunzipSync } from 'node:zlib';
import assert from 'node:assert/strict';
import {reviewHistoricalExactDraft,EVIDENCE_PATH} from './ev_fr_national_exact_g5.mjs';
import { qualifyGrid, publishedCompiler } from './ev_fr_pricing_qualification.mjs';
import { found, groupFound, aliasFound, baseLineForQualification,offset,targetReceipt,targetIds,result } from './ev_fr_incremental_replay_v2.mjs';
import {qualifyAliasExact} from './ev_fr_national_operator_alias.mjs';
import { qualifyNationalGroup } from './ev_fr_national_group_qualification.mjs';
import {loadUnknownNationalProof} from './ev_fr_unknown_national_status.mjs';

const fileRequire=createRequire(import.meta.url);
const sha=x=>createHash('sha256').update(x).digest('hex');
const liveClock=true;
const now=liveClock?Date.now():Date.parse('2026-12-21T17:00:00Z');
const parserDate=liveClock?new Date(now).toISOString().slice(0,10):'2026-12-21';
if(liveClock)assert.equal(process.env.EV_PUBLICATION,'false','issuer draft cannot admit or publish');
const engineFile=readFileSync('pricing-engine.js');
// Exact reviewed deployed engines only. The second one adds the published session and fee ceilings; every Electroverse
// tariff served on 25 December 2026 (94,665 points, 1,169 distinct grids, 14 sessions) gives the same result in both.
// The third one adds the ordered price list (exact_grid) and bills a price "after 3 hours" for the minutes after the third
// hour only, where the previous ones applied it to the whole stay: 49,131 points served then carry such a limit, and an
// independent minute-by-minute reading gives the same totals. Tariffs without a limit give the same result in all three.
assert(['fb08ae28be4a897a1585f9e7a6a46bec4ab158f94b1370eec42c9136c8848e2c','4b38aa875397a41fafe4f1c384734c529a0d7f797bc02e4d626729a0bfe77c58',
  'b9d4a4fb8486d892392697cc48b3f35868bf46e176edf3c8f2a060b4aaaa9662',
  // The same file with a ceiling for a time fee due between two hours.
  'a61570bb390e23f8b5169ed55e20fecfe30323d64266f9e0d3cd1dfe64d38624',
  // It adds the stay grids of French towns. Every tariff served on 27 December 2026 (100,020 points, 1,382 distinct grids,
  // 20 sessions) gives the same result as with the previous one.
  '36655a2c79e15ef994f1089829dcdda21b0c345d001b7d29eb3997691b016b9f'].includes(sha(engineFile)),'unreviewed pricing engine');
const engine=fileRequire('./pricing-engine.js');
const establishedSource=readFileSync('price-compiler-source.mjs','utf8');
assert.equal(execFileSync('git',['hash-object','--no-filters','price-compiler-source.mjs'],{encoding:'utf8'}).trim(),'8fe74fa21e109faa69db98392bfeab8cb2ef8ef1');
const established=await publishedCompiler(establishedSource,sha(establishedSource),parserDate);
// The established compiler mixes the elements of some price lists. Each list is also read as a whole by the Production
// reader (EV_LIST_READER, one reader for every path); where the totals differ, the linked path serves the full reading.
const listReader=process.env.EV_LIST_READER;assert(listReader,'price list reader required');
const readings=new Map(),compiler=c=>{
  const own=established(c);if(!own.ok)return own;
  const list=JSON.stringify({components:c.priceComponents,restrictions:c.complexPricingDetail?.restrictions??[]}),key=list+JSON.stringify(own.pricing);
  if(!readings.has(key)){
    const today=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Paris',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(now));
    const [full]=JSON.parse(execFileSync('python3',[listReader],{input:`{"today":"${today}","lists":[${list}]}`,encoding:'utf8',maxBuffer:2**26}));
    readings.set(key,typeof full==='string'||sameTotals(own.pricing,full));
  }
  return readings.get(key)?own:{ok:false,reason:'mixed_price_elements'};
};
const stays=['2027-01-12T09:00:00Z','2027-01-12T12:00:00Z','2027-01-12T18:30:00Z','2027-01-12T21:30:00Z','2027-01-13T02:00:00Z','2027-01-16T10:00:00Z']
  .flatMap(startAt=>[[30,0],[60,0],[150,0],[240,60],[600,0]].map(([chargingMinutes,postChargeMinutes])=>({startAt,energyKwh:20,chargingMinutes,durationMinutes:chargingMinutes+postChargeMinutes,postChargeMinutes,stationTimeZone:'Europe/Paris'})));
function sameTotals(a,b){
  const total=(pricing,s)=>engine.evaluateOffer({id:'x',currency:'EUR',pricing},s);
  return stays.every(s=>{const x=total(a,s),y=total(b,s);return x.complete===true&&y.complete===true&&Math.abs(x.totalEur-y.totalEur)<.005;});
}
const scenario=(startAt,energyKwh,chargingMinutes,parkingMinutes=0)=>({startAt,energyKwh,
  durationMinutes:chargingMinutes+parkingMinutes,chargingMinutes,
  parkingMinutes,postChargeMinutes:parkingMinutes,postChargeStartAt:new Date(Date.parse(startAt)+chargingMinutes*60000).toISOString(),
  timeZone:'Europe/Paris'});
const cases=[
 scenario('2026-12-21T10:00:00Z',20,35),scenario('2026-12-21T22:45:00Z',20,35),
 scenario('2026-12-22T01:00:00Z',5,15),scenario('2026-12-26T14:00:00Z',30,120),
 scenario('2026-12-26T20:05:00Z',30,125,18),scenario('2026-12-27T23:10:00Z',20,45,33),
 scenario('2026-12-21T18:55:00Z',12,20,12), scenario('2026-12-22T06:55:00Z',15,22,10),
 scenario('2026-12-22T11:00:00Z',25,119), scenario('2026-12-22T11:00:00Z',25,121),
 scenario('2026-12-22T11:00:00Z',30,239), scenario('2026-12-22T11:00:00Z',30,240),
 scenario('2026-12-22T11:00:00Z',30,241,17),
];
const n=x=>String(x??'').trim().toUpperCase().replace(/[^A-Z0-9]/g,'');
const increase=(map,k)=>map[k]=(map[k]??0)+1;
const out={counts:{},control:{},qualifiedKnown:0,qualifiedNew:0,newStatus:{},newActiveExamples:[],allNewEngineCases:0,
  comparedKnownEngineCases:0,scenarioEquivalent:0,scenarioChanged:0,failedEngineKnown:0};
const additions=new Map(), baselineOfferSet=new Set(), heldRuntime={}, liveEvidence=new Map();
const historicalDraft=true;
if(liveClock)assert(historicalDraft,'native review requires exact G5');
const {p,tiles,overlay,pinned,dataManifest,verifiedOrigin}=baseLineForQualification();
const draftCounts={};
assert.equal(engine.evaluateOffer({id:'local-control-missing-tariff',pricing:{}},cases[0]).complete,false);
const exactPrice=(pricing)=>JSON.stringify(pricing,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
const equivalentGridFingerprint=[], differingExisting=[], verifiedReplacementInputs=[],verifiedAdditions=[];
let unknownVerifier=null,unknownLoaded=false;
const unknownStats={eligible:0,held:0,proofUnavailable:false};
for(const x of found){
 const status=x.source.status;
 const target=x.previous?'known':'new';
 const disposition=qualifyGrid(x,{compiler,now});
 if(!disposition.ok){increase(out.counts,target+':'+disposition.reason);continue;}
 let v=disposition.offer;
 if(historicalDraft){
   const check=reviewHistoricalExactDraft(x,{configuration:{path:EVIDENCE_PATH,mode:'draft_rehearsal',promotion:false,requireReview:true},
     provenance:{...verifiedOrigin,lotReceipt:x.source.lotReceipt,sourceRawSha256:x.source.sourceRawSha256},compiler,now});
   if(check.admitted!==false||check.publishable!==false)throw Error('draft yielded forbidden release state');
   increase(draftCounts,target+':'+check.disposition+(check.why?':'+check.why:''));
   if(check.disposition==='hold'){increase(out.counts,target+':draft_gate_held');continue;}
   v=check.tariff;
 }
 const after=cases.map(s=>engine.evaluateOffer(v,s));
 if(after.some(r=>r.complete!==true||!Number.isFinite(r.totalEur)||r.totalEur<=0)){
   increase(out.counts,target+':engine_preview_incomplete');
   const first=after.find(r=>r.complete!==true||!Number.isFinite(r.totalEur)||r.totalEur<=0);
   increase(heldRuntime,target+':'+(first.reason??first.longConnection?.reason??'nonpositive_or_incomplete')); continue;
 }
 let nationalStatusProof=null;
 if(status==='UNKNOWN'){
   if(!unknownLoaded){unknownLoaded=true; try{unknownVerifier=loadUnknownNationalProof(process.argv[3]);}catch{unknownStats.proofUnavailable=true;}}
   nationalStatusProof=unknownVerifier?.(x.point.id,x.point.site,status)??null;
 }
 const priceStatusEligible=['AVAILABLE','CHARGING'].includes(status)||nationalStatusProof!==null;
 if(x.previous){
   out.qualifiedKnown++;const before=cases.map(s=>engine.evaluateOffer(x.previousOffers[0],s));
   if(before.some(r=>r.complete!==true||!Number.isFinite(r.totalEur))){out.failedEngineKnown++;continue;}
   out.comparedKnownEngineCases+=cases.length;
   const exact=exactPrice(v.pricing)===exactPrice(x.previousOffers[0].pricing);
   if(exact)equivalentGridFingerprint.push(x.id);
   else if(priceStatusEligible) {
     if(nationalStatusProof)unknownStats.eligible++;
     verifiedReplacementInputs.push({
     id:x.id,prior:x.previousOffers[0],fresh:v,lotReceipt:targetReceipt,
     observedAt:x.source.observedAt,sourceRawSha256:x.source.sourceRawSha256,locationPk:x.source.station,unitPk:x.source.unit,
     expectedSimulation:after[0].totalEur,
     latitude:x.point.lat,longitude:x.point.lon,...(nationalStatusProof?{nationalStatusProof}:{})
   }); } else if(status==='UNKNOWN')unknownStats.held++;
   if(before.every((r,i)=>Math.abs(r.totalEur-after[i].totalEur)<1e-6))out.scenarioEquivalent++;
   else {out.scenarioChanged++;if(differingExisting.length<8)differingExisting.push({id:x.point.id,station:x.example.station,exactWholeGrid:exact,before:before.map(r=>r.totalEur),after:after.map(r=>r.totalEur)});}
   continue;
 }
 out.qualifiedNew++;
 out.allNewEngineCases+=cases.length;
 increase(out.newStatus,status);
 if(!priceStatusEligible){if(status==='UNKNOWN')unknownStats.held++;continue;}
 if(nationalStatusProof)unknownStats.eligible++;
 const t='t_'+Math.floor(x.point.lat*2)+'_'+Math.floor(x.point.lon*2)+'.json.gz';
 if(!additions.has(t))additions.set(t,[]);
 const row={...v,metadata:{...v.metadata,station:x.example.station,technicalProfile:x.example.standard,
  power:x.example.power},previewSessionCents:Math.round(after[0].totalEur*100)};
 additions.get(t).push(row);
 verifiedAdditions.push({id:x.id,fresh:v,tile:t,lotReceipt:targetReceipt,observedAt:x.source.observedAt,
   sourceRawSha256:x.source.sourceRawSha256,latitude:x.point.lat,longitude:x.point.lon,expectedSimulation:after[0].totalEur,...(nationalStatusProof?{nationalStatusProof}:{})});
 if(liveClock)liveEvidence.set(x.id,{id:x.id,lotReceipt:x.source.lotReceipt,rawSha256:x.source.sourceRawSha256,
   observedAt:x.source.observedAt,offerSha256:sha(exactPrice(v)),validatedStatus:status,...(nationalStatusProof?{nationalStatusProof}:{})});
 if(out.newActiveExamples.length<5)out.newActiveExamples.push({lat:x.point.lat,lon:x.point.lon,previewId:row.id,station:x.example.station,id:x.example.pdc,
  profile:x.example.standard,kW:x.example.power,status,simulationEur:after[0].totalEur,...(nationalStatusProof?{nationalStatusProof}:{})});
}
// Same station/type/power and complete equivalent policy is a price-scope proof, never a physical PDC assignment.
const groupStats={candidates:groupFound.groups.length,identityHeld:groupFound.held,held:{},acceptedGroups:0,newTargets:0,changedTargets:0,unchangedTargets:0,timeHeld:0,engineCases:0};
const occupied=new Set([...verifiedReplacementInputs,...verifiedAdditions].map(x=>x.id));
for(const g of groupFound.groups){
 const q=qualifyNationalGroup(g,{origin:verifiedOrigin,compiler,engine,cases,now});
 if(!q.ok){increase(groupStats.held,q.reason);continue;}
 groupStats.acceptedGroups++;groupStats.newTargets+=q.additions.length;groupStats.changedTargets+=q.rows.length;groupStats.unchangedTargets+=q.unchanged.length;groupStats.timeHeld+=q.held.length;groupStats.engineCases+=q.engineCases;
 for(const row of q.rows){assert(!occupied.has(row.id),'group duplicates exact tariff candidate');occupied.add(row.id);verifiedReplacementInputs.push(row);}
 for(const x of q.additions){
   assert(!occupied.has(x.id),'group duplicates exact tariff candidate');occupied.add(x.id);verifiedAdditions.push(x);
   const row={...x.fresh,previewSessionCents:Math.round(x.expectedSimulation*100)};
   if(!additions.has(x.tile))additions.set(x.tile,[]); additions.get(x.tile).push(row);
   liveEvidence.set(x.id,{id:x.id,lotReceipt:x.lotReceipt,rawSha256:x.sourceRawSha256,observedAt:x.observedAt,offerSha256:sha(exactPrice(x.fresh)),validatedStatus:'group-all-operational-no-individual-status'});
   if(out.newActiveExamples.length<5)out.newActiveExamples.push({lat:x.latitude,lon:x.longitude,previewId:row.id,station:row.metadata.station,id:row.evseIds[0],profile:row.metadata.technicalProfile,kW:row.metadata.power,tariffScope:'group-equivalent-no-physical-assignment',simulationEur:x.expectedSimulation});
 }
}
const aliasStats={candidates:aliasFound.candidates.length,identityHeld:aliasFound.held,held:{},newTargets:0,changedTargets:0,unchangedTargets:0};
for(const x of aliasFound.candidates){
 const q=qualifyAliasExact(x,{origin:verifiedOrigin,compiler,engine,cases,now});
 if(!q.ok){increase(aliasStats.held,q.reason);continue;}
 if(q.decision==='unchanged'){aliasStats.unchangedTargets++;continue;}
 const v=q.item;assert(!occupied.has(v.id),'alias duplicates another tariff scope');occupied.add(v.id);
 if(q.decision==='replace'){aliasStats.changedTargets++;verifiedReplacementInputs.push(v);continue;}
 aliasStats.newTargets++;verifiedAdditions.push(v);
 if(!additions.has(v.tile))additions.set(v.tile,[]);additions.get(v.tile).push({...v.fresh,previewSessionCents:Math.round(v.expectedSimulation*100)});
 liveEvidence.set(v.id,{id:v.id,lotReceipt:v.lotReceipt,rawSha256:v.sourceRawSha256,observedAt:v.observedAt,offerSha256:sha(exactPrice(v.fresh)),validatedStatus:x.source.status});
}
const browserRun=true;
const reviewDir='candidate-browser-review';
if(browserRun)mkdirSync(reviewDir+'/tiles',{recursive:true});
const changed=[],rollback=[],previewSamples=[],workingTiles=new Map();
let existing=0,stagedCount=0;
for(const f of tiles){
 const before=pinned(f);
 workingTiles.set(f,before);
 const original=JSON.parse(gunzipSync(before));
 existing+=original.emspOffers.length;
 for(const o of original.emspOffers)for(const id of o.evseIds??[])baselineOfferSet.add(n(id));
 const newOffers=additions.get(f.slice(overlay.length))??[];
 if(!newOffers.length)continue;
 const materialized={...original,emspOffers:[...original.emspOffers,...newOffers]};
 assert.deepEqual(materialized.emspOffers.slice(0,original.emspOffers.length),original.emspOffers);
 const stage=gzipSync(JSON.stringify(materialized));
 assert.deepEqual(JSON.parse(gunzipSync(stage)).emspOffers,materialized.emspOffers);
 changed.push({tile:f,before:sha(before),after:sha(stage),appended:newOffers.length});
 stagedCount+=newOffers.length;
 workingTiles.set(f,stage);
 if(browserRun)writeFileSync(reviewDir+'/tiles/'+f.slice(overlay.length),stage);
 rollback.push({path:f,before,afterSha:sha(stage)});
 for(const o of newOffers){
   if(previewSamples.length<5)previewSamples.push(o);
 }
}
for(const [tile,rows] of additions)if(!tiles.includes(overlay+tile)){
  for(const x of rows)assert.equal(x.metadata.previewOnly,true);
  increase(out.control,'new_tile_held_no_manifest_expansion');
}
const localRows=[...additions.values()].flat();
assert.equal(new Set(localRows.map(o=>n(o.evseIds[0]))).size,localRows.length);
assert(localRows.every(o=>!baselineOfferSet.has(n(o.evseIds[0]))));
assert.equal(existing+stagedCount,existing+changed.reduce((z,c)=>z+c.appended,0));
assert.equal(changed.length,rollback.length);
for(const r of rollback){assert.equal(sha(workingTiles.get(r.path)),r.afterSha,'staged object changed');workingTiles.set(r.path,r.before);}
assert.equal(workingTiles.size,tiles.length);
for(const path of tiles)assert.equal(sha(workingTiles.get(path)),sha(pinned(path)),'rollback mismatch');
if(browserRun){
 const innerPath=overlay+'manifest.json';const inner=JSON.parse(pinned(innerPath));
 const revised=structuredClone(dataManifest);
 for(const c of changed){
  const file=c.tile.slice(overlay.length),t=inner.tiles.find(t=>t.file===file);
  assert(t&&t.sha256===c.before,'inner tile anchor');
  t.sha256=c.after;t.count+=c.appended;t.bytes=readFileSync(reviewDir+'/tiles/'+file).length;
  revised.files[c.tile]=c.after;
 }
 const innerBytes=changed.length?Buffer.from(JSON.stringify(inner)):pinned(innerPath);revised.files[innerPath]=sha(innerBytes);
 const outerBytes=changed.length?Buffer.from(JSON.stringify(revised)):readFileSync(process.argv[3]+'/data-manifest.json');
 if(!changed.length)assert.equal(sha(outerBytes),p.manifestSha256,'unchanged outer must retain exact current manifest');
 const modified=Object.keys(revised.files).filter(k=>revised.files[k]!==dataManifest.files[k]);
 assert.equal(modified.length,changed.length+(changed.length?1:0));assert(modified.every(k=>k.startsWith(overlay)));
 writeFileSync(reviewDir+'/inner.json',innerBytes);
 writeFileSync(reviewDir+'/outer.json',outerBytes);
 writeFileSync(reviewDir+'/current.json',JSON.stringify({...p,manifestSha256:sha(outerBytes)}));
 writeFileSync(reviewDir+'/baseline-current.json',JSON.stringify(p));
 writeFileSync(reviewDir+'/spots.json',JSON.stringify(out.newActiveExamples));
}
const browserFixtures={source:'pinned-deployed-pricing-engine',previewOnly:true,sessions:cases,
  positive:previewSamples.map(o=>({offer:o,expect:cases.map(s=>engine.evaluateOffer(o,s).totalEur)})),
  control:[{offer:{id:'local-control-missing-tariff',pricing:{}},complete:false}]};
writeFileSync('verified-replacement-inputs-local.json',JSON.stringify({schema:'data-lab/ev-fr-native-national-delta/v2',publication:false,lot:offset,lotReceipt:targetReceipt,origin:verifiedOrigin,rows:verifiedReplacementInputs,additions:verifiedAdditions}));
writeFileSync('local-tcc-engine-fixtures.json',JSON.stringify(browserFixtures,null,2));
if(liveClock){
 const rows=localRows.map(o=>liveEvidence.get(n(o.evseIds[0]))??liveEvidence.get(o.evseIds[0]));
 assert(rows.every(Boolean));rows.sort((a,b)=>a.id.localeCompare(b.id));
 assert(rows.length<=1000&&stagedCount<=rows.length,'unsafe expansion');
 const observations=rows.map(o=>o.observedAt).sort();
 const origin={...verifiedOrigin};
 // Keep this deliberately incompatible with the protected admission schema.
 writeFileSync('ev-fr-native-dossier-non-promotable.json',JSON.stringify({
  schema:'data-lab/ev-fr-native-national-dossier/v2',decision:'qualification-only',historicalClock:false,
  admitted:false,publication:false,checkedAt:new Date(now).toISOString(),
  evidence:EVIDENCE_PATH,country:'FR',provider:'Electroverse',count:rows.length,lot:offset,lotSites:targetIds.size,lotReceipt:targetReceipt,
  earliestObservedAt:observations[0]??null,latestObservedAt:observations.at(-1)??null,
  productionRevision:p.revision,origin,reviewRowsSha256:sha(exactPrice(rows)),
  overlayManifestSha256:sha(readFileSync(reviewDir+'/inner.json'))
 }));
}
console.log(JSON.stringify({identityCensus:result.counts,strictIdentityCensus:result.strictCounts,liveClock,lot:offset,lotReceipt:targetReceipt,lotSites:targetIds.size,scope:'non-promotable local qualification',parserBlob:sha(establishedSource),
  engineSha:sha(engineFile),inputIdentityCandidates:found.length,baselineOffers:existing,overlayTiles:tiles.length,
  previews:localRows.length,stagedCount,changedTileCount:changed.length,exactRollbackTileCount:rollback.length,
  changedNonElectroverseFiles:0,changedExistingOffers:0,allOtherSourcesUntouched:true,imported:false,publication:false,
  g5ExplicitProviderOperatorProof:false,historicalDraft,draftCounts,officialAdmission:false,exactWholeGridFingerprintsMatching:equivalentGridFingerprint.length,differingExisting,heldRuntime,groupStats,aliasStats,unknownStats,...out},null,2));

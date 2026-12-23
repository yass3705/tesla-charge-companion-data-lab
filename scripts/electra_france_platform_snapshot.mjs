import fs from 'node:fs/promises';
import fss from 'node:fs';
import zlib from 'node:zlib';
import crypto from 'node:crypto';
import path from 'node:path';

const OUT=process.argv[2]||'data/platforms/electra/france';
const NATIONAL=process.argv[3]||'data/national/france-irve-static-v9/all.json.gz';
const ASSOCIATIONS=process.argv[4]||'data/platforms/electra/irve-associations-batch-01.json';
const ASSOCIATION_DIR=process.argv[5]||'data/platforms/electra/irve-association-batches';
const VERIFIED_APP_LINKS=process.argv[6]||'data/platforms/electra/verified-app-evse-tariff-map.json';
const URL='https://emsp.go-electra.com/graphql';
const PAGE_SIZE=100,CONCURRENCY=8,MAX_RETRIES=5,TILE=.5;
await fs.mkdir(OUT,{recursive:true});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const norm=x=>String(x??'').trim().toUpperCase().replace(/[^A-Z0-9]/g,'');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const round=(x,d=6)=>Number(Number(x).toFixed(d));
const weekdays={SUNDAY:0,MONDAY:1,TUESDAY:2,WEDNESDAY:3,THURSDAY:4,FRIDAY:5,SATURDAY:6};

const Q=`query Rich($limit:Int,$offset:Int){locations(limit:$limit,offset:$offset){totalCount items{
 id name address city postalCode country coordinates{latitude longitude} connectorTypes maxPower
 cpo{name} operator{name}
 evses{id status physicalReference evseId}
 chargeTariffs{
  chargeTariffId currency currentPricePerKwh
  elements{
   restrictions{dayOfWeek startTime endTime minDuration maxDuration startDate endDate minKwh maxKwh minPower maxPower}
   priceComponents{type price}
  }
 }
}}}`;

// Source-specific soft deadline; request concurrency and retry delays stay unchanged.
const acquisitionDeadline=performance.now()+75*60*1000;
const remainingMs=()=>Math.max(0,Math.ceil(acquisitionDeadline-performance.now()));
const deadlineResult=offset=>({offset,status:0,data:null,reason:'electra_collection_deadline'});
let providerStop=null;
// Only fixed categories and numeric HTTP statuses are retained, never response bodies.
const failureCounts=new Map();
function recordFailure(category,status){
  const key=category+':'+(Number.isInteger(status)&&status>=100&&status<=599?status:0);
  failureCounts.set(key,(failureCounts.get(key)||0)+1);
}
function emitFailureCounts(){for(const [key,count] of [...failureCounts].sort())console.error('TCC_ELECTRA_CENSUS='+key+':'+count);}
async function page(offset,attempt=1){
  if(providerStop)return providerStop;
  if(!remainingMs())return deadlineResult(offset);
  try{
    const r=await fetch(URL,{method:'POST',headers:{'content-type':'application/json','accept':'application/json','user-agent':'tcc-v9-electra-france-platform/1.0'},body:JSON.stringify({query:Q,variables:{limit:PAGE_SIZE,offset}}),signal:AbortSignal.timeout(Math.max(1,Math.min(30000,remainingMs())))});
    if([401,403,429].includes(r.status)){
      const retry=String(r.headers?.get('Retry-After')??'').trim();
      const delay=/^\d+$/.test(retry)?Number(retry):Date.parse(retry)-Date.now();
      const seconds=/^\d+$/.test(retry)?delay:Math.max(0,Math.ceil(delay/1000));
      providerStop??={offset,status:r.status,data:null,retryAfterSeconds:Number.isSafeInteger(seconds)&&seconds>=0?seconds:(r.status===429?900:null)};
      return providerStop;
    }
    if(providerStop)return providerStop;
    const text=await r.text();let json=null;try{json=JSON.parse(text)}catch{}
    if(r.status!==200||json?.errors?.length||!json?.data?.locations){
      if(!remainingMs())return deadlineResult(offset);
      if(attempt<MAX_RETRIES){await sleep(Math.min(700*2**(attempt-1),remainingMs()));return page(offset,attempt+1);}
      return {offset,reason:r.status!==200?'electra_page_failed':!json?'electra_invalid_json':json?.errors?.length?'electra_graphql_error':'electra_source_shape',status:r.status,data:null};
    }
    return {offset,error:null,status:r.status,data:json.data.locations};
  }catch(e){
    if(!remainingMs())return deadlineResult(offset);
      if(attempt<MAX_RETRIES){await sleep(Math.min(700*2**(attempt-1),remainingMs()));return page(offset,attempt+1);}
    return {offset,reason:e?.name==='TimeoutError'||e?.name==='AbortError'?'electra_transport_timeout':'electra_transport_error',status:0,data:null};
  }
}
function compatible(x){return (x?.connectorTypes??[]).some(v=>/combo|ccs|type.?2|schuko/i.test(String(v)));}
function componentKind(type){
  const t=String(type||'').toUpperCase();
  if(t==='ENERGY'||t.includes('CONSUMPTION'))return 'energy';
  if(t==='TIME')return 'time';
  if(t==='PARKING_TIME')return 'parking';
  if(t==='FLAT')return 'flat';
  if(t==='CONGESTION_TIME')return 'congestion';
  return '';
}
function compileTariff(t){
  const currency=String(t?.currency||'EUR').toUpperCase();
  const base={energy:0,time:0,parking:0,flat:0,congestion:0},windows=new Map(),duration=[],congestionBands=[];
  const unsupported=[];
  for(const el of t?.elements||[]){
    const rr=el?.restrictions||{},values={energy:0,time:0,parking:0,flat:0,congestion:0},present=new Set();
    for(const pc of el?.priceComponents||[]){
      const kind=componentKind(pc?.type),raw=Number(pc?.price);
      if(!kind||!Number.isFinite(raw)){unsupported.push(pc?.type||'unknown');continue;}
      let value=raw;if(kind==='time'||kind==='parking'||kind==='congestion')value/=60;
      values[kind]+=value;present.add(kind);
    }
    if(unsupported.length)return null;
    const start=rr.startTime||null,end=rr.endTime||null;
    const minDur=Number(rr.minDuration);
    const threshold=Number.isFinite(minDur)&&minDur>0?minDur/60:0;
    const days=Array.isArray(rr.dayOfWeek)&&rr.dayOfWeek.length?rr.dayOfWeek.map(x=>weekdays[x]).filter(Number.isInteger):null;
    // OCPI minDuration/maxDuration are seconds, not a reason to discard a valid
    // congestion component. Preserve the bounded rate and the user's SOC 80%
    // default; the runtime calculates the intersection of these conditions.
    if(present.has('congestion')&&(rr.minDuration!=null||rr.maxDuration!=null)){
      const min=rr.minDuration==null?0:Number(rr.minDuration);
      const max=rr.maxDuration==null?null:Number(rr.maxDuration);
      if(!Number.isFinite(min)||min<0||(max!=null&&(!Number.isFinite(max)||max<=min)))return null;
      congestionBands.push({min,max,rate:values.congestion,start,end,days});
      values.congestion=0;present.delete('congestion');
    }
    if(start||end){
      const key=`${start||'00:00'}|${end||'24:00'}|${(days||[]).join(',')}`;
      let w=windows.get(key);if(!w){w={values:{...base},present:new Set(),start:start||'00:00',end:end||'24:00',days};windows.set(key,w);}
      if(threshold>0){
        const surcharge=values.time+values.parking;
        if(surcharge>0){
          const kinds=['time','parking'].filter(k=>present.has(k)&&values[k]>0);
          const kind=kinds.length===1&&rr.maxDuration==null&&!present.has('flat')?(kinds[0]==='time'?'TIME':'PARKING_TIME'):null;
          duration.push({threshold,rate:surcharge,start:w.start,end:w.end,days,kind});
        }
      }else for(const k of present){w.values[k]+=values[k];w.present.add(k);}
    }else if(threshold>0){
      const surcharge=values.time+values.parking;
      if(surcharge>0){
        const kinds=['time','parking'].filter(k=>present.has(k)&&values[k]>0);
        const kind=kinds.length===1&&rr.maxDuration==null&&!present.has('flat')?(kinds[0]==='time'?'TIME':'PARKING_TIME'):null;
        duration.push({threshold,rate:surcharge,kind});
      }
    }else for(const k of present)base[k]+=values[k];
  }
  if(base.energy===0&&Number.isFinite(Number(t?.currentPricePerKwh)))base.energy=Number(t.currentPricePerKwh);
  const rule=(scope,start,end,r,days=null,after=null)=>({
    scope,start,end,billing:r.energy>0?'kwh':r.time>0?'minute':'kwh',currency,
    pricePerKwh:round(r.energy),chargePerMinute:round(r.time),connectionFee:round(r.flat),idlePerMinute:round(r.parking),
    congestionTimePerMinute:round(r.congestion),congestionStartSoc:80,congestionThresholdSource:'default_soc80',
    ocpiCongestionDurationBands:congestionBands
      .filter(x=>scope==='allDay'?!x.start:x.start===start&&x.end===end)
      .map(x=>[x.min,x.max,round(x.rate)]),
    afterMinutesRate:after?round(after.rate):0,afterMinutesThreshold:after?Math.round(after.threshold):0,
    afterMinutesComponent:after?.kind||null,days,ocpiDurationBands:[]
  });
  const baseCandidates=duration.filter(x=>!x.start).sort((a,b)=>a.threshold-b.threshold);
  const baseAfter=baseCandidates.length===1?baseCandidates[0]:baseCandidates.length?{...baseCandidates[0],kind:null}:null;
  const rules=[rule('allDay','00:00','24:00',base,null,baseAfter)];
  for(const w of windows.values()){
    const r={...base};for(const k of w.present)r[k]=w.values[k];
    const matches=duration.filter(x=>x.start===w.start&&x.end===w.end).sort((a,b)=>a.threshold-b.threshold);
    const after=matches.length===1?matches[0]:matches.length?{...matches[0],kind:null}:null;
    rules.push(rule('timeWindow',w.start,w.end,r,w.days,after));
  }
  return {type:'rules',rules};
}
function signature(p){return JSON.stringify(p);}
function tileId(lat,lon){const a=Math.floor(lat/TILE),b=Math.floor(lon/TILE);return `t_${a}_${b}`;}

const nationalRows=JSON.parse(zlib.gunzipSync(fss.readFileSync(NATIONAL)).toString('utf8'));
const verifiedEvidence=JSON.parse(fss.readFileSync(VERIFIED_APP_LINKS,'utf8'));
if(verifiedEvidence.schemaVersion!==1||!Array.isArray(verifiedEvidence.verifiedLinks))throw new Error('Invalid verified Electra EVSE evidence ledger');
const verifiedByLocation=new Map();
for(const x of verifiedEvidence.verifiedLinks){
 if(verifiedByLocation.has(String(x.locationId)))throw new Error('Duplicate verified Electra location');
 if(!Array.isArray(x.mappings)||!x.mappings.length)throw new Error('Verified location without EVSE mappings');
 verifiedByLocation.set(String(x.locationId),x);
}
// Exclude legacy unsupported connector groups even before a national rebuild.
function supportedIrveConnectorGroup(cfg){
 return /^IRVE\s*·\s*(?:EF|Type\s*2|CCS)(?=\s|$)/i.test(String(cfg?.[1]||''));
}
const nationalEvse=new Set(),nationalPowerByEvse=new Map(),nationalKindsByEvse=new Map();
for(const row of nationalRows)for(const cfg of row?.[8]||[]){
 if(!supportedIrveConnectorGroup(cfg))continue;
 for(const id of Array.isArray(cfg?.[6])?cfg[6]:[]){
  const key=norm(id),power=Number(cfg?.[3]);
  nationalEvse.add(key);
  if(!nationalKindsByEvse.has(key))nationalKindsByEvse.set(key,new Set());
  nationalKindsByEvse.get(key).add(String(cfg?.[2]||'').toUpperCase());
  if(Number.isFinite(power)&&power>0){
    const old=nationalPowerByEvse.get(key);
    nationalPowerByEvse.set(key,old==null?power:old===power?power:null);
  }
 }
}
// In a location with several distinct tariffs, only an explicit exclusive
// minPower/maxPower restriction proves which EVSE may use which tariff.
// Absent such a discriminator, do not guess a tariff from the station name.
function powerScope(t){
  const elements=t?.elements||[];
  if(!elements.length)return null;
  const scopes=elements.map(e=>{
    const r=e?.restrictions||{},min=r.minPower==null?null:Number(r.minPower),max=r.maxPower==null?null:Number(r.maxPower);
    if(min==null&&max==null)return null;
    if(min!=null&&(!Number.isFinite(min)||min<0))return null;
    if(max!=null&&(!Number.isFinite(max)||max<=0))return null;
    return {min:min??0,max:max??Infinity};
  });
  if(scopes.some(x=>!x))return null;
  const min=Math.max(...scopes.map(x=>x.min)),max=Math.min(...scopes.map(x=>x.max));
  return min<=max?{min,max}:null;
}

const PD_AC_DC_TARIFF_IDS=new Map([
 ['9d3380b6-bfef-4f52-a50e-11f72cff552c',0.49],
 ['6f46ce9f-5f71-4266-a07e-0e07231670d9',0.62],
 ['deb8f441-4306-4735-9990-3165dbeefffc',0.62]
]);
function matchPowerdotAcDcFamily(loc,tariffs,compiled,associatedIds,identityMode){
 if(identityMode!=='exact_national_irve_evse')return null;
 if(/garage|concession|concessionnaire|centre auto|automobile|porsche|mercedes|bmw|audi|citro[eë]n|peugeot|renault|volkswagen|ford|toyota|hyundai|kia|opel|nissan/i.test(String(loc.name||'')))return null;
 if(tariffs.length<2||tariffs.length>3||tariffs.length!==compiled.length)return null;
 const byRate=new Map();
 for(let i=0;i<tariffs.length;i++){
   const t=tariffs[i],price=PD_AC_DC_TARIFF_IDS.get(String(t.chargeTariffId||''));
   if(price==null||!(t.elements||[]).length)return null;
   for(const e of t.elements){
     if(Object.values(e.restrictions||{}).some(v=>v!=null&&v!==''&&(!Array.isArray(v)||v.length)))return null;
     if((e.priceComponents||[]).length!==1)return null;
     const component=e.priceComponents[0];
     if(component.type!=='ENERGY'||Math.abs(Number(component.price)-price)>1e-6)return null;
   }
   if(!byRate.has(price))byRate.set(price,[]);
   byRate.get(price).push(compiled[i]);
 }
 if(byRate.size!==2||!byRate.has(0.49)||!byRate.has(0.62))return null;
 // Identical 0.62 source IDs are economically one price only when their full
 // compiled fee, schedule and restriction signatures are identical.
 for(const group of byRate.values())if(new Set(group.map(signature)).size!==1)return null;
 const expected=[...new Set((loc.evses||[]).map(e=>norm(e.evseId)).filter(Boolean))];
 const matched=new Set(associatedIds.map(norm));
 if(!expected.length||expected.length!==matched.size||expected.some(id=>!matched.has(id)))return null;
 const assignments=new Map();
 let statusExcluded=0;
 for(const evse of loc.evses||[]){
   const id=norm(evse.evseId),kinds=nationalKindsByEvse.get(id),power=nationalPowerByEvse.get(id);
   if(!kinds||kinds.size!==1||!(power>0))return null;
   const kind=[...kinds][0];
   if(kind!=='AC'&&kind!=='DC')return null;
   const status=String(evse.status||'').toUpperCase().replace(/[_\s-]/g,'');
   if(!['AVAILABLE','OCCUPIED','CHARGING','BUSY'].includes(status)){statusExcluded++;continue;}
   assignments.set(id,byRate.get(kind==='AC'?0.49:0.62)[0]);
 }
 if(!assignments.size)return null;
 return {assignments,statusExcluded};
}

function failProviderStop(){
  if(!providerStop)return;
  if(providerStop.retryAfterSeconds!==null)console.error('TCC_ELECTRA_RETRY_AFTER_SECONDS='+providerStop.retryAfterSeconds);
  recordFailure(pageFailure(providerStop),providerStop.status);
  failureCode(pageFailure(providerStop));
}
function failureCode(code){
  const allowed=new Set(['electra_rate_limited','electra_access_denied','electra_transport_error','electra_pagination_total','electra_page_incomplete','electra_page_failed','electra_source_shape','electra_collection_deadline','electra_identity_drift_partial']);
  if(!allowed.has(code))throw new Error('Unexpected collector failure category');
  emitFailureCounts();
  console.error('TCC_ELECTRA_FAILURE='+code);
  throw new Error('Electra collection refused: '+code);
}
function pageFailure(result){
  return result.reason==='electra_collection_deadline'?'electra_collection_deadline':result.status===429?'electra_rate_limited':[401,403].includes(result.status)?'electra_access_denied':result.status===0?'electra_transport_error':result.status===200?'electra_source_shape':'electra_page_failed';
}
const first=await page(0);failProviderStop();if(!first.data){recordFailure(first.reason||pageFailure(first),first.status);failureCode(pageFailure(first));}
const initialTotal=first.data.totalCount;
if(!Number.isSafeInteger(initialTotal)||initialTotal<0){recordFailure('electra_pagination_total',200);failureCode('electra_pagination_total');}
// A live inventory counter can change during traversal. A small variation
// is not itself a failed page; prove coverage through offsets, page shape,
// and globally unique source location identifiers before treating it as complete.
const maxDrift=Math.max(2,Math.ceil(initialTotal*0.001));
let minObserved=initialTotal,maxObserved=initialTotal,totalPages=Math.ceil(initialTotal/PAGE_SIZE);
const locations=[],failures=[],ids=new Set(),offsetCounts=new Map();
let duplicateIds=0;
const duplicated=new Set();
const partialFile=path.join(OUT,'partial-source-locations.json.gz');
let checkpointPageCount=0,lastCheckpointAt=performance.now();
function writeCheckpoint(reason,force=false){
  if(!offsetCounts.size)return;
  if(!force&&checkpointPageCount&&offsetCounts.size-checkpointPageCount<250&&performance.now()-lastCheckpointAt<60000)return;
  const partialLocations=locations.filter(x=>!duplicated.has(String(x.id).trim()));
  const partial={schemaVersion:1,country:'FR',mode:'partial_non_publishable',checkpointReason:reason,generatedAt:new Date().toISOString(),querySha256:sha(Q),coverage:{initialTotal,minObserved,maxObserved,terminalTotal:offsetCounts.get((Math.max(1,totalPages)-1)*PAGE_SIZE)??null,uniqueLocations:ids.size,pagesRead:offsetCounts.size,pagesExpected:Math.max(1,totalPages),duplicates:duplicateIds,completedOffsets:[...offsetCounts.keys()].sort((a,b)=>a-b)},locations:partialLocations};
  // Atomic replace; termination during a write leaves the previous complete checkpoint.
  const temporary=partialFile+'.tmp';
  fss.writeFileSync(temporary,zlib.gzipSync(Buffer.from(JSON.stringify(partial)),{level:6}));
  fss.renameSync(temporary,partialFile);
  checkpointPageCount=offsetCounts.size;lastCheckpointAt=performance.now();
}
function rejectPage(code,detail,status=200){recordFailure(detail||code,status);failures.push({code});}
function acceptPage(data,offset){
  const count=data.totalCount;
  if(!Number.isSafeInteger(count)||count<0||Math.abs(count-initialTotal)>maxDrift){
    rejectPage('electra_pagination_total');return;
  }
  minObserved=Math.min(minObserved,count);maxObserved=Math.max(maxObserved,count);
  totalPages=Math.ceil(maxObserved/PAGE_SIZE);
  if(offsetCounts.has(offset)){rejectPage('electra_pagination_total','electra_duplicate_offset');return;}
  const items=data.items;
  if(!Array.isArray(items)||items.length!==Math.max(0,Math.min(PAGE_SIZE,count-offset))){
    rejectPage('electra_page_incomplete');return;
  }
  offsetCounts.set(offset,count);
  for(const x of items){
    const id=typeof x?.id==='string'||typeof x?.id==='number'?String(x.id).trim():'';
    if(!id){rejectPage('electra_pagination_total','electra_invalid_identity');continue;}
    if(ids.has(id)){duplicateIds++;duplicated.add(id);continue;}
    ids.add(id);
    if(x?.country==='FR'&&compatible(x))locations.push(x);
  }
  writeCheckpoint('in_progress');
}
acceptPage(first.data,0);
let next=1;
async function worker(){while(!providerStop&&remainingMs()&&next<totalPages){const i=next++;
  const r=await page(i*PAGE_SIZE);
  if(!r.data){if(!providerStop)rejectPage(pageFailure(r),r.reason,r.status);}
  else acceptPage(r.data,i*PAGE_SIZE);
  if(i%250===0)console.log(`Electra ${i}/${totalPages}, FR=${locations.length}, failures=${failures.length}`);
}}
await Promise.all(Array.from({length:CONCURRENCY},worker));
if(providerStop)writeCheckpoint('provider_refusal',true);
failProviderStop();
if(!remainingMs()&&next<totalPages)rejectPage('electra_collection_deadline','electra_collection_deadline',0);
if(duplicateIds){failureCounts.set('electra_duplicate_location:200',duplicateIds);failures.push({code:'electra_pagination_total'});}
const expectedOffsets=Math.max(1,totalPages);
const terminalOffset=(expectedOffsets-1)*PAGE_SIZE;
const total=offsetCounts.get(terminalOffset);
const contiguous=offsetCounts.size===expectedOffsets&&Array.from({length:expectedOffsets},(_,i)=>offsetCounts.has(i*PAGE_SIZE)).every(Boolean);
if(!contiguous||ids.size!==total){rejectPage('electra_pagination_total','electra_coverage_gap');}
console.error('TCC_ELECTRA_COVERAGE='+[initialTotal,minObserved,maxObserved,total??0,ids.size,offsetCounts.size,totalPages].join(':'));
if(failures.length){
  // A full offset traversal with only a small live identity drift is a
  // reviewable partial, not a transport failure or a stable snapshot.
  const onlyIdentityDrift=contiguous&&[...failureCounts.keys()].every(k=>k==='electra_duplicate_location:200'||k==='electra_coverage_gap:200');
  const smallIdentityDrift=onlyIdentityDrift&&Number.isSafeInteger(total)&&duplicateIds<=maxDrift&&Math.abs(ids.size-total)<=maxDrift;
  writeCheckpoint(smallIdentityDrift?'identity_drift_partial':failures.some(r=>r.code==='electra_collection_deadline')?'collection_deadline':'coverage_incomplete',true);
  if(smallIdentityDrift)failureCode('electra_identity_drift_partial');
  const codes=failures.map(r=>r.code);
  failureCode(['electra_access_denied','electra_rate_limited','electra_collection_deadline','electra_transport_error','electra_page_incomplete','electra_pagination_total','electra_source_shape','electra_page_failed'].find(x=>codes.includes(x)));
}
writeCheckpoint('collection_finished_unvalidated',true);
const coverage={mode:minObserved===maxObserved?'stable':'reconciled',initialTotal,minObserved,maxObserved,terminalTotal:total,uniqueLocations:ids.size,pagesRead:offsetCounts.size,maxDrift};

const associationDocuments=[JSON.parse(fss.readFileSync(ASSOCIATIONS,'utf8'))];
let associationPartFiles=[];
try{associationPartFiles=(await fs.readdir(ASSOCIATION_DIR)).filter(name=>name.endsWith('.json')).sort();}
catch(error){if(error?.code!=='ENOENT')throw error;}
for(const file of associationPartFiles)associationDocuments.push(JSON.parse(fss.readFileSync(path.join(ASSOCIATION_DIR,file),'utf8')));
if(associationDocuments.some(doc=>doc.schemaVersion!==1||doc.status!=='curated_location_associations'||!Array.isArray(doc.associations)))throw new Error('Invalid curated IRVE association document');
const curatedAssociations=new Map();
for(const doc of associationDocuments)for(const association of doc.associations){
  const id=String(association[0]);
  if(curatedAssociations.has(id))throw new Error('Duplicate Electra location in curated IRVE associations: '+id);
  curatedAssociations.set(id,{association,document:doc});
}
const batchStats=new Map(associationDocuments.map(doc=>[doc.batch,{applied:0,conflicts:0}]));
const exactClaims=new Map();
for(const loc of locations)for(const evse of loc.evses||[]){
  const id=norm(evse?.evseId);
  if(!id||!nationalEvse.has(id))continue;
  if(!exactClaims.has(id))exactClaims.set(id,new Set());
  exactClaims.get(id).add(String(loc.id));
}

const tiles=new Map(),residualLocations=[],reasons={},cpoSummary=new Map(),stats={powerdotAcDcFamilyLocations:0,powerdotAcDcFamilyEvse:0,powerdotAcDcFamilyExcludedStatuses:0,franceCompatibleLocations:locations.length,locationsWithNationalEvse:0,curatedLocationAssociations:0,manualAssociationConflicts:0,publishedLocations:0,publishedEvseIds:0,publishedOffers:0,verifiedAppLocations:0,verifiedAppEvseOffers:0};
for(const x of locations){
  const cpo=String(x.cpo?.name||'CPO inconnu');
  if(!cpoSummary.has(cpo))cpoSummary.set(cpo,{cpo,totalCompatibleLocations:0,locationsWithNationalEvse:0,curatedLocationAssociations:0,matchedEvseIds:0,publishedLocations:0,publishedEvseIds:0,rejected:{}});
  const cs=cpoSummary.get(cpo);cs.totalCompatibleLocations++;
  const reject=reason=>{reasons[reason]=(reasons[reason]||0)+1;cs.rejected[reason]=(cs.rejected[reason]||0)+1;residualLocations.push({electraLocationId:String(x.id),name:x.name||null,address:x.address||null,city:x.city||null,postalCode:x.postalCode||null,country:x.country||null,coordinates:x.coordinates||null,connectorTypes:x.connectorTypes||[],maxPower:x.maxPower??null,cpo,operator:x.operator?.name||null,reason,evses:(x.evses||[]).map(e=>({id:e.id||null,evseId:e.evseId||null,status:e.status||null,physicalReference:e.physicalReference||null}))});};
  const exact=[...new Set((x.evses||[]).map(e=>e?.evseId).filter(Boolean).filter(id=>nationalEvse.has(norm(id))))];
  const associationMatch=curatedAssociations.get(String(x.id));
  const override=associationMatch?.association,associationDocument=associationMatch?.document;
  let associatedIds=exact,identityMode='exact_national_irve_evse',associationEvidence=null;
  if(!exact.length&&override){
    const legacyShape=Array.isArray(override[1]);
    const idsIndex=legacyShape?1:2,distanceIndex=legacyShape?2:3,similarityIndex=legacyShape?3:4;
    const overrideCpo=legacyShape?String(associationDocument.cpo||''):String(override[1]||'');
    const candidateIds=Array.isArray(override[idsIndex])?[...new Set(override[idsIndex].map(String))]:[];
    const evidenceValid=Number.isFinite(Number(override[distanceIndex]))&&Number(override[distanceIndex])<=15&&Number(override[similarityIndex])>=.70;
    const exactConflict=candidateIds.some(id=>[...(exactClaims.get(norm(id))||[])].some(owner=>owner!==String(x.id)));
    const cpoValid=overrideCpo===cpo&&associationDocument.status==='curated_location_associations';
    const idsValid=candidateIds.length>0&&candidateIds.every(id=>nationalEvse.has(norm(id)));
    if(cpoValid&&idsValid&&evidenceValid&&!exactConflict){
      associatedIds=candidateIds;identityMode='curated_irve_location';
      associationEvidence={batch:associationDocument.batch,distanceMeters:Number(override[distanceIndex]),nameAddressSimilarity:Number(override[similarityIndex])};
      stats.curatedLocationAssociations++;cs.curatedLocationAssociations++;
      const batchStat=batchStats.get(associationDocument.batch);if(batchStat)batchStat.applied++;
    }else{
      stats.manualAssociationConflicts++;
      const batchStat=batchStats.get(associationDocument.batch);if(batchStat)batchStat.conflicts++;
      if(exactConflict){reject('manual_irve_association_conflict');continue;}
    }
  }
  if(!associatedIds.length){reject('no_national_evse');continue;}
  stats.locationsWithNationalEvse++;cs.locationsWithNationalEvse++;cs.matchedEvseIds+=associatedIds.length;
  const compiled=(x.chargeTariffs||[]).map(compileTariff);
  // Electra's own app tariff is fixed at session start (official price terms,
  // go-electra.com/fr/price). This is NOT an assumption about partner CPOs
  // sold through Electra eMSP, which may set different charging conditions.
  if(cpo==='Electra')for(const pricing of compiled){
    if(!pricing)continue;
    pricing.priceSelectionBasis='session_start_local_time';
    pricing.tariffStartLockEvidence='electra_official_2026-10-10';
    for(const rule of pricing.rules||[])rule.electraCongestionPolicy={requiresSaturation:true,startsAtSoc:80,graceMinutes:5,rateEurPerMinute:0.40,capEur:50,dcOnly:true};
  }
  if(!compiled.length){reject('no_tariff');continue;}
  if(compiled.some(v=>!v)){reject('unsupported_tariff');continue;}
  const uniq=[...new Map(compiled.map(v=>[signature(v),v])).values()];
  const assigned=new Map(),tariffs=x.chargeTariffs||[];
  const manual=verifiedByLocation.get(String(x.id));
  let familyUsed=false;
  if(manual){
    let invalid=manual.cpo!==cpo||manual.locationName!==x.name;
    const seen=new Set();
    for(const proof of manual.mappings){
      const key=norm(proof.evseId);
      const ids=associatedIds.filter(id=>norm(id)===key);
      const power=nationalPowerByEvse.get(key);
      const tariffIndexes=tariffs.map((t,i)=>t.chargeTariffId===proof.chargeTariffId?i:-1).filter(i=>i>=0);
      if(seen.has(key)||ids.length!==1||!(power>0)||Math.abs(power-Number(proof.powerKw))>0.01||tariffIndexes.length!==1){invalid=true;break;}
      const i=tariffIndexes[0],t=tariffs[i];
      const allComponents=(t.elements||[]).flatMap(e=>e.priceComponents||[]);
      const energy=allComponents.filter(p=>p.type==='ENERGY').map(p=>Number(p.price));
      const kinds=[...new Set(allComponents.map(p=>String(p.type)))].sort();
      const expected=[...(proof.components||[])].sort();
      if(!energy.length||energy.some(v=>!Number.isFinite(v)||Math.abs(v-Number(proof.rateEurPerKwh))>0.0001)||
         kinds.length!==expected.length||kinds.some((v,j)=>v!==expected[j])){invalid=true;break;}
      assigned.set(key,compiled[i]);seen.add(key);
    }
    if(invalid||assigned.size!==manual.mappings.length){reject('verified_app_tariff_link_invalid');continue;}
  }else if(cpo==='Powerdot'&&
    (()=>{
      const matched=matchPowerdotAcDcFamily(x,tariffs,compiled,associatedIds,identityMode);
      if(!matched)return false;
      for(const [id,pricing] of matched.assignments)assigned.set(id,pricing);
      familyUsed=true;
      stats.powerdotAcDcFamilyLocations++;
      stats.powerdotAcDcFamilyEvse+=matched.assignments.size;
      stats.powerdotAcDcFamilyExcludedStatuses+=matched.statusExcluded;
      return true;
    })()){
    // Price attached to exact EVSE + proven AC/DC, never to station aggregate.
  }else if(uniq.length===1){
    for(const id of associatedIds)assigned.set(norm(id),uniq[0]);
  }else{
    const scopes=tariffs.map(powerScope);
    if(scopes.some(x=>!x)){reject('tariff_attribution_missing_evse_evidence');continue;}
    // Multiple non-identical tariffs at the same power are a real assignment
    // conflict; different powers are expected and do not conflict.
    let ambiguous=false;
    for(const id of associatedIds){
      const power=nationalPowerByEvse.get(norm(id));
      if(!(power>0)){ambiguous=true;break;}
      const matches=scopes.map((b,i)=>({b,i})).filter(({b})=>power>=b.min&&power<=b.max);
      if(matches.length!==1){ambiguous=true;break;}
      assigned.set(norm(id),compiled[matches[0].i]);
    }
    if(ambiguous){reject('same_power_tariff_assignment_ambiguous');continue;}
  }
  if((manual||familyUsed)&&assigned.size<associatedIds.length){
    const pending=(x.evses||[]).filter(e=>associatedIds.some(id=>norm(id)===norm(e.evseId))&&!assigned.has(norm(e.evseId)));
    const reason=manual?'verified_app_partial_attribution_pending':'powerdot_acdc_excluded_nonactive_evse';
    reasons[reason]=(reasons[reason]||0)+1;
    cs.rejected[reason]=(cs.rejected[reason]||0)+1;
    residualLocations.push({electraLocationId:String(x.id),name:x.name||null,address:x.address||null,
      city:x.city||null,postalCode:x.postalCode||null,country:x.country||null,coordinates:x.coordinates||null,
      connectorTypes:x.connectorTypes||[],maxPower:x.maxPower??null,cpo,operator:x.operator?.name||null,
      reason,evses:pending.map(e=>({id:e.id||null,evseId:e.evseId||null,status:e.status||null,
        physicalReference:e.physicalReference||null}))});
  }
  const lat=Number(x.coordinates?.latitude),lon=Number(x.coordinates?.longitude);
  if(!Number.isFinite(lat)||!Number.isFinite(lon)){reject('no_coordinates');continue;}
  const id=tileId(lat,lon);if(!tiles.has(id))tiles.set(id,[]);
  for(const pdc of associatedIds){
    const pricing=assigned.get(norm(pdc));
    if(!pricing)continue;
    const offer={
      id:`electra-platform:${x.id}:${norm(pdc)}`,provider:'Electra',countries:['FR'],
      currency:pricing.rules?.[0]?.currency||'EUR',priority:82,evseIds:[pdc],
      pricing,metadata:{verified:true,verifiedScope:'exact_evse',identityMode,associationEvidence,
      electraLocationId:String(x.id),nationalEvseId:pdc,cpo:x.cpo?.name||null,operator:x.operator?.name||null,
      source:identityMode==='exact_national_irve_evse'?'Electra eMSP GraphQL':'Electra eMSP GraphQL + curated national IRVE location crosswalk',
      tariffAttributionEvidence:manual?'user_electra_app_verified_per_power':familyUsed?'powerdot_verified_acdc_family_exact_evse_connector_kind':null,
      screenshotSha256:manual?.screenshotSha256??null}
    };
    tiles.get(id).push(offer);stats.publishedOffers++;
  }
  stats.publishedLocations++;stats.publishedEvseIds+=assigned.size;
  cs.publishedLocations++;cs.publishedEvseIds+=assigned.size;
  if(manual){stats.verifiedAppLocations++;stats.verifiedAppEvseOffers+=assigned.size;}
}
const manifestTiles=[];
for(const [id,offers] of [...tiles.entries()].sort((a,b)=>a[0].localeCompare(b[0]))){
  const payload={schemaVersion:1,country:'FR',emspOffers:offers};
  const gz=zlib.gzipSync(Buffer.from(JSON.stringify(payload)),{level:9});
  const file=`${id}.json.gz`;await fs.writeFile(path.join(OUT,file),gz);
  const [a,b]=id.slice(2).split('_').map(Number);
  manifestTiles.push({id,file,minLat:a*TILE,maxLat:(a+1)*TILE,minLon:b*TILE,maxLon:(b+1)*TILE,count:offers.length,bytes:gz.length,sha256:sha(gz)});
}
// Record which business fields were actually captured, without guessing
// undisclosed schema keys or reissuing any query. Raw documents stay unchanged.
const fieldSet=rows=>[...new Set(rows.flatMap(row=>row&&typeof row==='object'?Object.keys(row):[]))].sort();
const capturedEvses=locations.flatMap(x=>x.evses||[]);
const capturedTariffs=locations.flatMap(x=>x.chargeTariffs||[]);
const capturedElements=capturedTariffs.flatMap(x=>x.elements||[]);
const sourceBusinessFieldProof={
  querySha256:sha(Q),
  requestProjection:'existing reviewed GraphQL document; no additional provider fields requested',
  counts:{locations:locations.length,evses:capturedEvses.length,tariffs:capturedTariffs.length,elements:capturedElements.length},
  observed:{evse:fieldSet(capturedEvses),tariff:fieldSet(capturedTariffs),restriction:fieldSet(capturedElements.map(e=>e.restrictions)),component:fieldSet(capturedElements.flatMap(e=>e.priceComponents||[]))},
  explicitAttributionFieldsRequested:false,
  note:'Presence and explicit null are kept in source-locations; absence from the existing projection is not evidence that the upstream schema lacks a field.'
};
const sourceEvseCount=locations.reduce((n,x)=>n+(x.evses||[]).length,0);
const sourceGz=zlib.gzipSync(Buffer.from(JSON.stringify({schemaVersion:1,country:'FR',generatedAt:new Date().toISOString(),source:'Electra GraphQL compatible France locations',locations})),{level:9});
await fs.writeFile(path.join(OUT,'source-locations.json.gz'),sourceGz);
stats.sourceLocationCount=locations.length;
stats.sourceEvseCount=sourceEvseCount;
stats.retainedUnmatchedLocations=residualLocations.length;
const manifest={schemaVersion:1,dataset:'electra-france-platform-national-evse-overlay',generatedAt:new Date().toISOString(),source:{endpoint:URL,globalTotalCount:total,totalPages:Math.ceil(total/PAGE_SIZE),coverage},country:'FR',tileSizeDegrees:TILE,tileCount:manifestTiles.length,stats,rejected:reasons,cpoSummary:Object.fromEntries([...cpoSummary.entries()].sort((a,b)=>a[0].localeCompare(b[0]))),sourceBusinessFieldProof,sourceArchive:{file:'source-locations.json.gz',locationCount:locations.length,evseCount:sourceEvseCount,sha256:sha(sourceGz)},associationBatches:associationDocuments.map(doc=>({batch:doc.batch,cpoCounts:doc.cpoCounts||{},candidateCount:doc.candidateCount,ambiguousExcluded:doc.ambiguousExcluded||0,collisionExcluded:doc.collisionExcluded||0,applied:batchStats.get(doc.batch)?.applied||0,conflicts:batchStats.get(doc.batch)?.conflicts||0})),policy:{nationalFranceIsIdentityHub:true,exactNationalEvseOnly:false,acceptedIdentityModes:['exact_national_irve_evse','curated_irve_location'],curatedMatchRequiresValidatedDistanceNameAddressPowerAndConnectorEvidence:true,electroverseDependency:false,heterogeneousLocationTariffsFailClosed:true,evseScopedTariffOffers:true,explicitDisjointPowerRestrictionRequiredForHeterogeneousTariffs:true,powerdotVerifiedAcDcFamilyScope:true,verifiedAppEvidenceForListedEVSEOnly:true,
    verifiedAppEvidenceDoesNotOverrideDirectCpo:true,verifiedAppMappingFailsClosedOnTariffChange:true,
    unsupportedComponentsFailClosed:true,overlayConservation:'all compatible source locations and EVSEs are retained in source-locations.json.gz; tiles contain only matched tariff enrichments'},tiles:manifestTiles};
await fs.writeFile(path.join(OUT,'manifest.json'),JSON.stringify(manifest,null,2)+'\n');
const residualGz=zlib.gzipSync(Buffer.from(JSON.stringify({schemaVersion:1,country:'FR',generatedAt:manifest.generatedAt,locations:residualLocations})),{level:9});
await fs.writeFile(path.join(OUT,'residuals.json.gz'),residualGz);
console.log(JSON.stringify(manifest,null,2));

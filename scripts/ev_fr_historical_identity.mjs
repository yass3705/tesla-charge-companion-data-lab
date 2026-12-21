// Read-only replay of the exact legacy base path plus an independently stricter
// diagnostic. No write path, provider transport, guessed identifier, or offer.
const CELL=.0025;
const token=x=>String(x??'').trim().toUpperCase().replace(/[^A-Z0-9]/g,'');
const full=x=>typeof x==='string'&&/^[a-zA-Z0-9*\s-]+$/.test(x)&&/^FR[A-Z0-9]{3}E[A-Z0-9]+$/.test(token(x));
const n=x=>String(x??'').normalize('NFKD').toUpperCase().replace(/[\u0300-\u036f]/g,'').replace(/[^A-Z0-9]/g,'');
const types=new Map([['IEC_62196_T2',['Type 2','AC']],['IEC_62196_T2_COMBO',['CCS','DC']],['CHADEMO',['CHAdeMO','DC']]]);
const finite=x=>Number.isFinite(x.lat)&&Number.isFinite(x.lon);
const cellKey=(lat,lon)=>Math.floor(lat/CELL)+':'+Math.floor(lon/CELL);
const inc=(x,v)=>x[v]=(x[v]??0)+1;
const mapPush=(map,k,v)=>{if(!map.has(k))map.set(k,[]);map.get(k).push(v)};
const sourceKey=(station,unit)=>JSON.stringify([String(station),String(unit)]);

export function hav(a,b){
  const R=6371000,p1=a.lat*Math.PI/180,p2=b.lat*Math.PI/180;
  const dp=(b.lat-a.lat)*Math.PI/180,dl=(b.lon-a.lon)*Math.PI/180;
  const h=Math.sin(dp/2)**2+Math.cos(p1)*Math.cos(p2)*Math.sin(dl/2)**2;
  return 2*R*Math.asin(Math.sqrt(h));
}
function gridify(items){
  const g=new Map();
  for(const x of items)mapPush(g,cellKey(x.lat,x.lon),x);
  return g;
}
function neighbors(point,grid,radiusM){
  const ci=Math.floor(point.lat/CELL),cj=Math.floor(point.lon/CELL),out=[];
  for(let di=-1;di<=1;di++)for(let dj=-1;dj<=1;dj++){
    for(const q of grid.get((ci+di)+':'+(cj+dj))||[]){
      const d=hav(point,q);if(d<=radiusM)out.push({q,d});
    }
  }
  out.sort((a,b)=>a.d-b.d); return out;
}
// Geospatial logic from Updater Test 683ee49f: same 50 m search,
// mutual nearest to 15 m, with both second-choice margins >=10 m.
export function spatialPairs(stations,locations){
  const sgrid=gridify(stations.filter(finite)),egrid=gridify(locations.filter(finite));
  const result=new Map();
  for(const s of stations){
    if(!finite(s))continue;
    const ns=neighbors(s,egrid,50),best=ns[0],second=ns[1]?.d??Infinity;
    if(!best||best.d>15||second-best.d<10)continue;
    const ens=neighbors(best.q,sgrid,50);
    if(ens[0]?.q.id!==s.id||(ens[1]?.d??Infinity)-best.d<10)continue;
    result.set(best.q.pk,{site:s.id,distance:best.d,firstMargin:second-best.d,
      secondMargin:(ens[1]?.d??Infinity)-best.d});
  }
  return result;
}

export function classifyStrict({source,point,oldRoute,sourceOwners,sourceConnectors,nationalOwners}){
  if(!oldRoute||oldRoute.site!==point?.site) return {state:'no-mutual-site'};
  if(!full(source.reference)||!full(point.id)||token(source.reference)!==token(point.id))
    return {state:'unsupported-full-identifier'};
  if(nationalOwners!==1||sourceOwners!==1) return {state:'owner-not-unique'};
  if(!n(source.operator)||n(source.operator)!==n(point.operator)) return {state:'operator-not-corroborated'};
  if(!finite(source)||!finite(point)||hav(source,point)>15) return {state:'current-detail-gps-drift'};
  const eligible=(sourceConnectors??[]).filter(c=>{
    const standard=c.standard?.name, type=types.get(standard);
    return type?.[0]===point.standard&&type[1]===point.current&&Number.isFinite(c.kilowatts)&&
      c.kilowatts>0&&c.kilowatts===point.power&&(!c.powerType||c.powerType===point.current);
  });
  if(eligible.length!==1) return {state:'connector-profile-not-unique'};
  return {state:'exact-identity-review-candidate',connector:eligible[0]};
}
export function replay({stations,locations,verified,published,historic,onCandidate=()=>{},includeUnit=()=>true}){
  const owners=new Map(), units=[];
  for(const site of stations)for(const p of site.points){
    const k=token(p.id);if(!k)continue;
    const list=owners.get(k)??new Map();
    mapPush(list,site.id,p);owners.set(k,list);
  }
  const route=spatialPairs(stations,locations);
  const claims=new Map();
  for(const entry of verified){
    const {id,detail}=entry;
    for(const {node:u} of detail.evses.edges){
      const k=token(u.physicalReference);
      const ix={station:id,unit:u.pk,reference:u.physicalReference,operator:detail.operator?.name, observedAt:entry.observedAt, country:detail.countryCode??null,
        operatorNumericIds:[detail.operatorId,detail.operator?.id].filter(x=>x!=null),
        lotReceipt:entry.nativeReceipt,sourceRawSha256:entry.nativeRawSha256,
        lat:detail.coordinates?.latitude,lon:detail.coordinates?.longitude,
        status:u.status,connectors:u.connectors.edges.map(x=>x.node),siteName:detail.name};
      units.push(ix);
      if(k){if(!claims.has(k))claims.set(k,new Set());claims.get(k).add(sourceKey(id,u.pk));}
    }
  }
  const counts={}, strictCounts={}, states={}, newStates={}, knownStates={}, examples=[], knownExamples=[];
  const sourceStations=new Set(verified.filter(x=>route.has(String(x.id))).map(x=>String(x.id)));
  const candidates=[], seenCandidates=new Set();
  for(const u of units){
    if(!includeUnit(u))continue;
    inc(counts,'sourceUnits');
    const station=route.get(String(u.station)), k=token(u.reference);
    if(!station){inc(counts,'noSpatialBinding');continue;}
    if(!k){inc(counts,'missingPhysicalReference');continue;}
    const global=owners.get(k);
    if(!global?.get(station.site)){inc(counts,'localExactMissing');continue;}
    if(global.size!==1){inc(counts,'nationalStationOwnershipAmbiguous');continue;}
    inc(counts,'legacyExactUnits');
    if(historic.get(String(u.station))?.has(k))inc(counts,'knownHistoricMapping');
    else inc(counts,'notInHistoricLocationMapping');
    const p0=global.get(station.site);
    // Duplicate metadata rows with different technical details must never
    // be used to guess the applicable type or power.
    const distinct=new Map(p0.map(p=>[JSON.stringify([p.id,p.operator,p.lat,p.lon,p.standard,p.current,p.power]),p]));
    if(distinct.size!==1){inc(strictCounts,'nationalPointProfileAmbiguous');continue;}
    const p=[...distinct.values()][0];
    const d=classifyStrict({source:u,point:p,oldRoute:station,nationalOwners:global.size,
      sourceOwners:claims.get(k)?.size,sourceConnectors:u.connectors});
    inc(strictCounts,d.state);
    if(d.state!=='exact-identity-review-candidate')continue;
    if(seenCandidates.has(k))throw Error('duplicate qualified target');
    seenCandidates.add(k);
    const previous=published.has(k);
    inc(counts,previous?'alreadyPublishedElectroversePdc':'newVsPinnedElectroversePdc');
    inc(states,u.status??'null');
    inc(previous?knownStates:newStates,u.status??'null');
    const priceEvidence=d.connector.priceComponents?.some(c=>c.__typename==='ConsumptionRate')===true;
    if(priceEvidence)inc(counts,previous?'alreadyPublishedPdcWithEnergyComponent':'newPdcWithEnergyComponent');
    const example={station:u.siteName,pdc:p.id,operator:p.operator,power:p.power,standard:p.standard,
      status:u.status,matchedMetres:Number(station.distance.toFixed(2)),priceEvidence};
    if(previous&&knownExamples.length<5)knownExamples.push(example);
    if(!previous&&examples.length<5)examples.push(example);
    candidates.push(k);
    const exposedAlternatives=['tariffs','prices','pricePlans','priceSchedules','subscriptionOffers']
      .some(k=>d.connector[k]!=null);
    const providerTariffGridCount=!exposedAlternatives&&d.connector.complexPricingDetail&&
      !Array.isArray(d.connector.complexPricingDetail)?1:0;
    onCandidate({id:k,point:p,source:u,connector:d.connector,previous,example,oldRoute:station,
      nationalOwners:global.size,sourceOwners:claims.get(k)?.size,aliases:[],
      providerTariffGridCount,sourceConnectorCount:u.connectors.length,reviewedExpectedNumericIds:[]});
  }
  return {scope:'identity-review-only',stationPairs:route.size,pilotStationPairs:sourceStations.size,
    publishedBaselinePdcCount:published.size,counts,strictCounts,states,newStates,knownStates,examples,knownExamples,
    uniqueStrictCandidates:candidates.length,admittedTariffs:0,imported:false,publication:false};
}

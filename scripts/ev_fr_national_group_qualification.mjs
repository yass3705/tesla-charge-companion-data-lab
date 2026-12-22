// Native group price scope only: same confirmed site/type/power and equal complete tariff policy.
// Never describes a source EVSE as a particular national PDC.
import {createHash} from 'node:crypto';
import {spatialPairs,hav} from './ev_fr_historical_identity.mjs';
import {operatorAlias} from './ev_fr_national_operator_alias.mjs';
import {qualifyGrid} from './ev_fr_pricing_qualification.mjs';
import assert from 'node:assert/strict';
export const GROUP='station-profile-tariff-equivalent-v2';
const n=x=>String(x??'').normalize('NFKD').toUpperCase().replace(/[^A-Z0-9]/g,'');
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const canon=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
function stable(x){
 if(typeof x==='number'){assert(Number.isFinite(x));return {'$number':(x===0?0:x).toFixed(6)};}
 if(Array.isArray(x))return x.map(stable);
 if(x&&typeof x==='object')return Object.fromEntries(Object.keys(x).sort().map(k=>[k,stable(x[k])]));
 return x;
}
export const proofDigest=x=>createHash('sha256').update(JSON.stringify(stable(x))).digest('hex');
const nameValid=x=>typeof x==='string'&&n(x).length>=3&&!['UNKNOWN','INCONNU','AUTRE','AUTRES','NA','NULL','DEFAULT','CHARGING','CHARGE'].includes(n(x));
const types={'IEC_62196_T2':['Type 2','AC'],'IEC_62196_T2_COMBO':['CCS','DC'],CHADEMO:['CHAdeMO','DC']};
const profile=c=>{const t=types[c.standard?.name];return t&&Number.isFinite(c.kilowatts)&&c.kilowatts>0&&(!c.powerType||c.powerType===t[1])?t.join('|')+'|'+c.kilowatts:null};
const pointProfile=p=>[p.standard,p.current,p.power].join('|');
const mapPush=(map,k,v)=>{if(!map.has(k))map.set(k,[]);map.get(k).push(v)};
const active=x=>['AVAILABLE','CHARGING'].includes(x);
const inc=(m,k)=>m[k]=(m[k]??0)+1;
const priceFields=['tariffs','prices','pricePlans','priceSchedules','subscriptionOffers'];
export function findNationalGroups({stations,locations,verified,targetIds,baseline}){
 const route=spatialPairs(stations,locations),bySite=new Map(stations.map(x=>[x.id,x])),owners=new Map(),claims=new Map();
 for(const site of stations)for(const p of site.points){
   const key=n(p.id);if(!key)continue;
   const by=owners.get(key)??new Map();by.set(canon([p.id,p.site,p.operator,p.lat,p.lon,p.standard,p.current,p.power]),p);owners.set(key,by);
 }
 for(const row of verified)for(const {node:u} of row.detail.evses.edges){
   const key=n(u.physicalReference);if(!key)continue;const set=claims.get(key)??new Set();set.add(JSON.stringify([String(row.id),String(u.pk)]));claims.set(key,set);
 }
 const groups=[],held={};
 for(const row of verified){
   if(!targetIds.has(String(row.id)))continue;
   const d=row.detail,site=bySite.get(route.get(String(row.id))?.site);
   if(!site||!nameValid(d.operator?.name)||!nameValid(site.operator)) {inc(held,'station_or_operator_not_confirmed');continue;}
   const sameOperator=n(d.operator.name)===n(site.operator),aliasOperator=!sameOperator&&operatorAlias(d.operator.name,site.operator,site.points.map(p=>p.id));
   if(!sameOperator&&!aliasOperator){inc(held,'station_or_operator_not_confirmed');continue;}
   const point={lat:d.coordinates?.latitude,lon:d.coordinates?.longitude};
   if(!Number.isFinite(point.lat)||!Number.isFinite(point.lon)||hav(point,site)>15||d.countryCode&&d.countryCode!=='FR'){inc(held,'detail_position_or_country_conflict');continue;}
   const source=new Map(),target=new Map(),omitted=new Set();
   for(const {node:u} of d.evses.edges){
     const c=u.connectors.edges.map(x=>x.node),p=c.map(profile);
     if(c.length===1&&p[0])mapPush(source,p[0],{u,c:c[0],ref:n(u.physicalReference)});
     else for(const k of p.filter(Boolean))omitted.add(k);
   }
   for(const p of site.points){
     const k=pointProfile(p),a=target.get(k)??new Map();a.set(n(p.id),p);target.set(k,a);
   }
   for(const [key,a] of source){
     const b=target.get(key);if(!b||a.length!==b.size||!a.length){inc(held,'station_profile_count_disagreement');continue;}
     if(omitted.has(key)||[...b.keys()].some(k=>!k||owners.get(k)?.size!==1)){inc(held,'ambiguous_target_or_omitted_source_profile');continue;}
     const refs=a.map(x=>x.ref).filter(Boolean);
     // Unresolved source references are not used as physical matches: reuse outside this independently bound site cannot defeat a homogeneous group.
     // A known national reference still requires globally unique source ownership; duplicate refs within this group remain held.
     if(new Set(refs).size!==refs.length||a.some(({ref})=>ref&&owners.has(ref)&&claims.get(ref)?.size!==1)){inc(held,'duplicate_source_reference');continue;}
     if(a.some(({ref})=>ref&&owners.has(ref)&&(!b.has(ref)||owners.get(ref)?.size!==1))){inc(held,'known_reference_contradiction');continue;}
     const matched=new Set(a.filter(({ref})=>b.has(ref)).map(x=>x.ref)),unresolved=[...b.keys()].filter(k=>!matched.has(k));
     if(!unresolved.length)continue;
     if(unresolved.length!==a.length-matched.size){inc(held,'nonbijective_unresolved_scope');continue;}
     if(a.some(({c})=>priceFields.some(k=>c[k]!=null)||!c.complexPricingDetail||Array.isArray(c.complexPricingDetail)||c.complexPricingDetail.currency!=='EUR'||!c.priceComponents?.length)){inc(held,'incomplete_or_alternate_tariff_scope');continue;}
     if(new Set(a.map(({c})=>canon([c.complexPricingDetail,c.priceComponents,c.isChargingFree]))).size!==1){inc(held,'raw_group_grid_difference');continue;}
     groups.push({site,sourceLocationPk:String(row.id),observedAt:row.observedAt,lotReceipt:row.nativeReceipt,sourceRawSha256:row.nativeRawSha256,
       operatorAlias:aliasOperator||null,members:a,targets:[...b.values()],unresolved:unresolved.map(id=>({id,point:b.get(id),previousOffers:baseline.get(id)??[]}))});
   }
 }
 return {groups,held};
}
export function qualifyNationalGroup(group,{origin,compiler,engine,cases,now}){
 const fail=reason=>({ok:false,reason});
 if(origin?.sourceKind!=='native-v2'||origin.journalVerified!==true||origin.irveVerified!==true||!['geometryPin','inventoryPin','selectionPin','irveReceiptSha256','irveVersion'].every(k=>hex(origin[k]))||!hex(group.lotReceipt)||!hex(group.sourceRawSha256))return fail('unproved_group_provenance');
 const observed=Date.parse(group.observedAt),irve=Date.parse(origin.irveRetrievedAt);
 if(![observed,irve].every(x=>Number.isFinite(x)&&x<=now&&now-x<=7*864e5))return fail('group_freshness_unproved');
 if(group.members.some(x=>['OUTOFORDER','INOPERATIVE','OFFLINE','OUT_OF_ORDER','OUT_OF_SERVICE','REMOVED'].includes(x.u.status)))return fail('explicit_non_operational');
 if(group.members.some(x=>!active(x.u.status)))return fail('individual_activity_unproved');
 const grids=group.members.map(({u,c})=>qualifyGrid({connector:c,source:{status:u.status,observedAt:group.observedAt},point:{id:'unassigned-source:'+u.pk},id:'unassigned-source:'+u.pk,previousOffers:[]},{compiler,now}));
 const bad=grids.find(x=>!x.ok);if(bad)return fail(bad.reason);
 if(new Set(grids.map(x=>canon(x.offer.pricing))).size!==1)return fail('compiled_group_grid_difference');
 const sims=grids.map(x=>cases.map(s=>engine.evaluateOffer(x.offer,s)));
 if(sims.some(xs=>xs.some(x=>x.complete!==true||!Number.isFinite(x.totalEur)||x.totalEur<=0))||new Set(sims.map(xs=>canon(xs.map(x=>x.totalEur)))).size!==1)return fail('group_engine_incomplete_or_disagrees');
 for(const x of group.unresolved){
   const prior=x.previousOffers;
   if(prior.length!==0&&(prior.length!==1||prior[0].provider!=='Electroverse'||prior[0].subscriptionId||prior[0].verifiedScope!=='exact_evse'||prior[0].currency!=='EUR'||canon(prior[0].countries)!=='["FR"]'||prior[0].evseIds?.length!==1||n(prior[0].evseIds[0])!==x.id||String(prior[0].metadata?.electroverseLocationPk)!==group.sourceLocationPk))return fail('previous_tariff_scope_conflict');
 }
 const pricing=grids[0].offer.pricing;
 const t=group.targets[0];
 const evidence={schema:'tcc/ev-fr-station-profile-tariff-equivalent/v2',country:'FR',stationId:String(group.site.id),sourceLocationPk:group.sourceLocationPk,sourceUnits:group.members.map(x=>String(x.u.pk)).sort(),targetPdcIds:group.targets.map(x=>n(x.id)).sort(),unresolvedTargetPdcIds:group.unresolved.map(x=>x.id).sort(),profile:{standard:t.standard,current:t.current,powerKw:String(t.power)},lotReceipt:group.lotReceipt,sourceRawSha256:group.sourceRawSha256,observedAt:group.observedAt,pricingSha256:proofDigest(pricing),geometryPin:origin.geometryPin,inventoryPin:origin.inventoryPin,selectionPin:origin.selectionPin,irveReceiptSha256:origin.irveReceiptSha256,irveVersion:origin.irveVersion,allSourceUnitsOperational:true,physicalCorrespondence:false,perPdcStatusInferred:false};
 if(group.operatorAlias)evidence.operatorAlias=group.operatorAlias;
 evidence.proofSha256=proofDigest(evidence);
 const rows=[],additions=[],unchanged=[],held=[];
 for(const x of group.unresolved){
   const prior=x.previousOffers[0];
   const fresh={id:'local-preview:'+x.id,provider:'Electroverse',countries:['FR'],verifiedScope:'exact_evse',currency:'EUR',evseIds:[x.point.id],pricing,metadata:{previewOnly:true,publication:false,timeZone:'Europe/Paris',checkedAt:group.observedAt,electroverseLocationPk:group.sourceLocationPk,station:group.site.name,technicalProfile:t.standard,power:t.power,groupTariffEvidence:evidence}};
   const item={id:x.id,fresh,lotReceipt:group.lotReceipt,sourceRawSha256:group.sourceRawSha256,observedAt:group.observedAt,latitude:x.point.lat,longitude:x.point.lon,expectedSimulation:sims[0][0].totalEur,groupEvidence:evidence};
   if(prior){
     if(canon(prior.pricing)===canon(pricing)){unchanged.push(x.id);continue;}
     const old=Date.parse(prior.metadata?.checkedAt??prior.metadata?.fetchedAt??'');
     if(!Number.isFinite(old)||!(old<observed)){held.push(x.id);continue;}
     rows.push({...item,prior,locationPk:group.sourceLocationPk});
   }else additions.push({...item,tile:'t_'+Math.floor(x.point.lat*2)+'_'+Math.floor(x.point.lon*2)+'.json.gz'});
 }
 return {ok:true,evidence,rows,additions,unchanged,held,engineCases:group.members.length*cases.length};
}

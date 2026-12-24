// Active, directional AFIREV registry entries independently observed on the date kept with each rule.
// Default registration: type "Recharge", status "Actif". Three exceptions, each authorised by the project owner on
// 2026-12-24, keep the registry's real type and status in the evidence: FRATL (Suspendu), FRRVE and FREFL (Commun).
// Exact identifier, same site, 15 m and connector checks are unchanged for them.
// Identity evidence only; never a source price or substitute for a same-site proof.
import assert from 'node:assert/strict';
import {spatialPairs,hav} from './ev_fr_historical_identity.mjs';
import {qualifyGrid} from './ev_fr_pricing_qualification.mjs';
import {proofDigest} from './ev_fr_national_group_qualification.mjs';
export const ALIAS='national-registered-operator-alias-exact-v2';
const n=x=>String(x??'').normalize('NFKD').toUpperCase().replace(/[^A-Z0-9]/g,'');
const full=x=>typeof x==='string'&&/^[a-zA-Z0-9*\s-]+$/.test(x)&&/^FR[A-Z0-9]{3}E[A-Z0-9]+$/.test(n(x));
const canon=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const active=x=>['AVAILABLE','CHARGING'].includes(x);
const rules=[
 ['LIDL','LIDLFRANCE','FRLDL','Lidl France','LIDL','LIDL','2026-12-22'],
 ['RESEAUEBORN','EASYCHARGE','FREBN','Réseau eborn','SPBR1','EASY CHARGE','2026-12-22'],
 ['ZEPHYRE','ZEPHYREFRZP1','FRZP1','ZEPHYRE','ZEPHYRE','ZEPHYRE','2026-12-22'],
 ['BORNECO','BORNECOFRBHM','FRBHM','BORNECO','BORNECO','BORNECO','2026-12-22'],
 ['QWELLO','QWELLOGMBHFRQWC','FRQWC','Qwello France SAS','QWELLO FRANCE SAS','QWELLO FRANCE SAS','2026-12-24'],
 ['ENERSTOCK','ENERSTOCKFRENT','FRENT','Enerstock Charging Station','ENERSTOCK','ENERSTOCK','2026-12-24'],
 ['MOBIVE','CITEOSMOBILITEELECTRIQUEPARISCOGELUMIDF','FRMBI','MOBIVE',"Territoire d'Énergie Lot-et-Garonne (TE47)",'COGELUM IDF (CITEOS)','2026-12-24'],
 ['EASYCHARGE','EASYCHARGEFRECH','FRECH','Easy Charge','EASY CHARGE','EASY CHARGE','2026-12-24'],
 ['DRIVECO','DRIVECOPARTNERNETWORK','FRSSD','DRIVECO','DRIVECO','DRIVECO','2026-12-24'],
 ['ATLANTE','ATLANTEFRANCE','FRALD','Alpis - Drive','Alpis','Atlante France','2026-12-24'],
 ['ATLANTE','ATLANTEFRANCE','FRATL','Atlante','-','-','2026-12-24','Recharge','Suspendu'],
 ['REVEOCHARGE','REVEOSYADENFRRVE','FRRVE','REVEO','SAS LOAD STATIONS','SAS LOAD STATIONS','2026-12-24','Commun','Actif'],
 ['ROAD','ROADFREFL','FREFL','Road','ROAD B.V.','ROAD B.V.','2026-12-24','Commun','Actif']
];
export function operatorAlias(source,national,ids){
 if(!Array.isArray(ids)||!ids.length||!ids.every(full))return null;
 const matches=rules.filter(([a,b,p])=>n(source)===a&&n(national)===b&&ids.every(id=>n(id).startsWith(p+'E')));
 if(matches.length!==1)return null;
 const [, ,prefix,network,owner,operator,registryObserved,registrationType='Recharge',registrationStatus='Actif']=matches[0];
 return {registry:'https://afirev.fr/prefixes/consulter-l-annuaire/',registryObserved,prefix,network,owner,operator,registrationType,registrationStatus,sourceLabel:source,nationalLabel:national};
}
const types={'IEC_62196_T2':['Type 2','AC'],'IEC_62196_T2_COMBO':['CCS','DC'],CHADEMO:['CHAdeMO','DC']};
const sameProfile=(c,p)=>types[c.standard?.name]?.[0]===p.standard&&types[c.standard?.name]?.[1]===p.current&&Number.isFinite(c.kilowatts)&&c.kilowatts>0&&c.kilowatts===p.power&&(!c.powerType||c.powerType===p.current);
const blockedFields=['tariffs','prices','pricePlans','priceSchedules','subscriptionOffers'];
const inc=(m,k)=>m[k]=(m[k]??0)+1;
export function findAliasExact({stations,locations,verified,targetIds,baseline}){
 const route=spatialPairs(stations,locations),owners=new Map(),claims=new Map(),candidates=[],held={};
 for(const site of stations)for(const p of site.points){
   const key=n(p.id);if(!key)continue;
   const by=owners.get(key)??new Map();by.set(canon([p.id,p.site,p.operator,p.lat,p.lon,p.standard,p.current,p.power]),p);owners.set(key,by);
 }
 for(const row of verified)for(const {node:u} of row.detail.evses.edges){
   const key=n(u.physicalReference);if(!key)continue;const set=claims.get(key)??new Set();set.add(JSON.stringify([String(row.id),String(u.pk)]));claims.set(key,set);
 }
 const siteById=new Map(stations.map(x=>[x.id,x]));
 for(const row of verified){
   if(!targetIds.has(String(row.id)))continue;
   const d=row.detail,site=siteById.get(route.get(String(row.id))?.site);
   if(!site)continue;
   for(const {node:u} of d.evses.edges){
     const key=n(u.physicalReference),owner=owners.get(key),p=owner?.size===1?[...owner.values()][0]:null;
     const alias=p&&operatorAlias(d.operator?.name,p.operator,[p.id]);
     if(!alias)continue;
     if(!full(u.physicalReference)||!full(p.id)||p.site!==site.id||alias.nationalLabel!==site.operator||claims.get(key)?.size!==1){inc(held,'identity_or_source_owner_not_unique');continue;}
     const pos={lat:d.coordinates?.latitude,lon:d.coordinates?.longitude};
     if(!Number.isFinite(pos.lat)||!Number.isFinite(pos.lon)||hav(pos,p)>15||d.countryCode&&d.countryCode!=='FR'){inc(held,'detail_position_or_country_conflict');continue;}
     const c=u.connectors.edges.map(x=>x.node);
     if(c.length!==1||!sameProfile(c[0],p)){inc(held,'connector_profile_not_unique');continue;}
     if(!active(u.status)){inc(held,'source_not_operational');continue;}
     if(blockedFields.some(k=>c[0][k]!=null)){inc(held,'alternate_tariff_scope');continue;}
     candidates.push({id:key,point:p,site,alias,source:{station:String(row.id),unit:String(u.pk),reference:u.physicalReference,status:u.status,observedAt:row.observedAt,lat:pos.lat,lon:pos.lon,lotReceipt:row.nativeReceipt,sourceRawSha256:row.nativeRawSha256},connector:c[0],previousOffers:baseline.get(key)??[]});
   }
 }
 assert.equal(new Set(candidates.map(x=>x.id)).size,candidates.length);
 return {candidates,held};
}
export function qualifyAliasExact(x,{origin,compiler,engine,cases,now}){
 const fail=reason=>({ok:false,reason});
 if(origin?.sourceKind!=='native-v2'||origin.journalVerified!==true||origin.irveVerified!==true||!['geometryPin','inventoryPin','selectionPin','irveReceiptSha256','irveVersion'].every(k=>hex(origin[k]))||!hex(x.source.lotReceipt)||x.source.lotReceipt!==x.source.sourceRawSha256)return fail('unproved_alias_provenance');
 const observed=Date.parse(x.source.observedAt),irve=Date.parse(origin.irveRetrievedAt);
 if(![observed,irve].every(t=>Number.isFinite(t)&&t<=now&&now-t<=7*864e5)||!active(x.source.status))return fail('alias_freshness_or_activity_unproved');
 const q=qualifyGrid(x,{compiler,now});if(!q.ok)return q;
 const sims=cases.map(s=>engine.evaluateOffer(q.offer,s));
 if(sims.some(r=>r.complete!==true||!Number.isFinite(r.totalEur)||r.totalEur<=0))return fail('alias_engine_incomplete');
 const prior=x.previousOffers[0];
 if(prior&&(String(prior.metadata?.electroverseLocationPk)!==x.source.station||String(prior.metadata?.electroverseEvsePk)!==x.source.unit))return fail('previous_alias_scope_conflict');
 if(prior&&canon(prior.pricing)===canon(q.offer.pricing))return {ok:true,decision:'unchanged'};
 if(prior&&!(Date.parse(prior.metadata?.checkedAt??prior.metadata?.fetchedAt??'')<observed))return fail('previous_alias_timestamp_unproved');
 const p=x.point,u=x.source,pricing=q.offer.pricing;
 const proof={schema:'tcc/ev-fr-registered-operator-alias-exact/v2',country:'FR',operatorAlias:x.alias,stationId:String(p.site),targetPdcId:x.id,profile:{standard:p.standard,current:p.current,powerKw:String(p.power)},sourceLocationPk:u.station,sourceEvsePk:u.unit,physicalReference:u.reference,sourceStatus:u.status,observedAt:u.observedAt,lotReceipt:u.lotReceipt,sourceRawSha256:u.sourceRawSha256,rawGridSha256:proofDigest(x.connector),pricingSha256:proofDigest(pricing),geometryPin:origin.geometryPin,inventoryPin:origin.inventoryPin,selectionPin:origin.selectionPin,irveReceiptSha256:origin.irveReceiptSha256,irveVersion:origin.irveVersion};
 proof.proofSha256=proofDigest(proof);
 const fresh={...q.offer,metadata:{...q.offer.metadata,electroverseLocationPk:u.station,electroverseEvsePk:u.unit,physicalReference:u.reference,station:x.site.name,technicalProfile:p.standard,power:p.power,operatorAliasEvidence:proof}};
 const item={id:x.id,fresh,lotReceipt:u.lotReceipt,sourceRawSha256:u.sourceRawSha256,observedAt:u.observedAt,latitude:p.lat,longitude:p.lon,expectedSimulation:sims[0].totalEur,aliasEvidence:proof};
 return {ok:true,decision:prior?'replace':'add',item:prior?{...item,prior,locationPk:u.station,unitPk:u.unit}:{...item,tile:'t_'+Math.floor(p.lat*2)+'_'+Math.floor(p.lon*2)+'.json.gz'}};
}

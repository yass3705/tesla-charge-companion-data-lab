import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {decodeInventoryTile} from './lib/electroverse_inventory_tile.mjs';
import {DirectElectroverseClient} from './lib/electroverse_direct_client.mjs';
import {collectPrejoin,newState} from './electroverse_prejoin_details.mjs';

const targets=[
 {name:'Aldi – 17 avenue du Général-de-Gaulle',lat:45.74116,lon:4.79596,knownPk:'2937266',
  expected:['FRALNE2501201211','FRALNE2501201212']},
 {name:'Aldi – 119 rue du Commandant-Charcot',lat:45.74494,lon:4.78524,
  expected:['FRALNE2501209611','FRALNE2501209612','FRALNE2501209621','FRALNE2501209622']},
];
const tile={z:9,x:262,y:182}, endpoint=`https://api.electroverse.com/rest/locations/tiles/elastic/${tile.z}/${tile.x}/${tile.y}`;
const norm=v=>typeof v==='string'?v.toUpperCase().replace(/[\s*\-]/g,''):'';
const sha=raw=>createHash('sha256').update(raw).digest('hex');
const wait=()=>new Promise(resolve=>setTimeout(resolve,750));
const distance=(a,[pk,lat,lon])=>lat===null||lon===null?Infinity:111195*Math.hypot(lat-a.lat,(lon-a.lon)*Math.cos(a.lat*Math.PI/180));
const report={schemaVersion:1,scope:'provider_evse_detail_before_irve',publication:false,observedAt:new Date().toISOString(),tile,detailsRequested:0,sites:[]};
try{
 const client=new DirectElectroverseClient({timeoutMs:15000});
 const resp=await fetch(endpoint,{headers:client.headers(),signal:AbortSignal.timeout(20000)});
 report.tileHttpStatus=resp.status;
 if(resp.ok){
  const indexed=Buffer.from(await resp.arrayBuffer());
  if(indexed.length>15_000_000) throw Error('tile_oversize');
  report.tileSha256=sha(indexed);
  const source=decodeInventoryTile(indexed,tile); report.tileLocationCount=source.ids.length;
  const state=newState(), attempted=new Set();
  for(const a of targets){
   const info={station:a.name,expectedEvse:a.expected.length,candidatesTested:0,locations:[]};report.sites.push(info);
   if(Date.parse(state.providerCooldownUntil)>Date.now()){info.status='provider_cooldown';continue;}
   const nearby=source.pointFeatures.map(row=>({pk:row[0],meters:distance(a,row)}))
     .filter(x=>x.meters<=300||x.pk===a.knownPk)
     .sort((l,r)=>Number(r.pk===a.knownPk)-Number(l.pk===a.knownPk)||l.meters-r.meters||l.pk.localeCompare(r.pk));
   info.nearbyProviderIds=nearby.length;
   const hit=new Set();
   for(const loc of nearby.slice(0,3)){
    if(Date.parse(state.providerCooldownUntil)>Date.now()) break;
    if(!attempted.has(loc.pk)){
     attempted.add(loc.pk);
     if(report.detailsRequested)await wait();
     await collectPrejoin({inventory:{scope:'provider_inventory_before_irve',allIds:[loc.pk]},state,cap:1,priority:[loc.pk],
         request:async(q,p)=>{report.detailsRequested++;return client.request(q,p,{attempts:1});}});
    }
    info.candidatesTested++;
    const row=state.locations[loc.pk];
    const rawPoints=row?.lastGood?.points??[];
    const matched=rawPoints.filter(p=>a.expected.includes(norm(p.physicalReference)));
    if(matched.length){
      for(const p of matched) hit.add(norm(p.physicalReference));
      info.locations.push({providerId:loc.pk,sourceMeters:Number.isFinite(loc.meters)?Math.round(loc.meters):null,detailReturnedAllPages:true,
        rawEvseCount:rawPoints.length,matched:matched.map(p=>({physicalReference:p.physicalReference,connectors:p.connectors.map(c=>({
         standard:c.standard?.name??null,kilowatts:c.kilowatts,
         baseEnergy:c.priceComponents?.filter(x=>x.__typename==='ConsumptionRate').map(x=>x.formattedValue)??[],
         componentKinds:c.priceComponents?.map(x=>x.__typename)??[],
         currency:c.complexPricingDetail?.currency??null,
         restrictionKinds:[...new Set((c.complexPricingDetail?.restrictions??[]).flatMap(x=>x.restrictionTypes??[]))].sort(),
         restrictionCount:c.complexPricingDetail?.restrictions?.length??0,
        }))}))});
    }
    if(hit.size===a.expected.length)break;
   }
   info.matchedEvse=hit.size;
   info.status=hit.size===a.expected.length?'all_expected_found':hit.size?'partly_found':
      Date.parse(state.providerCooldownUntil)>Date.now()?'provider_cooldown':'not_found_in_bounded_prejoin_probe';
  }
  report.outcome=report.sites.every(s=>s.status==='all_expected_found')?'both_sites_confirmed':'bounded_partial_result';
 }else report.outcome=resp.status===429?'provider_cooldown':'tile_unavailable';
}catch(e){report.outcome='probe_error';report.errorClass=e.constructor?.name??'Error';}
await fs.mkdir('diagnostic',{recursive:true});
await fs.writeFile('diagnostic/electroverse-two-aldi-prejoin.json',JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({outcome:report.outcome,tileHttpStatus:report.tileHttpStatus??null,detailsRequested:report.detailsRequested,sites:report.sites.map(s=>({status:s.status,matchedEvse:s.matchedEvse??0}))}));

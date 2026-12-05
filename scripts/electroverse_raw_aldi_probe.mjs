import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {DirectElectroverseClient,PAGED_LOCATION_QUERY} from './lib/electroverse_direct_client.mjs';
const wanted=new Set(['FRALNE2501201211','FRALNE2501201212']);
const norm=s=>typeof s==='string'?s.toUpperCase().replace(/[\s*\-]/g,''):'';
const lat=45.74116,lon=4.79596,z=9,n=2**z;
const x=Math.floor((lon+180)/360*n),y=Math.floor((1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)/2*n);
function fields(b){
 let p=0; const f=[];
 const v=()=>{let x=0,s=0; for(let i=0;i<8;i++){if(p>=b.length)throw Error('truncated');let q=b[p++];x+=(q&127)*2**s;if(q<128){if(!Number.isSafeInteger(x))throw Error('integer');return x;}s+=7;}throw Error('varint');};
 while(p<b.length){const tag=v(),k=Math.floor(tag/8),w=tag%8; if(w===0)f.push([k,w,v()]);else{const l=w===2?v():w===5?4:w===1?8:-1;if(l<0||p+l>b.length)throw Error('field');f.push([k,w,b.subarray(p,p+l)]);p+=l;}}
 return f;
}
function packed(b){let p=0;const out=[];while(p<b.length){let v=0,s=0,q;do{if(p>=b.length||s>49)throw Error('packed');q=b[p++];v+=(q&127)*2**s;s+=7;}while(q&128);out.push(v);}return out;}
const first=(f,k,w)=>f.find(r=>r[0]===k&&r[1]===w)?.[2];
const many=(f,k,w)=>f.filter(r=>r[0]===k&&r[1]===w).map(r=>r[2]);
const txt=b=>b?.toString('utf8');
const zz=a=>a%2?-(a+1)/2:a/2;
function decodePoints(b){
 const result=[]; let layerCount=0;let pointsMissingGeometry=0;
 for(const lb of many(fields(b),3,2)){
  const layer=fields(lb); if(txt(first(layer,1,2))!=='hits')continue;
  layerCount++;const extent=first(layer,5,0)??4096;
  if(!Number.isInteger(extent)||extent<1)throw Error('extent');
  const keys=many(layer,3,2).map(txt), values=many(layer,4,2).map(fields),ki=keys.indexOf('_id');
  for(const ff of many(layer,2,2)){
   const f=fields(ff); const tags=many(f,2,2).flatMap(packed);
   let pk=null;for(let i=0;i+1<tags.length;i+=2){if(tags[i]!==ki)continue;const val=values[tags[i+1]];pk=val&&(txt(first(val,1,2))??first(val,4,0)??first(val,5,0));break;}
   if(!/^\d+$/.test(String(pk)))continue;
   const g=many(f,4,2).flatMap(packed);
   if(first(f,3,0)!==1||g.length!==3||g[0]!==9){pointsMissingGeometry++;continue;}
   const longitude=(x+zz(g[1])/extent)/n*360-180;
   const latitude=Math.atan(Math.sinh(Math.PI*(1-2*(y+zz(g[2])/extent)/n)))*180/Math.PI;
   const distance=111195*Math.hypot(latitude-lat,(longitude-lon)*Math.cos(lat*Math.PI/180));
   if(Number.isFinite(distance))result.push({pk:String(pk),latitude,longitude,distanceM:Math.round(distance)});
  }
 }
 if(!layerCount)throw Error('hits_missing');
 return {points:result,pointsMissingGeometry};
}
const report={schemaVersion:1,provider:'Electroverse',stage:'before_irve_join',observedAt:new Date().toISOString(),tile:{z,x,y},publicTariffPromotion:false};
try{
 const c=new DirectElectroverseClient({timeoutMs:15000});
 const resp=await fetch(`https://api.electroverse.com/rest/locations/tiles/elastic/${z}/${x}/${y}`,{headers:c.headers(),signal:AbortSignal.timeout(20000)});
 report.tileHttpStatus=resp.status;
 if(resp.ok){
  const b=Buffer.from(await resp.arrayBuffer());if(b.length>15_000_000)throw Error('tile_too_large');
  report.tileSha256=createHash('sha256').update(b).digest('hex');
  const {points,pointsMissingGeometry}=decodePoints(b);
  report.pointCount=points.length; report.pointsMissingGeometry=pointsMissingGeometry;
  const nearby=points.filter(v=>v.distanceM<=250).sort((a,b)=>a.distanceM-b.distanceM||a.pk.localeCompare(b.pk));
  report.candidateCount=nearby.length;
  const candidates=[...new Map(nearby.map(v=>[v.pk,v])).values()].slice(0,6);
  report.candidates=[];report.locations=[];
  for(const p of candidates){
   const r=await c.request(PAGED_LOCATION_QUERY,{pk:p.pk,first:12,after:null},{attempts:1});
   const loc=r.json?.data?.chargingLocation;
   report.candidates.push({pk:p.pk,distanceM:p.distanceM,httpStatus:r.status,returnedEvseCount:loc?.evses?.edges?.length??0});
   if(r.status===429){report.outcome='rate_limited';break;}
   if(r.status!==200||r.json?.errors?.length||String(loc?.chargingLocationPk)!==p.pk)continue;
   const matches=(loc.evses?.edges??[]).map(e=>e.node).filter(e=>wanted.has(norm(e?.physicalReference)));
   if(matches.length){
    report.locations.push({...p,chargingLocationPk:loc.chargingLocationPk,moreEvsePages:loc.evses?.pageInfo?.hasNextPage===true,evses:matches.map(e=>({pk:e.pk,physicalReference:e.physicalReference,status:e.status,connectors:(e.connectors?.edges??[]).map(c=>c.node).map(c=>({pk:c.pk,kilowatts:c.kilowatts,standard:c.standard?.name??null,energyComponentTypes:(c.priceComponents??[]).map(cp=>cp.__typename),hasComplexPricing:!!c.complexPricingDetail}))}))});
   }
   if(new Set(matches.map(e=>norm(e.physicalReference))).size===wanted.size){report.outcome='both_points_found';break;}
   await new Promise(resolve=>setTimeout(resolve,750));
  }
  report.outcome??='bounded_probe_no_exact_location';
 }else report.outcome=resp.status===429?'rate_limited':'tile_http_error';
}catch(error){report.outcome='probe_error';report.errorClass=error.constructor?.name??'Error';if(['hits_missing','tile_too_large','truncated','integer','varint','field','packed','extent'].includes(error.message))report.parseReason=error.message;}
await fs.mkdir('diagnostic',{recursive:true});await fs.writeFile('diagnostic/electroverse-raw-aldi-probe.json',JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({outcome:report.outcome,tileHttpStatus:report.tileHttpStatus??null,pointCount:report.pointCount??null,candidateCount:report.candidateCount??null,locationCount:report.locations?.length??0}));

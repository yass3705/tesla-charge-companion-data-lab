import fs from 'node:fs/promises';
import { join } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { pathToFileURL } from 'node:url';
import { decodeInventoryTile } from './lib/electroverse_inventory_tile.mjs';
import { rateLimitPlan } from './lib/electroverse_rate_limit_guard.mjs';

const Z=9;
const REGIONS=[
  {name:'metropolitan_france_corsica',minLon:-5.6,maxLon:10.0,minLat:41.0,maxLat:51.6},
  {name:'guadeloupe',minLon:-61.95,maxLon:-60.95,minLat:15.75,maxLat:16.65},
  {name:'martinique',minLon:-61.35,maxLon:-60.75,minLat:14.30,maxLat:14.95},
  {name:'guyane',minLon:-54.75,maxLon:-51.45,minLat:2.0,maxLat:5.95},
  {name:'reunion',minLon:55.10,maxLon:55.90,minLat:-21.55,maxLat:-20.75},
  {name:'mayotte',minLon:44.90,maxLon:45.40,minLat:-13.10,maxLat:-12.55},
  {name:'saint_pierre_miquelon',minLon:-56.55,maxLon:-55.90,minLat:46.70,maxLat:47.20},
  {name:'saint_martin_barthelemy',minLon:-63.20,maxLon:-62.75,minLat:17.80,maxLat:18.20},
];

function lon2x(lon,z){return Math.floor((lon+180)/360*2**z)}
function lat2y(lat,z){const r=lat*Math.PI/180;return Math.floor((1-Math.asinh(Math.tan(r))/Math.PI)/2*2**z)}
const tileMap=new Map();
for(const r of REGIONS){
  const x1=lon2x(r.minLon,Z),x2=lon2x(r.maxLon,Z),y1=lat2y(r.maxLat,Z),y2=lat2y(r.minLat,Z);
  for(let x=x1;x<=x2;x++)for(let y=y1;y<=y2;y++)tileMap.set(`${Z}/${x}/${y}`,{z:Z,x,y,region:r.name});
}
export const tiles=[...tileMap.values()];

export function cooldown(ra, now) {
  const hint = typeof ra==='string' && /^\d{1,8}$/.test(ra) ? now+Number(ra)*1000 : Date.parse(ra);
  const plan=rateLimitPlan({status:429,responseHeaders:{retryAfter:ra}},'provider_inventory',now);
  return new Date(Math.max(Date.parse(plan.resumeNotBeforeUtc),Number.isFinite(hint)?hint:0)).toISOString();
}
const write = async (path, data) => {
  await fs.writeFile(path+'.partial',JSON.stringify(data)+'\n',{mode:0o600});
  await fs.rename(path+'.partial',path);
};
async function getTile(tile,key) {
  const r=await fetch('https://api.electroverse.com/rest/locations/tiles/elastic/'+key,{
    headers:{'Api-Key':process.env.ELECTROVERSE_API_KEY,source:'android','X-App-Version':'2026.09.08'},
    redirect:'error',signal:AbortSignal.timeout(20000)
  });
  if(!r.ok)return {status:r.status,retryAfter:r.headers.get('retry-after')};
  const type=r.headers.get('content-type')||'';
  if(/html|json/i.test(type))return {status:200,invalid:true};
  const data=new Uint8Array(await r.arrayBuffer());
  if(data.length>20*1024*1024)return {status:200,invalid:true};
  return {status:200,tile:{...tile,...decodeInventoryTile(data,tile)}};
}
export async function collect(out, targets, request=getTile, wait=()=>sleep(750)) {
  await fs.mkdir(join(out,'tiles'),{recursive:true,mode:0o700});
  const found={},failed=[];
  let halt=null, resumeNotBeforeUtc=null, attempts=0, ordered=targets.map(t=>t.z+'/'+t.x+'/'+t.y);
  const stamp=new Date().toISOString();
  for(let i=0;i<targets.length;i++){
    const t=targets[i], k=ordered[i];
    if(attempts) await wait();
    let r;
    attempts++;
    try{r=await request(t,k)}catch{r={status:0}}
    if(r.status===200 && r.tile){
      found[k]=r.tile;
      await write(join(out,'tiles',k.replaceAll('/','-')+'.json'),r.tile);
    }else{
      failed.push({tile:k,httpStatus:r.status});
      if(r.status===429 || r.status===503 && r.retryAfter){
        halt='provider_wait';resumeNotBeforeUtc=cooldown(r.retryAfter,Date.now());
      }
      else if([401,403].includes(r.status))halt='provider_access';
      else if(failed.length>=5)halt='error_budget';
    }
    if(attempts===1 || attempts%25===0)console.log(JSON.stringify({phase:'provider_inventory',attempts,verified:Object.keys(found).length,total:targets.length}));
    if(halt) break;
  }
  const allIds=[...new Set(Object.values(found).flatMap(t=>t.ids))].sort();
  const status=Object.keys(found).length===targets.length?'tiles_verified':'incomplete';
  const proof={phase:'provider_inventory',status,startedAt:stamp,endedAt:new Date().toISOString(),attempts,verifiedTiles:Object.keys(found).length,expectedTiles:targets.length,rawCandidateIds:allIds.length,failed,halt,resumeNotBeforeUtc,publication:false,nationalCoverageValidated:false,detailsVerified:0};
  await write(join(out,'proof.json'),proof);
  await write(join(out,'expected-tiles.json'),ordered);
  if(status==='tiles_verified')await write(join(out,'inventory-v2.json'),{
    version:2,scope:'provider_inventory_before_irve',generatedAt:proof.endedAt,zoom:Z,tileCount:targets.length,tiles:found,allIds
  });
  return proof;
}
if(process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url){
  if(!process.env.ELECTROVERSE_API_KEY)throw Error('Missing authorized supplier credential');
  const proof=await collect(process.argv[2],tiles);
  console.log(JSON.stringify(proof));
  if(proof.status!=='tiles_verified')process.exitCode=2;
}

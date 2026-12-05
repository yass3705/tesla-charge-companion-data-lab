import fs from 'node:fs/promises';
import {decodeInventoryTile} from './lib/electroverse_inventory_tile.mjs';

const API_KEY=process.env.ELECTROVERSE_API_KEY;
if(!API_KEY) throw new Error('ELECTROVERSE_API_KEY required');

const Z=Number(process.env.ELECTROVERSE_INVENTORY_ZOOM||9);
const CONCURRENCY=Number(process.env.ELECTROVERSE_TILE_CONCURRENCY||8);
const SNAPSHOT='data/electroverse/inventory/france-current.json';
const REPORT='reports/electroverse/daily-delta.json';
const SELECTION='reports/electroverse/incremental-selection.json';
const MAPPING='data/electroverse/irve_location_mapping.json';
const CACHE_MANIFEST='data/electroverse/tariff_cache/manifest.json';
const FAILURE_REPORT='reports/electroverse/hybrid-refresh-failures.json';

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
const tiles=[...tileMap.values()];

let previous={tiles:{},allIds:[]};
try{previous=JSON.parse(await fs.readFile(SNAPSHOT,'utf8'))}catch{}
previous.tiles??={};

const results={},failedTiles=[];
let cursor=0;
async function worker(){
  while(true){
    const i=cursor++;if(i>=tiles.length)return;
    const t=tiles[i],k=`${t.z}/${t.x}/${t.y}`;
    try{
      const url=`https://api.electroverse.com/rest/locations/tiles/elastic/${t.z}/${t.x}/${t.y}`;
      const r=await fetch(url,{headers:{'Api-Key':API_KEY,source:'android','X-App-Version':'2026.09.08'}});
      if(!r.ok)throw new Error('HTTP '+r.status);
      results[k]={...t,...decodeInventoryTile(new Uint8Array(await r.arrayBuffer()),t)};
    }catch(error){
      failedTiles.push({tile:k,error:error instanceof Error?error.message:String(error)});
      const prev=previous.tiles[k];
      const ids=Array.isArray(prev?.ids)?prev.ids:[];
      results[k]={...t,ids,pointFeatures:Array.isArray(prev?.pointFeatures)?prev.pointFeatures:ids.map(pk=>[pk,null,null]),
        positionConflictCount:prev?.positionConflictCount??0,carriedForward:true};
    }
  }
}
await Promise.all(Array.from({length:Math.min(CONCURRENCY,tiles.length)},()=>worker()));

const allIds=[...new Set(Object.values(results).flatMap(t=>t.ids||[]))].sort((a,b)=>a.localeCompare(b));
const baseline=!previous.generatedAt;
const prevIds=new Set(previous.allIds||[]);
const nowIds=new Set(allIds);
const newIds=baseline?[]:allIds.filter(id=>!prevIds.has(id));
const disappearedIds=[...prevIds].filter(id=>!nowIds.has(id));

const mapping=JSON.parse(await fs.readFile(MAPPING,'utf8'));
const mappingRows=mapping.mappings||[];
const mappedByPk=new Map(mappingRows.map(m=>[String(m.electroverseLocationPk),m]));
const mappedNewIds=newIds.filter(id=>mappedByPk.has(id));
const unmappedNewIds=newIds.filter(id=>!mappedByPk.has(id));

const manifest=JSON.parse(await fs.readFile(CACHE_MANIFEST,'utf8'));
const cached=new Set();
for(const sh of manifest.shards||[]){
  if(!sh.count)continue;
  const data=JSON.parse(await fs.readFile(`data/electroverse/tariff_cache/${sh.file}`,'utf8'));
  for(const pk of Object.keys(data.stations||{}))cached.add(String(pk));
}
const mappingNotCached=mappingRows.map(m=>String(m.electroverseLocationPk)).filter(pk=>!cached.has(pk));

let failureIds=[];
try{failureIds=(JSON.parse(await fs.readFile(FAILURE_REPORT,'utf8')).failures||[]).map(f=>String(f.pk)).filter(Boolean)}catch{}

const reasons=new Map();
for(const pk of mappedNewIds)reasons.set(pk,'new_tile_id_mapped');
for(const pk of mappingNotCached)reasons.set(pk,reasons.get(pk)||'mapping_not_cached');
for(const pk of failureIds)if(mappedByPk.has(pk))reasons.set(pk,reasons.get(pk)||'retry_failure');
const selected=[...reasons].map(([pk,reason])=>({pk,irveStationId:mappedByPk.get(pk)?.irveStationId||null,reason,ageHours:null}));

const generatedAt=new Date().toISOString();
await fs.mkdir('data/electroverse/inventory',{recursive:true});
await fs.mkdir('reports/electroverse',{recursive:true});
await fs.writeFile(SNAPSHOT,JSON.stringify({version:2,scope:"provider_inventory_before_irve",generatedAt,zoom:Z,tileCount:tiles.length,tiles:results,allIds},null,2)+'\n');
await fs.writeFile(REPORT,JSON.stringify({
  generatedAt,baseline,zoom:Z,tileCount:tiles.length,failedTileCount:failedTiles.length,failedTiles,
  inventoryCount:allIds.length,previousInventoryCount:(previous.allIds||[]).length,
  newIdCount:newIds.length,disappearedIdCount:disappearedIds.length,
  mappedNewCount:mappedNewIds.length,unmappedNewCount:unmappedNewIds.length,
  mappingNotCachedCount:mappingNotCached.length,retryFailureCount:failureIds.length,
  newIds,mappedNewIds,unmappedNewIds,disappearedIds
},null,2)+'\n');
await fs.writeFile(SELECTION,JSON.stringify({
  generatedAt,storage:'sharded-v1',policy:{mode:'daily_inventory_delta_plus_retries'},
  mappingPopulation:mappingRows.length,cachePopulation:cached.size,
  dueTotal:selected.length,selectedCount:selected.length,selected
},null,2)+'\n');
console.log(JSON.stringify({
  generatedAt,baseline,tileCount:tiles.length,failedTileCount:failedTiles.length,
  inventoryCount:allIds.length,newIdCount:newIds.length,mappedNewCount:mappedNewIds.length,
  unmappedNewCount:unmappedNewIds.length,mappingNotCachedCount:mappingNotCached.length,
  retryFailureCount:failureIds.length,selectedCount:selected.length
},null,2));

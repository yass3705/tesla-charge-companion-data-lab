#!/usr/bin/env node
import fs from 'node:fs';
import zlib from 'node:zlib';

const INPUT='data/national/waat_direct_stations_france.json.gz';
const SHARD_COUNT=Math.max(1,Number(process.env.WAAT_SHARD_COUNT||4));
const SHARD_INDEX=Math.max(0,Number(process.env.WAAT_SHARD_INDEX||0));
const CONCURRENCY=Math.max(1,Math.min(3,Number(process.env.WAAT_CONCURRENCY||2)));
const MAX_MATCH_M=180;
const EXTRA_MATCH_M=30;
const SHARED_MAP=process.env.WAAT_SHARED_MAP==='1';
const RETAIN_NARROW=process.env.WAAT_RETAIN_NARROW_MAP==='1';
if(SHARED_MAP&&RETAIN_NARROW)throw new Error('conflicting WAAT map scopes');
const publicLoc=o=>{const m=String(o?.location||'').match(/(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)/);return m?[+m[1],+m[2]]:null};
function publicCandidates(raw,xy){
  const seen=new Set(),out=[];
  for(const g of raw){const key=`${g.document||'group'}:${g.id}`;if(seen.has(key))continue;seen.add(key);const m=distM(xy,publicLoc(g));if(m!=null&&m>1800)continue;
    const c={key,document:g.document,id:g.id,identifier:g.identifier,name:g.name,operator_name:g.operator_name,operator_id:g.operator_id,team_id:g.team_id,location:g.location,address1:g.address1,city:g.city,zip:g.zip,max_kw:g.max_kw,min_kw:g.min_kw,type_label:g.type_label,price_label:g.price_label,kwh_sales_fixed_prices:g.kwh_sales_fixed_prices,currency:g.currency,visibility:g.visibility,distanceM:m};out.push(JSON.parse(JSON.stringify(c)));}
  return out;
}
const WAAT_RE=/(^|[^a-z0-9])(waat|fr\s*\*?\s*wa2|frwa2)([^a-z0-9]|$)/i;
if(SHARD_INDEX>=SHARD_COUNT)throw new Error(`invalid shard ${SHARD_INDEX}/${SHARD_COUNT}`);

function gunzipJson(path){return JSON.parse(zlib.gunzipSync(fs.readFileSync(path)));}
function round(n,d=4){const p=10**d;return Math.round(Number(n)*p)/p;}
function sleep(ms){return new Promise(r=>setTimeout(r,ms));}
function loc(o){
  if(!o)return null;
  if(typeof o.location==='string'){
    const p=o.location.split(',').map(Number);
    if(p.length>=2&&p.every(Number.isFinite))return [p[0],p[1]];
  }
  if(Number.isFinite(o.latitude)&&Number.isFinite(o.longitude))return [o.latitude,o.longitude];
  return null;
}
function distM(a,b){
  if(!a||!b)return null;
  const R=6371000,rad=x=>x*Math.PI/180,dLat=rad(b[0]-a[0]),dLon=rad(b[1]-a[1]);
  const h=Math.sin(dLat/2)**2+Math.cos(rad(a[0]))*Math.cos(rad(b[0]))*Math.sin(dLon/2)**2;
  return 2*R*Math.asin(Math.sqrt(h));
}
function singleEur(label){
  const s=String(label||'').replace(/\u00a0/g,' ').trim();
  const m=s.match(/^\s*(\d+(?:[.,]\d+)?)\s*EUR\s*$/i);
  if(!m)return null;
  const v=Number(m[1].replace(',','.'));
  return Number.isFinite(v)?v:null;
}
function compactThresholds(o){
  const out={};
  for(const [k,v] of Object.entries(o||{}))if(/^min_price_by_kw_threshold\./.test(k)&&Number.isFinite(Number(v)))out[k.replace('min_price_by_kw_threshold.','')]=Number(v);
  return out;
}
function connectorKind(o){
  const t=String(o?.type_label||'').toUpperCase();
  if(t==='AC')return 'AC';
  if(t==='DC')return 'DC';
  if(t.includes('AC')&&t.includes('DC'))return 'MIXED';
  const ids=(o?.connectors||[]).map(x=>String(x?.identifier||'').toLowerCase());
  const hasDc=ids.some(x=>x.includes('ccs')||x.includes('chademo'));
  const hasAc=ids.some(x=>x.includes('type2'));
  if(hasAc&&hasDc)return 'MIXED';
  if(hasDc)return 'DC';
  if(hasAc)return 'AC';
  return null;
}
function sanitizeGroup(o,distance){
  const price=singleEur(o?.price_label);
  const dynamic=o?.master_pricing_type_dynamic===true;
  const kind=connectorKind(o);
  let blockingReason=null;
  if(dynamic)blockingReason='dynamic_pricing';
  else if(price==null)blockingReason=String(o?.price_label||'').includes('-')?'price_range':'non_single_eur_price';
  else if(price<=0)blockingReason='zero_price_not_auto_ranked';
  else if(kind==='MIXED'||!kind)blockingReason='ambiguous_connector_kind';
  return {
    montaGroupId:Number(o?.id), montaIdentifier:o?.identifier||null, name:o?.name||null,
    operatorName:o?.operator_name||null, operatorId:Number.isFinite(Number(o?.operator_id))?Number(o.operator_id):null,
    coordinates:loc(o), distanceM:distance==null?null:round(distance,1), visibility:o?.visibility||null,
    connected:o?.connected??null, state:o?.state||null,
    minPowerKw:Number.isFinite(Number(o?.min_kw))?Number(o.min_kw):null,
    maxPowerKw:Number.isFinite(Number(o?.max_kw))?Number(o.max_kw):null,
    powerLabel:o?.max_kw_label||null, kind, typeLabel:o?.type_label||null,
    connectorLabel:o?.connector_label||null,
    connectors:(o?.connectors||[]).map(c=>({identifier:c?.identifier||null,name:c?.name||null})),
    priceLabel:o?.price_label||null, directEurPerKwh:price, dynamicPricing:dynamic,
    rawMinPriceByKwThreshold:compactThresholds(o), rankable:blockingReason==null, blockingReason,
  };
}
function evseKinds(e){
  const out=[];
  if(String(e?.type2||'').toLowerCase()==='true')out.push('AC');
  if(String(e?.comboCcs||'').toLowerCase()==='true'||String(e?.chademo||'').toLowerCase()==='true')out.push('DC');
  return out;
}
function physicalConfigs(station){
  const m=new Map();
  for(const e of station?.evses||[]){
    const p=Number(e?.powerKw); if(!Number.isFinite(p)||p<=0)continue;
    for(const kind of evseKinds(e))m.set(`${kind}|${p.toFixed(2)}`,{kind,powerKw:p});
  }
  return [...m.values()].sort((a,b)=>a.kind.localeCompare(b.kind)||a.powerKw-b.powerKw);
}
function compatible(group,cfg){
  if(!group?.rankable||group.kind!==cfg.kind)return false;
  const lo=Number.isFinite(group.minPowerKw)?group.minPowerKw-0.6:-Infinity;
  const hi=Number.isFinite(group.maxPowerKw)?group.maxPowerKw+0.6:Infinity;
  return cfg.powerKw>=lo&&cfg.powerKw<=hi;
}
function integrationConfigs(groups,configs){
  return configs.map(cfg=>{
    const hits=groups.filter(g=>compatible(g,cfg));
    const prices=[...new Set(hits.map(g=>Number(g.directEurPerKwh).toFixed(6)))];
    const safe=hits.length>0&&prices.length===1;
    return {...cfg,rankable:safe,directEurPerKwh:safe?Number(prices[0]):null,groupIds:hits.map(g=>g.montaGroupId),blockingReason:safe?null:(hits.length?'conflicting_group_prices':'no_exact_group_match')};
  });
}

const source=gunzipJson(INPUT);
const all=(source.stations||[]).filter(s=>Array.isArray(s.coordinates)&&s.coordinates.length>=2);
const stations=all.filter((_,i)=>i%SHARD_COUNT===SHARD_INDEX);
const fixture=process.env.WAAT_OFFLINE_FIXTURE?JSON.parse(fs.readFileSync(process.env.WAAT_OFFLINE_FIXTURE,'utf8')):null;

let browser=null,context=null,safeHeaders={};
if(stations.length&&!fixture){
  const {chromium}=await import('playwright-core');
  const chromeCandidates=['/usr/bin/google-chrome','/usr/bin/google-chrome-stable','/usr/bin/chromium','/usr/bin/chromium-browser'];
  const executablePath=chromeCandidates.find(p=>fs.existsSync(p));
  if(!executablePath)throw new Error('No Chromium/Chrome executable found');
  browser=await chromium.launch({executablePath,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
  context=await browser.newContext({locale:'fr-FR',viewport:{width:1280,height:900}});
  const boot=await context.newPage();
  let mapHeaders=null;
  boot.on('response',async r=>{if(r.url().includes('api.monta.app/api/v1/charge_points/map'))try{mapHeaders=await r.request().allHeaders();}catch{}});
  const [seedLat,seedLng]=stations[0].coordinates;
  await boot.goto(`https://maps.monta.app/?lat=${seedLat}&lng=${seedLng}&zoom=16&locale=fr`,{waitUntil:'domcontentloaded',timeout:60000});
  for(let i=0;i<30&&!mapHeaders;i++)await boot.waitForTimeout(500);
  if(!mapHeaders)throw new Error('Monta public map did not expose map request headers');
  for(const [k,v] of Object.entries(mapHeaders)){
    const lk=k.toLowerCase();
    if(['host','content-length','cookie','origin','referer'].includes(lk)||lk.startsWith('sec-')||lk.startsWith(':'))continue;
    safeHeaders[k]=v;
  }
  if(!Object.keys(safeHeaders).some(k=>k.toLowerCase()==='authorization'))throw new Error('Monta guest Authorization header not observed');
  await boot.close();
}

let cursor=0,completed=0;
const results=new Array(stations.length);
async function worker(){
  const page=context?await context.newPage():null;
  if(page)await page.setExtraHTTPHeaders(safeHeaders);
  while(true){
    const idx=cursor++; if(idx>=stations.length)break;
    const st=stations[idx],[lat,lng]=st.coordinates,dLat=SHARED_MAP?0.012:0.0020,dLon=SHARED_MAP?0.018:0.0028;
    const url=`https://api.monta.app/api/v1/charge_points/map?top=${lat+dLat}&bottom=${lat-dLat}&left=${lng-dLon}&right=${lng+dLon}&zoom=${SHARED_MAP?15:17}&center_lat=${lat}&center_lng=${lng}&segmented=1&busy_all=1&busy_queue=1&passive=1`;
    let status=null,error=null,items=[],publicMap=null,mapCalls=0;
    for(let attempt=0;attempt<4;attempt++){
      try{
        mapCalls++;
        const r=page?await page.goto(url,{waitUntil:'domcontentloaded',timeout:45000}):null;
        status=fixture?fixture[st.stationIdNormalized]?.status??null:r?.status()??null;
        const txt=page?await r?.text():null;
        let j=fixture?fixture[st.stationIdNormalized]?.data??null:null;
        if(page)try{j=JSON.parse(txt||'')}catch{}
        if(status===200&&j&&['list','single_list'].some(k=>Array.isArray(j[k]))&&['list','single_list'].every(k=>j[k]==null||Array.isArray(j[k]))){
          const raw=[...(j.list||[]),...(j.single_list||[])];
          if(SHARED_MAP||RETAIN_NARROW)publicMap={calls:mapCalls,groups:publicCandidates(raw,st.coordinates)};
          const dedup=[...new Map(raw.map(x=>[`${x.document||''}:${x.id}`,x])).values()];
          const nearby=dedup.map(x=>({x,d:distM(st.coordinates,loc(x))})).filter(y=>WAAT_RE.test(String(y.x?.operator_name||y.x?.operator||''))&&y.d!=null&&y.d<=MAX_MATCH_M).sort((a,b)=>a.d-b.d);
          if(nearby.length){const limit=Math.min(MAX_MATCH_M,Math.max(35,nearby[0].d+EXTRA_MATCH_M));items=nearby.filter(y=>y.d<=limit).map(y=>sanitizeGroup(y.x,y.d));}
          error=null; break;
        }
        error=`http_${status}`;
        if(status!==429)break;
      }catch(e){error=String(e).slice(0,300);}
      await sleep([1500,4000,9000,16000][attempt]||16000);
    }
    const unique=[...new Map(items.map(x=>[x.montaGroupId,x])).values()];
    const configs=physicalConfigs(st);
    const safeConfigs=integrationConfigs(unique,configs);
    const rankableGroups=unique.filter(g=>g.rankable);
    results[idx]={stationId:st.stationId,stationIdNormalized:st.stationIdNormalized,stationName:st.stationName,address:st.address,cityCodeInsee:st.cityCodeInsee,coordinates:st.coordinates,evseIds:(st.evses||[]).map(e=>e.evseIdNormalized),powerKwValues:st.powerKwValues||[],physicalKinds:[...new Set((st.evses||[]).flatMap(evseKinds))],distinctRankablePricesEur:[...new Set(rankableGroups.map(g=>g.directEurPerKwh))],physicalConfigs:configs,mapHttpStatus:status,mapError:error,montaGroups:unique,rankableGroups,integrationConfigs:safeConfigs,rankableDirect:safeConfigs.some(c=>c.rankable),blockingReason:safeConfigs.some(c=>c.rankable)?null:(unique.length?'no_safe_config_match':'no_close_waat_group_found')};
    if(SHARED_MAP||RETAIN_NARROW)results[idx].publicMap=publicMap;
    completed++; if(completed%25===0||completed===stations.length)console.log(`WAAT shard ${SHARD_INDEX}: ${completed}/${stations.length}`);
  }
  if(page)await page.close();
}
await Promise.all(Array.from({length:CONCURRENCY},worker));
if(browser)await browser.close();

const valid=results.filter(Boolean);
const out={schemaVersion:'2.0.0',dataset:'waat-monta-direct-tariffs-shard',operator:'WAAT',country:'FR',generatedAt:new Date().toISOString(),shardIndex:SHARD_INDEX,shardCount:SHARD_COUNT,sourceInventoryStations:all.length,...(SHARED_MAP?{sharedMapScope:'public_zoom15_wide_v1'}:RETAIN_NARROW?{sharedMapScope:'public_zoom17_narrow_evidence_v1'}:{}),stations:valid};
fs.mkdirSync('data/shards',{recursive:true});
const path=`data/shards/waat_monta_shard_${SHARD_INDEX}.json.gz`;
fs.writeFileSync(path,zlib.gzipSync(Buffer.from(JSON.stringify(out))));
const statuses={}; for(const s of valid){const k=String(s.mapHttpStatus);statuses[k]=(statuses[k]||0)+1;}
console.log(JSON.stringify({shardIndex:SHARD_INDEX,stations:valid.length,statuses,mapErrors:valid.filter(s=>s.mapError).length,rankableStations:valid.filter(s=>s.rankableDirect).length},null,2));

/** A small, resumable raw provider lane. It cannot read IRVE/mapping/cache or admit tariffs. */
import fs from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {DirectElectroverseClient,PAGED_LOCATION_QUERY} from './lib/electroverse_direct_client.mjs';
import {isRateLimited,rateLimitPlan} from './lib/electroverse_rate_limit_guard.mjs';

const root='data/electroverse/inventory';
const inventoryFile=`${root}/france-current.json`;
const detailFile=`${root}/france-prejoin-details.json`;
export const SOURCE_SCOPE='provider_evse_detail_before_irve';
const validId=x=>typeof x==='string'&&/^\d{1,20}$/.test(x);
const stamp=n=>new Date(n).toISOString();
const day=86_400_000;
const mapNodes=doc=>doc.edges.map(x=>x.node);
const unique=(values)=>new Set(values).size===values.length;
const validKey=/^(\d{1,20}|[a-zA-Z0-9_-]{1,80})$/;
export function newState(){return{schemaVersion:1,scope:SOURCE_SCOPE,completeInventoryDetail:false,publication:false,locations:{},providerCooldownUntil:null};}
function details(response,pk) {
  const d=response?.json?.data?.chargingLocation;
  if(response?.status!==200||response.json?.errors?.length||String(d?.chargingLocationPk)!==pk)return null;
  const e=d.evses;
  if(!Array.isArray(e?.edges)||typeof e?.pageInfo?.hasNextPage!=='boolean'||e.edges.some(x=>!validKey.test(String(x?.node?.pk??''))))return null;
  const next=e.pageInfo.hasNextPage?e.pageInfo.endCursor:null;
  if(e.pageInfo.hasNextPage&&(typeof next!=='string'||!next||next.length>512||!e.edges.length))return null;
  if(e.edges.some(x=>!Array.isArray(x.node.connectors?.edges)||
    x.node.connectors.edges.some(c=>!validKey.test(String(c?.node?.pk??'')))))return null;
  const points=mapNodes(e).map(evse=>({pk:String(evse.pk),physicalReference:evse.physicalReference??null,status:evse.status??null,
    connectors:mapNodes(evse.connectors).map(c=>({pk:String(c.pk),kilowatts:c.kilowatts??null,speed:c.speed??null,standard:c.standard??null,
      isChargingFree:c.isChargingFree??null,priceComponents:c.priceComponents??null,complexPricingDetail:c.complexPricingDetail??null}))}));
  if(!unique(points.map(p=>p.pk))||points.some(p=>!unique(p.connectors.map(c=>c.pk))))return null;
  return {points,next};
}
function ordered(ids,rows,priority,now) {
  const available=new Set(ids);
  const fromJournal=Object.keys(rows).filter(id=>available.has(id)&&!rows[id].lastGood&&(Date.parse(rows[id].retryAt)||0)<=now);
  const due=fromJournal.sort((a,b)=>(Date.parse(rows[a].lastAttemptAt)||0)-(Date.parse(rows[b].lastAttemptAt)||0)||a.localeCompare(b));
  const pending=due.filter(id=>rows[id].pending), failed=due.filter(id=>!rows[id].pending);
  const fresh=ids.filter(id=>!Object.hasOwn(rows,id)).sort((a,b)=>a.localeCompare(b));
  return [...new Set([...priority.filter(id=>available.has(id)&&!rows[id]?.lastGood&&(Date.parse(rows[id]?.retryAt)||0)<=now),
    ...pending,...fresh,...failed])];
}
export async function collectPrejoin({inventory,state,request,cap=0,priority=[],now=Date.now(),pause=async()=>{},checkpoint=async()=>{}}) {
  if(inventory?.scope!=='provider_inventory_before_irve'||!Array.isArray(inventory.allIds)||!unique(inventory.allIds)||
    !Number.isInteger(cap)||cap<0||cap>6||!state||state.scope!==SOURCE_SCOPE||state.schemaVersion!==1||
    state.publication!==false||state.completeInventoryDetail!==false||!state.locations||typeof state.locations!=='object'||
    Array.isArray(state.locations)||Object.keys(state.locations).some(id=>!validId(id)))throw new Error('invalid_prejoin_contract');
  const ids=inventory.allIds.filter(validId);
  let attempts=0,completed=0;
  if((Date.parse(state.providerCooldownUntil)||0)>now) return {attempts,completed,cooldown:true};
  for(const pk of ordered(ids,state.locations,priority,now).slice(0,cap)){
    if(attempts)await pause();
    const row=state.locations[pk]??={lastGood:null,pending:null};
    const after=row.pending?.cursor??null;
    const r=await request(PAGED_LOCATION_QUERY,{pk,first:12,after});
    attempts++;row.lastAttemptAt=stamp(now);
    if(isRateLimited(r)){
      const cooldown=rateLimitPlan(r,'prejoin_raw_detail',now);
      const h=r?.responseHeaders?.retryAfter;
      const until=typeof h==='string'&&/^\d{1,8}$/.test(h)?now+Number(h)*1000:Date.parse(h);
      state.providerCooldownUntil=stamp(Math.max(Date.parse(cooldown.resumeNotBeforeUtc),Number.isFinite(until)?until:0));
      row.lastAttempt='rate_limited';row.retryAt=state.providerCooldownUntil;
      await checkpoint(state);
      break;
    }
    const p=details(r,pk), prior=row.pending?.points??[], cursors=row.pending?.seenCursors??[];
    if(!p||p.next&&cursors.includes(p.next)||!unique([...prior,...p.points].map(e=>e.pk))){
      row.lastAttempt=!p?'detail_not_verified':'pagination_conflict';
      row.retryAt=stamp(now+day);
      if(p)row.pending=null;
    }else{
      const points=[...prior,...p.points];
      row.retryAt=null;
      row.lastAttempt=p.next?'needs_next_page':points.length?'detail_complete':'detail_empty';
      if(p.next)row.pending={cursor:p.next,seenCursors:[...cursors,p.next],points};
      else {row.lastGood={observedAt:stamp(now),points};row.pending=null;completed++;}
    }
    await checkpoint(state);
  }
  return {attempts,completed,cooldown:(Date.parse(state.providerCooldownUntil)||0)>now,inventoryIds:inventory.allIds.length,
    notQueryableProviderIds:inventory.allIds.length-ids.length};
}
async function cli(){
  const cap=Number(process.env.ELECTROVERSE_PREJOIN_CAP||0);
  if(!cap)return;
  const inventory=JSON.parse(await fs.readFile(inventoryFile,'utf-8'));
  let state=newState();
  try{state=JSON.parse(await fs.readFile(detailFile,'utf-8'));}
  catch(e){if(e.code!=='ENOENT')throw e;}
  const client=new DirectElectroverseClient({timeoutMs:15000});
  const save=async doc=>{await fs.writeFile(detailFile+'.writing',JSON.stringify(doc)+'\n');await fs.rename(detailFile+'.writing',detailFile);};
  const result=await collectPrejoin({inventory,state,cap,priority:(process.env.ELECTROVERSE_PREJOIN_PRIORITY_IDS??'').split(',').filter(validId),
    request:(...args)=>client.request(...args,{attempts:1}),pause:()=>new Promise(r=>setTimeout(r,750)),checkpoint:save});
  await save(state);
  console.log(JSON.stringify({scope:SOURCE_SCOPE,...result}));
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) await cli();

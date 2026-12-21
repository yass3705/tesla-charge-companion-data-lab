import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile,readdir} from 'node:fs/promises';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {read} from './ev_fr_after.mjs';
const gen='fr-live-20261221-01',pin='03b17526d3d6f5f51518d29717ded4f7cc302c84a12e522e65ac3cfad6fa340c';
function hash(s){return /^[0-9a-f]{64}$/.test(s??'');}
export function recommend(row,{generation,origin,now}){
 assert(generation===gen&&hash(origin)&&Number.isFinite(now));
 const ts=Date.parse(row.retryAfterUtc??'');
 if([401,403].includes(row.httpStatus))return 'stop_access';
 if(row.httpStatus===429||Number.isFinite(ts)&&ts>now)return 'hold_backoff';
 if(row.reason==='page_budget'){
   const c=row.provenCursor;
   return c&&c.locationId===row.id&&c.generation===generation&&c.sourceReceipt===origin&&hash(c.savedPagesHash)&&
     typeof c.cursor==='string'&&c.cursor.length>0&&c.hasNext===true?'resume_proven_cursor':'restart_only_this_site';
 }
 if(row.reason==='provider_site_graphql_error'){
   if(row.explicitSiteError===true&&['SITE_NOT_FOUND','SITE_REMOVED'].includes(row.errorCode))return 'terminal_confirmed';
   if(row.explicitSiteError===true&&['TIMEOUT','TEMPORARY_UNAVAILABLE','INTERNAL_SERVER_ERROR'].includes(row.errorCode))return 'transient_bounded_retry';
   return 'unclassified_requires_proof';
 }
 return 'unknown_no_action';
}
// Establish structural continuity only; no assertion that a stored provider cursor is still valid.
export function archivedCursor(id,pages,origin){
 if(!Array.isArray(pages)||!pages.length||!hash(origin))return null;
 const seen=new Set(),cursors=new Set();let after=null,utc=0;
 for(const p of pages){
   const d=p.detail, e=d?.evses, info=e?.pageInfo, t=Date.parse(p.observedAt);
   if(p.after!==after||String(d?.chargingLocationPk)!==id||!Number.isFinite(t)||t<utc||
     info?.hasNextPage!==true||typeof info.endCursor!=='string'||!info.endCursor||cursors.has(info.endCursor)||
     !Array.isArray(e.edges)||!e.edges.length)return null;
   for(const edge of e.edges){
     if(edge.node?.pk==null||seen.has(String(edge.node.pk)))return null;seen.add(String(edge.node.pk));
   }
   after=info.endCursor;cursors.add(after);utc=t;
 }
 return {locationId:id,generation:gen,sourceReceipt:origin,savedPagesHash:createHash('sha256').update(JSON.stringify(pages)).digest('hex'),
   hasNext:true,cursor:after};
}
export async function inspect(root,now=Date.now()){
 const readJson=async(path)=>JSON.parse(await readFile(join(root,path)));
 const first=await readJson('lot-000000/raw.json');
 const {state,parent,count}=await read(root,gen,Object.keys(first.inventory.tiles),pin);
 assert.equal(parent,pin);assert.equal(count,114);assert.equal(state.done.length,5520);
 assert.equal(state.queue.length,0);assert.equal(state.deferred.length,174);
 const deferred=new Set(state.deferred),done=new Set(state.done);
 const last=new Map();
 for(const lot of (await readdir(root)).filter(f=>/^lot-\d{6}$/.test(f)).slice(1).sort()){
   const raw=await readJson(lot+'/raw.json');
   assert.equal(raw.synthetic,false);
   for(const p of raw.result.checkpoint.pending) if(deferred.has(p.id)){
     // Raw pilot pending rows carry reasons. Never infer identity, status or cursor from a neighboring site's evidence.
     assert(!done.has(p.id));
     const evidence=raw.result.checkpoint.pageEvidence.filter(e=>e.id===p.id);
     const provenCursor=p.reason==='page_budget'&&evidence.length===1?archivedCursor(p.id,evidence[0].pages,parent):null;
     last.set(p.id,{id:p.id,reason:p.reason,provenCursor});
   }
 }
 assert.equal(last.size,174);
 const counts={},reasons={};
 for(const row of last.values()){
   const action=recommend(row,{generation:gen,origin:parent,now});
   counts[action]=(counts[action]??0)+1;
   reasons[row.reason]=(reasons[row.reason]??0)+1;
 }
 assert.equal(reasons.page_budget,15);assert.equal(reasons.provider_site_graphql_error,159);
 return {scope:'offline-only',providerCalls:0,published:false,admissibleRecovered:0,originalCounters:{verified:5520,deferred:174,remaining:0},
  noVerifiedSiteRescheduled:true,notAnExecutionQueue:true,cursorCurrentValidityVerified:false,reasons,actions:counts};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)console.log(JSON.stringify(await inspect(process.argv[2])));

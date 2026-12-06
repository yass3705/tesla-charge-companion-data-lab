import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { setTimeout as sleep } from 'node:timers/promises';
import { DirectElectroverseClient } from './lib/electroverse_direct_client.mjs';
import { collectPaged } from './ev_provider_paged.mjs';
import { query,reconcile } from './ev_provider_batch.mjs';
import { cooldown } from './ev_provider_inventory.mjs';

const categories={
  NOT_FOUND:'not_found_signal', CHARGING_LOCATION_NOT_FOUND:'not_found_signal',
  GRAPHQL_VALIDATION_FAILED:'query_validation', BAD_USER_INPUT:'validation',
  UNAUTHENTICATED:'access', FORBIDDEN:'access', INTERNAL_SERVER_ERROR:'server_error',
  SERVICE_UNAVAILABLE:'server_error'
};
export function classify(e){
  const code=String(e?.extensions?.code??'').toUpperCase();
  if(Object.hasOwn(categories,code))return categories[code];
  const msg=String(e?.message??'');
  if(/\bnot found\b|\bdoes not exist\b/i.test(msg))return 'not_found_message';
  if(/\btimeout\b|\btimed out\b/i.test(msg))return 'timeout_message';
  if(/\bforbidden\b|\bunauthorized\b/i.test(msg))return 'access_message';
  return 'unclassified';
}
export async function recover(plan,request,wait=()=>sleep(800),now=()=>Date.now()){
  const wanted=[...plan.paged,...plan.diagnostic];
  if(plan.paged.length!==6||plan.diagnostic.length!==5||new Set(wanted).size!==wanted.length||
      wanted.some(id=>typeof id!=='string'||!/^\d{1,20}$/.test(id)))throw Error('recovery_scope');
  const begin=now(),verified=[],pending=[], attempts=[],pageEvidence=[],diagnostics={};
  let halt=null,resumeNotBeforeUtc=null,cursor=0,transports=0;
  for(const id of plan.paged){
    if(now()-begin>=360000){halt='window_budget';break;}
    if(attempts.length)await wait();
    const r=await collectPaged(id,request,wait,now);
    attempts.push(...r.proof.attempts);
    cursor++;
    verified.push(...r.checkpoint.verified.map(x=>({...x,observedAt:r.checkpoint.pages.at(-1)?.observedAt})));
    pending.push(...r.checkpoint.pending);
    pageEvidence.push({id,pages:r.checkpoint.pages});
    if(r.proof.halt==='provider_wait'){halt=r.proof.halt;resumeNotBeforeUtc=r.proof.resumeNotBeforeUtc;break;}
    if(r.proof.attempts.some(a=>a.status===0)&&++transports>=2){halt='provider_transport_budget';break;}
    if(r.proof.attempts.some(a=>[401,403,503].includes(a.status))){halt='provider_access_or_unavailable';break;}
  }
  if(!halt && now()-begin>=360000)halt='window_budget';
  if(!halt){
    if(attempts.length)await wait();
    const ids=plan.diagnostic,r=await request(query(ids),{}, {attempts:1});
    attempts.push({status:r.status,elapsedMs:r.ms});
    const result=reconcile(ids,r), stamp=now();
    if(result.halt==='provider_wait'||r.status===503&&r.responseHeaders?.retryAfter){
      halt='provider_wait';resumeNotBeforeUtc=cooldown(r.responseHeaders?.retryAfter,stamp);
    }else if(result.halt){
      halt=result.halt;
    }
    cursor+=ids.length;
    verified.push(...result.verified.map(x=>({...x,observedAt:new Date(stamp).toISOString()})));
    pending.push(...result.pending.map(x=>halt?{...x,reason:halt}:x));
    for(const item of Array.isArray(r.json?.errors)?r.json.errors:[]){
      const c=classify(item);
      diagnostics[c]=(diagnostics[c]??0)+1;
    }
  }
  pending.push(...wanted.slice(cursor).map(id=>({id,reason:'not_attempted'})));
  const explicitPrices=verified.flatMap(x=>x.detail.evses.edges.flatMap(e=>e.node.connectors.edges.map(c=>c.node)))
    .filter(x=>x.isChargingFree===true||x.priceComponents?.length||x.complexPricingDetail?.restrictions?.length).length;
  return {checkpoint:{version:1,scope:'provider_details_before_irve',verified,pending,pageEvidence,halt,resumeNotBeforeUtc},
    proof:{elapsedMs:now()-begin,requested:wanted.length,verified:verified.length,pending:pending.length,attempts,diagnostics,
      explicitPrices,halt,resumeNotBeforeUtc,publication:false}};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const [, , parentPath, requestPath, output]=process.argv;
  const parent=JSON.parse(await fs.readFile(parentPath,'utf8')), plan=JSON.parse(await fs.readFile(requestPath,'utf8'));
  const ids=new Set(parent.chunks.flatMap(c=>c.siteIds));
  if(ids.size!==300||plan.schemaVersion!==1||plan.parentArtifact!==15985073314||
     ![...plan.paged,...plan.diagnostic].every(id=>ids.has(id)))throw Error('invalid_recovery_manifest');
  const client=new DirectElectroverseClient({timeoutMs:45000});
  const result=await recover(plan,client.request.bind(client));
  await fs.writeFile(output,JSON.stringify(result)+'\n',{mode:0o600,flag:'wx'});
}

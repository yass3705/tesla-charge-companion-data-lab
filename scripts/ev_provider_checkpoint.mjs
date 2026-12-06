import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { setTimeout as sleep } from 'node:timers/promises';
import { DirectElectroverseClient } from './lib/electroverse_direct_client.mjs';
import { cooldown } from './ev_provider_inventory.mjs';
import { query, reconcile } from './ev_provider_batch.mjs';

export async function collectCheckpoint(ids, request, wait=()=>sleep(800), now=()=>Date.now()) {
  if (!Array.isArray(ids)||ids.length===0||ids.length>100||new Set(ids).size!==ids.length||
      ids.some(x=>typeof x!=='string'||!/^\d{1,20}$/.test(x))) throw Error('bounded_checkpoint_ids');
  const begin=now(), verified=[],pending=[], attempts=[];
  let halt=null,resumeNotBeforeUtc=null,cursor=0,transports=0;
  while(cursor<ids.length){
    if(now()-begin>=360000){halt='window_budget';break;}
    if(cursor)await wait();
    const group=ids.slice(cursor,cursor+5), r=await request(query(group),{}, {attempts:1});
    const stamp=now(), outcome=reconcile(group,r);
    if(outcome.halt==='provider_wait'||r.status===503&&r.responseHeaders?.retryAfter){
      halt='provider_wait';
      resumeNotBeforeUtc=cooldown(r.responseHeaders?.retryAfter,stamp);
    }else if(r.status===0){
      if(++transports>=2)halt='provider_transport_budget';
    }else if(outcome.halt){
      halt=outcome.halt;
    }
    const observedAt=new Date(stamp).toISOString();
    verified.push(...outcome.verified.map(x=>({...x,observedAt})));
    pending.push(...outcome.pending.map(x=>halt?{...x,reason:halt}:r.status===0?{...x,reason:'provider_transport_unverified'}:x));
    attempts.push({status:r.status,elapsedMs:r.ms,verified:outcome.verified.length,attempted:group.length});
    cursor+=group.length;
    if(halt)break;
  }
  pending.push(...ids.slice(cursor).map(id=>({id,reason:'not_attempted'})));
  const explicitPrices=verified.flatMap(x=>x.detail.evses.edges
    .flatMap(e=>e.node.connectors.edges.map(c=>c.node)))
    .filter(x=>x.isChargingFree===true||x.priceComponents?.length||x.complexPricingDetail?.restrictions?.length).length;
  return {checkpoint:{version:1,scope:'provider_details_before_irve',verified,pending,halt,resumeNotBeforeUtc},
    proof:{elapsedMs:now()-begin,requested:ids.length,verified:verified.length,pending:pending.length,
      attempts,explicitPrices,halt,resumeNotBeforeUtc,publication:false}};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const [, , rawPath, requestPath, output]=process.argv;
  const raw=JSON.parse(await fs.readFile(rawPath,'utf8'));
  const manifest=JSON.parse(await fs.readFile(requestPath,'utf8'));
  const ids=manifest.siteIds;
  if(raw?.version!==2||raw.allIds?.length!==168695||manifest.schemaVersion!==1||
     manifest.scope!=='representative_fr_site_detail_before_irve'||manifest.parentArtifact!==15985410126 ||
     ids?.length!==100||manifest.tileOrder?.length!==20||new Set(manifest.tileOrder).size!==20)
    throw Error('unexpected_sample_scope');
  manifest.tileOrder.forEach((key,i)=>{
    const has=new Set(raw.tiles[key]?.ids);
    if(!ids.slice(5*i,5*i+5).every(id=>has.has(id)))throw Error('sample_outside_pinned_tile');
  });
  const client=new DirectElectroverseClient({timeoutMs:45000});
  const result=await collectCheckpoint(ids,client.request.bind(client));
  await fs.writeFile(output,JSON.stringify(result)+'\n',{mode:0o600,flag:'wx'});
}

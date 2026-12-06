import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { setTimeout as sleep } from 'node:timers/promises';
import { DirectElectroverseClient } from './lib/electroverse_direct_client.mjs';
import { cooldown } from './ev_provider_inventory.mjs';
import { query, reconcile } from './ev_provider_batch.mjs';

export async function collectCheckpoint(ids, request, wait=()=>sleep(800), now=()=>Date.now()) {
  if (!Array.isArray(ids)||ids.length===0||ids.length>20||new Set(ids).size!==ids.length||
      ids.some(x=>typeof x!=='string'||!/^\d{1,20}$/.test(x))) throw Error('bounded_checkpoint_ids');
  const begin=now(), verified=[],pending=[], attempts=[];
  let halt=null,resumeNotBeforeUtc=null,cursor=0;
  while(cursor<ids.length){
    if(cursor)await wait();
    const group=ids.slice(cursor,cursor+5), r=await request(query(group),{}, {attempts:1});
    const stamp=now(), outcome=reconcile(group,r);
    if(outcome.halt==='provider_wait'||r.status===503&&r.responseHeaders?.retryAfter){
      halt='provider_wait';
      resumeNotBeforeUtc=cooldown(r.responseHeaders?.retryAfter,stamp);
    }else if(outcome.halt){
      halt=r.status===0?'provider_transport_unverified':outcome.halt;
    }
    const observedAt=new Date(stamp).toISOString();
    verified.push(...outcome.verified.map(x=>({...x,observedAt})));
    pending.push(...outcome.pending.map(x=>halt?{...x,reason:halt}:x));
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
  const [, , shard, output]=process.argv;
  const rows=JSON.parse(await fs.readFile(shard,'utf8'));
  if(!Array.isArray(rows)||rows.length!==100||rows.indexOf('2937266')<6||rows.indexOf('2937266')>94)
    throw Error('unexpected_shard');
  // The pinned checkpoint already saved the first five. Resume only its remaining range.
  const ids=['2937266',...rows.filter(x=>x!=='2937266').slice(10,29)].slice(5);
  const client=new DirectElectroverseClient({timeoutMs:45000});
  const result=await collectCheckpoint(ids,client.request.bind(client));
  await fs.writeFile(output,JSON.stringify(result)+'\n',{mode:0o600,flag:'wx'});
}

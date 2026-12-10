import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { setTimeout as sleep } from 'node:timers/promises';
import { DirectElectroverseClient } from './lib/electroverse_direct_client.mjs';
import { cooldown } from './ev_provider_inventory.mjs';
import { query, reconcile } from './ev_provider_batch.mjs';

export async function collectCheckpoint(ids, request, wait=()=>sleep(800), now=()=>Date.now()) {
  if (!Array.isArray(ids)||ids.length===0||ids.length>300||new Set(ids).size!==ids.length||
      ids.some(x=>typeof x!=='string'||!/^\d{1,20}$/.test(x))) throw Error('bounded_checkpoint_ids');
  const begin=now(), verified=[],pending=[], attempts=[];
  let halt=null,resumeNotBeforeUtc=null,cursor=0,transports=0;
  while(cursor<ids.length){
    if(now()-begin>=720000){halt='window_budget';break;}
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
    attempts.push({status:r.status,elapsedMs:r.ms,
      ...(r.status===0&&['local_deadline','network_unverified'].includes(r.transportKind)?{transportKind:r.transportKind}:{}),verified:outcome.verified.length,attempted:group.length});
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
  const [, , rawPath, requestPath, priorSamplePath, priorSegmentPath, priorRecoveryPath, output]=process.argv;
  const raw=JSON.parse(await fs.readFile(rawPath,'utf8'));
  const manifest=JSON.parse(await fs.readFile(requestPath,'utf8'));
  const priorSample=JSON.parse(await fs.readFile(priorSamplePath,'utf8'));
  const parent=JSON.parse(await fs.readFile(priorSegmentPath,'utf8'));
  const priorSegment=parent.chunks.flatMap(c=>c.siteIds);
  const recovery=JSON.parse(await fs.readFile(priorRecoveryPath,'utf8'));
  const chunks=manifest.chunks;
  if(raw?.version!==2||raw.allIds?.length!==168695||manifest.schemaVersion!==1||
     manifest.scope!=='regional_fr_segment_before_irve'||manifest.parentSampleArtifact!==15985461302 ||
     manifest.segmentId!=='002'||manifest.priorSegmentArtifact!==15985073314||new Set(priorSegment).size!==300||
     manifest.recoveryArtifact!==15985877645||recovery.parentArtifact!==15985073314||
     recovery.paged.length!==6||recovery.diagnostic.length!==5||manifest.resumeIds?.length!==24||
     !Array.isArray(chunks)||priorSample.siteIds?.length!==100)
    throw Error('unexpected_segment_scope');
  const previous=new Set([...priorSample.siteIds,...priorSegment]);
  const formerShard=raw.allIds.slice(37700,37800);
  if(formerShard.length!==100||!formerShard.includes('2937266'))throw Error('old_sample_inventory_lineage');
  for(const id of ['2937266',...formerShard.slice(0,6),...formerShard.slice(-5),...formerShard.filter(x=>x!=='2937266').slice(10,29)])previous.add(id);
  const excludedFromRecovery=new Set([...recovery.paged,...recovery.diagnostic]);
  const eligible=new Set(priorSegment);
  if(!manifest.resumeIds.every(i=>eligible.has(i)&&!excludedFromRecovery.has(i)))throw Error('old_checkpoint_scope');
  const newIds=chunks.flatMap(({tile,siteIds})=>{
    const has=new Set(raw.tiles[tile]?.ids);
    if(!Array.isArray(siteIds)||!siteIds.length||!siteIds.every(id=>has.has(id)&&!previous.has(id)))
      throw Error('segment_outside_pinned_tile_or_duplicate');
    return siteIds;
  });
  if(newIds.length!==276)throw Error('new_segment_count');
  const ids=[...manifest.resumeIds,...newIds];
  if(ids.length!==300||new Set(ids).size!==300)throw Error('segment_size_or_duplicate');
  const client=new DirectElectroverseClient({timeoutMs:45000});
  const result=await collectCheckpoint(ids,client.request.bind(client));
  await fs.writeFile(output,JSON.stringify(result)+'\n',{mode:0o600,flag:'wx'});
}

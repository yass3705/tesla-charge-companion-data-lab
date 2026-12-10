import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { setTimeout as sleep } from 'node:timers/promises';
import { DirectElectroverseClient, CONNECTOR_FIELDS } from './lib/electroverse_direct_client.mjs';
import { isRateLimited } from './lib/electroverse_rate_limit_guard.mjs';
import { cooldown } from './ev_provider_inventory.mjs';
import { inspectConnection, textId } from './ev_provider_batch.mjs';

export const PAGED_QUERY = `query ElectroverseProviderFirstPaged($pk:String!,$first:Int!,$after:String) {
  chargingLocation(pk:$pk) {
    chargingLocationPk
    evses(first:$first,after:$after) {
      pageInfo { hasNextPage endCursor }
      edges { cursor node { pk physicalReference status
        connectors { pageInfo { hasNextPage endCursor } edges { node { ${CONNECTOR_FIELDS} } } }
      } }
    }
  }
}`;

export async function collectPaged(id, request, wait=()=>sleep(800), now=()=>Date.now()){
  if(typeof id!=='string'||!/^\d{1,20}$/.test(id))throw Error('bounded_page_identity');
  const begin=now(), attempts=[], pages=[], edges=[], evseIds=new Set(),cursors=new Set();
  let after=null, complete=false, reason='page_budget', resumeNotBeforeUtc=null,last=null;
  for(let i=0;i<5;i++){
    if(i)await wait();
    const r=await request(PAGED_QUERY,{pk:id,first:12,after},{attempts:1});
    attempts.push({status:r.status,elapsedMs:r.ms,
      ...(r.status===0&&['local_deadline','network_unverified'].includes(r.transportKind)?{transportKind:r.transportKind}:{})});
    if(isRateLimited(r)||r.status===503&&r.responseHeaders?.retryAfter){
      reason='provider_wait';resumeNotBeforeUtc=cooldown(r.responseHeaders?.retryAfter,now());break;
    }
    const detail=r.json?.data?.chargingLocation,c=inspectConnection(detail?.evses);
    if(r.status!==200||r.json?.errors?.length||textId(detail?.chargingLocationPk)!==id||!c){
      reason='provider_page_unverified';break;
    }
    const newIds=c.nodes.map(n=>textId(n.pk));
    if(newIds.some(k=>evseIds.has(k))||(!newIds.length&&i>0)){
      reason='provider_page_overlap_unverified';break;
    }
    const connectors=c.nodes.map(n=>inspectConnection(n.connectors));
    if(connectors.some(x=>!x||x.more)){
      reason=connectors.some(x=>!x)?'connector_detail_unverified':'connector_pages_remaining';break;
    }
    last=detail.evses.pageInfo;
    if(c.more&&cursors.has(last.endCursor)){
      reason='provider_cursor_loop';break;
    }
    const observedAt=new Date(now()).toISOString();
    pages.push({after,observedAt,detail});
    edges.push(...detail.evses.edges);
    newIds.forEach(k=>evseIds.add(k));
    if(!c.more){complete=true;reason=null;break;}
    after=last.endCursor;
    cursors.add(after);
  }
  const verified=complete?[{id,detail:{chargingLocationPk:id,evses:{edges,pageInfo:last}}}]:[];
  const pending=complete?[]:[{id,reason}];
  const connectors=complete?edges.flatMap(e=>e.node.connectors.edges.map(c=>c.node)):[];
  const explicitPrices=connectors.filter(x=>x.isChargingFree===true||x.priceComponents?.length||x.complexPricingDetail?.restrictions?.length).length;
  return {checkpoint:{version:1,scope:'provider_details_before_irve',verified,pending,pages},
    proof:{elapsedMs:now()-begin,requested:1,verified:verified.length,pending:pending.length,
      attempts,validatedPages:pages.length,evses:complete?edges.length:0,
      connectors:connectors.length,explicitPrices,halt:reason,resumeNotBeforeUtc,publication:false}};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const [, , parentManifest, nextManifest, output]=process.argv;
  const parent=JSON.parse(await fs.readFile(parentManifest,'utf8')),
    next=JSON.parse(await fs.readFile(nextManifest,'utf8'));
  if(next.parentArtifact!==15985461302||next.previousReason!=='evse_pages_remaining'||
     parent.siteIds.length!==100||!parent.siteIds.includes(next.siteId))throw Error('sample_recovery_identity');
  const client=new DirectElectroverseClient({timeoutMs:45000});
  const result=await collectPaged(next.siteId,client.request.bind(client));
  await fs.writeFile(output,JSON.stringify(result)+'\n',{mode:0o600,flag:'wx'});
}

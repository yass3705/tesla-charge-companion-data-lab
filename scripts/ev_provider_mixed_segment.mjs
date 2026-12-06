import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { setTimeout as sleep } from 'node:timers/promises';
import { DirectElectroverseClient } from './lib/electroverse_direct_client.mjs';
import { collectCheckpoint } from './ev_provider_checkpoint.mjs';
import { collectPaged } from './ev_provider_paged.mjs';

export async function collectMixed(paged, group, request, wait=()=>sleep(800), now=()=>Date.now()){
  const wanted=[...paged,...group];
  if(paged.length>5||!wanted.length||5*paged.length+Math.ceil(group.length/5)>60||new Set(wanted).size!==wanted.length||
      wanted.some(id=>typeof id!=='string'||!/^\d{1,20}$/.test(id)))throw Error('mixed_segment_size');
  const begin=now(),verified=[],pending=[], attempts=[],pageEvidence=[];
  let halt=null,resumeNotBeforeUtc=null,cursor=0,transports=0;
  let realCalls=0, windowExhausted=false;
  const paced=async(...args)=>{
    if(realCalls>=60)throw Error('mixed_segment_call_budget');
    if(realCalls)await wait();
    if(now()-begin>=720000){windowExhausted=true;return {status:0,ms:0};}
    realCalls++;
    return request(...args);
  };
  const noSleep=async()=>{};
  for(const id of paged){
    if(now()-begin>=720000){halt='window_budget';break;}
    const r=await collectPaged(id,paced,noSleep,now);
    attempts.push(...r.proof.attempts);
    cursor++;
    verified.push(...r.checkpoint.verified.map(x=>({...x,observedAt:r.checkpoint.pages.at(-1)?.observedAt})));
    pending.push(...r.checkpoint.pending);
    pageEvidence.push({id,pages:r.checkpoint.pages});
    if(windowExhausted){halt='window_budget';pending.at(-1).reason='window_budget';break;}
    if(r.proof.halt==='provider_wait'){halt=r.proof.halt;resumeNotBeforeUtc=r.proof.resumeNotBeforeUtc;break;}
    if(r.proof.attempts.some(a=>a.status===0)&&++transports>=2){halt='provider_transport_budget';break;}
    if(r.proof.attempts.some(a=>[401,403,503].includes(a.status))){halt='provider_access_or_unavailable';break;}
  }
  if(!halt && now()-begin>=720000)halt='window_budget';
  if(!halt&&group.length){
    const r=await collectCheckpoint(group,paced,noSleep,now);
    attempts.push(...r.proof.attempts);
    cursor+=group.length;
    verified.push(...r.checkpoint.verified);
    pending.push(...r.checkpoint.pending);
    halt=windowExhausted?'window_budget':r.proof.halt;resumeNotBeforeUtc=r.proof.resumeNotBeforeUtc;
  }
  pending.push(...wanted.slice(cursor).map(id=>({id,reason:'not_attempted'})));
  const explicitPrices=verified.flatMap(x=>x.detail.evses.edges.flatMap(e=>e.node.connectors.edges.map(c=>c.node)))
    .filter(x=>x.isChargingFree===true||x.priceComponents?.length||x.complexPricingDetail?.restrictions?.length).length;
  return {checkpoint:{version:1,scope:'provider_details_before_irve',verified,pending,pageEvidence,halt,resumeNotBeforeUtc},
    proof:{elapsedMs:now()-begin,requested:wanted.length,verified:verified.length,pending:pending.length,attempts,realCalls,
      explicitPrices,halt,resumeNotBeforeUtc,publication:false}};
}
export function spreadRetries(resume,fresh){
  const n=Math.ceil((resume.length+fresh.length)/5);
  if(resume.length>n)throw Error('retry_distribution');
  const group=[]; let i=0,j=0;
  for(let b=0;b<n;b++){
    if(i<resume.length)group.push(resume[i++]);
    const remaining=Math.min(5-(b<resume.length?1:0),fresh.length-j);
    group.push(...fresh.slice(j,j+remaining));
    j+=remaining;
  }
  if(i!==resume.length||j!==fresh.length)throw Error('retry_distribution_incomplete');
  return group;
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const [, , rawPath, requestPath, samplePath, firstPath, secondPath, thirdPath, output]=process.argv;
  const read=async p=>JSON.parse(await fs.readFile(p,'utf8'));
  const [raw,plan,sample,first,second,third]=await Promise.all([rawPath,requestPath,samplePath,firstPath,secondPath,thirdPath].map(read));
  const flatten=m=>m.chunks.flatMap(c=>c.siteIds);
  const recent=new Set([...flatten(third),...third.resumeIds,...third.paged]);
  if(raw?.version!==2||raw.allIds?.length!==168695||plan?.schemaVersion!==1||plan.segmentId!=='004'||
     plan.parentArtifact!==15986613362||plan.scope!=='regional_fr_segment_before_irve'||recent.size!==204||
     plan.paged.length!==1||plan.resumeIds.length!==38||
     ![...plan.resumeIds,...plan.paged].every(i=>recent.has(i)))
    throw Error('mixed_manifest_scope');
  const shard=raw.allIds.slice(37700,37800);
  if(shard.length!==100||!shard.includes('2937266'))throw Error('mixed_probe_lineage');
  const previous=new Set([...sample.siteIds,...flatten(first),...flatten(second),...recent,'2937266',...shard.slice(0,6),...shard.slice(-5),...shard.filter(x=>x!=='2937266').slice(10,29)]);
  const fresh=plan.chunks.flatMap(({tile,siteIds})=>{
    const allowed=new Set(raw.tiles[tile]?.ids);
    if(!Array.isArray(siteIds)||!siteIds.length||!siteIds.every(i=>allowed.has(i)&&!previous.has(i)))throw Error('mixed_new_site_scope');
    return siteIds;
  });
  if(fresh.length!==237)throw Error('mixed_new_site_count');
  const client=new DirectElectroverseClient({timeoutMs:45000});
  const result=await collectMixed(plan.paged,spreadRetries(plan.resumeIds,fresh),client.request.bind(client));
  await fs.writeFile(output,JSON.stringify(result)+'\n',{mode:0o600,flag:'wx'});
}

import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { join } from 'node:path';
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
const priorNames=[
  'ev-checkpoint-fr-sample.json','ev-checkpoint-fr-segment.json',
  'ev-checkpoint-fr-segment-002.json','ev-checkpoint-fr-segment-003.json',
  'ev-checkpoint-fr-segment-004.json'];
const idPattern=/^\d{1,20}$/;
function idsOf(plan){
  return [...(plan.siteIds??[]),...(plan.paged??[]),...(plan.resumeIds??[]),
    ...(plan.chunks??[]).flatMap(x=>x.siteIds)];
}
export function admit(raw,plan,prior,previousAttempts) {
  if(raw?.version!==2||raw.allIds?.length!==168695||plan?.schemaVersion!==2||
     !/^\d{3}$/.test(plan.segmentId)||plan.scope!=='regional_fr_segment_before_irve'||
     !Array.isArray(plan.paged)||!Array.isArray(plan.resumeIds)||!Array.isArray(plan.chunks))
    throw Error('plan_scope');
  const historic=new Set(idsOf(prior));
  if(!historic.size||historic.size!==plan.parent.requested||
     ![...plan.paged,...plan.resumeIds].every(i=>idPattern.test(i)&&historic.has(i)))
    throw Error('plan_parent_scope');
  if(plan.paged.length+plan.resumeIds.length>plan.parent.pending)throw Error('plan_retry_scope');
  const previous=new Set(previousAttempts.flatMap(idsOf));
  const shard=raw.allIds.slice(37700,37800);
  if(shard.length!==100||!shard.includes('2937266'))throw Error('plan_probe_lineage');
  for(const id of ['2937266',...shard.slice(0,6),...shard.slice(-5),...shard.filter(x=>x!=='2937266').slice(10,29)])previous.add(id);
  const fresh=plan.chunks.flatMap(({tile,siteIds})=>{
    const allowed=new Set(raw.tiles[tile]?.ids);
    if(!Array.isArray(siteIds)||!siteIds.length||!siteIds.every(i=>idPattern.test(i)&&allowed.has(i)&&!previous.has(i)))
      throw Error('plan_new_id_scope');
    return siteIds;
  });
  const all=[...plan.paged,...plan.resumeIds,...fresh];
  if(!all.length||new Set(all).size!==all.length||plan.paged.length>5||
     5*plan.paged.length+Math.ceil((plan.resumeIds.length+fresh.length)/5)>60)throw Error('plan_budget_or_duplicate');
  return {paged:plan.paged,group:spreadRetries(plan.resumeIds,fresh)};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const [, , rawPath, requestPath, configDir, output]=process.argv;
  const read=async p=>JSON.parse(await fs.readFile(p,'utf8'));
  const [raw,plan]=await Promise.all([rawPath,requestPath].map(read));
  const number=Number(plan.segmentId);
  if(!/^\d{3}$/.test(plan.segmentId)||number<5)throw Error('plan_file_number');
  const planDir=join(configDir,'ev-provider-plans');
  const files=(await fs.readdir(planDir)).filter(x=>/^\d{3}\.json$/.test(x)).sort();
  const expected=Array.from({length:number-4},(_,i)=>String(i+5).padStart(3,'0')+'.json');
  if(files.join(',')!==expected.join(','))throw Error('plan_history_gap');
  const historicalPaths=[...priorNames.map(x=>join(configDir,x)),...files.slice(0,-1).map(x=>join(planDir,x))];
  const parentHistory=number===5?'ev-checkpoint-fr-segment-004.json':'ev-provider-plans/'+files.at(-2);
  if(plan.parentHistory!=='config/'+parentHistory)throw Error('plan_parent_history');
  const previous=await Promise.all(historicalPaths.map(read));
  const {paged,group}=admit(raw,plan,previous.at(-1),previous);
  if(process.env.EV_PLAN_VALIDATE_ONLY==='1'){
    console.log(JSON.stringify({requested:paged.length+group.length,maxCalls:5*paged.length+Math.ceil(group.length/5)}));
  }else{
    const client=new DirectElectroverseClient({timeoutMs:45000});
    const result=await collectMixed(paged,group,client.request.bind(client));
    await fs.writeFile(output,JSON.stringify(result)+'\n',{mode:0o600,flag:'wx'});
  }
}

import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { setTimeout as sleep } from 'node:timers/promises';
import { DirectElectroverseClient } from './lib/electroverse_direct_client.mjs';
import { collectPaged } from './ev_provider_paged.mjs';
import { diagnose } from './ev_provider_persistent_diagnostic.mjs';

export async function closeTranche(paged,singles, request, wait=()=>sleep(800), now=()=>Date.now()){
  const wanted=[...paged,...singles];
  if(paged.length!==0||singles.length!==15||new Set(wanted).size!==wanted.length||
      wanted.some(id=>typeof id!=='string'||!/^\d{1,20}$/.test(id)))throw Error('close_scope');
  const begin=now(),verified=[],pending=[], attempts=[],pageEvidence=[];
  let halt=null,resumeNotBeforeUtc=null,cursor=0,transports=0;
  let realCalls=0,windowExhausted=false;
  const paced=async(...args)=>{
    if(realCalls>=15)throw Error('close_call_budget');
    if(realCalls)await wait();
    if(now()-begin>=720000||transports>=2){windowExhausted=now()-begin>=720000;return {status:0,ms:0};}
    realCalls++;
    const r=await request(...args);
    if(r.status===0)transports++;
    return r;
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
    if(transports>=2){halt='provider_transport_budget';break;}
    if(r.proof.attempts.some(a=>[401,403,503].includes(a.status))){halt='provider_access_or_unavailable';break;}
  }
  let diagnostics={};
  if(!halt && now()-begin>=720000)halt='window_budget';
  if(!halt&&singles.length){
    const r=await diagnose(singles,paced,noSleep,now,{identityOnly:false});
    attempts.push(...r.proof.attempts);
    cursor+=singles.length;
    verified.push(...r.checkpoint.verified);
    pending.push(...r.checkpoint.pending);
    halt=windowExhausted?'window_budget':r.proof.halt;
    resumeNotBeforeUtc=r.proof.resumeNotBeforeUtc;
    diagnostics=r.proof.diagnostics;
  }
  pending.push(...wanted.slice(cursor).map(id=>({id,reason:'not_attempted'})));
  const explicitPrices=verified.flatMap(x=>x.detail.evses.edges.flatMap(e=>e.node.connectors.edges.map(c=>c.node)))
    .filter(x=>x.isChargingFree===true||x.priceComponents?.length||x.complexPricingDetail?.restrictions?.length).length;
  return {checkpoint:{version:1,scope:'provider_details_before_irve',verified,pending,pageEvidence,halt,resumeNotBeforeUtc},
    proof:{elapsedMs:now()-begin,requested:wanted.length,verified:verified.length,pending:pending.length,attempts,realCalls,diagnostics,
      explicitPrices,halt,resumeNotBeforeUtc,publication:false}};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const [, , parentPath, requestPath, output]=process.argv;
  const read=async p=>JSON.parse(await fs.readFile(p,'utf8'));
  const [parent,plan]=await Promise.all([parentPath,requestPath].map(read));
  const known=new Set([...parent.paged,...parent.resumeIds,...parent.chunks.flatMap(c=>c.siteIds)]);
  if(plan.schemaVersion!==1||plan.scope!=='france_119b_recovery_before_irve'||plan.parentArtifact!==16193616621||
     known.size!==200||![...plan.paged,...plan.single].every(id=>known.has(id)))throw Error('recovery_scope');
  if(process.env.EV_PLAN_VALIDATE_ONLY==='1'){
    const result=await closeTranche(plan.paged,plan.single,async()=>({status:403,ms:0}),async()=>{});
    if(result.proof.requested!==15||result.proof.realCalls!==1||result.proof.halt!=='provider_access_or_unavailable')throw Error('recovery_validation');
  }else{
    const client=new DirectElectroverseClient({timeoutMs:45000});
    const result=await closeTranche(plan.paged,plan.single,client.request.bind(client));
    await fs.writeFile(output,JSON.stringify(result)+'\n',{mode:0o600,flag:'wx'});
  }
}

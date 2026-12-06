import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { setTimeout as sleep } from 'node:timers/promises';
import {DirectElectroverseClient} from './lib/electroverse_direct_client.mjs';
import {PAGED_QUERY} from './ev_provider_paged.mjs';
import {reconcile,textId} from './ev_provider_batch.mjs';
import {isRateLimited} from './lib/electroverse_rate_limit_guard.mjs';
import {cooldown} from './ev_provider_inventory.mjs';
import {classify} from './ev_provider_segment_recovery.mjs';

export const IDENTITY_QUERY='query ElectroverseProviderIdentityDiagnostic($pk:String!) { chargingLocation(pk:$pk){ chargingLocationPk } }';
function fields(e){
  const path=Array.isArray(e?.path)?e.path:[];
  let category='location';
  if(path.includes('priceComponents')||path.includes('complexPricingDetail'))category='pricing';
  else if(path.includes('connectors'))category='connector';
  else if(path.includes('evses'))category='evse';
  return category+'_'+classify(e);
}
export async function diagnose(ids,request,wait=()=>sleep(800),now=()=>Date.now(), {identityOnly=true}={}){
  if(!Array.isArray(ids)||ids.length===0||ids.length>(identityOnly?10:30)||new Set(ids).size!==ids.length||
      ids.some(id=>typeof id!=='string'||!/^\d{1,20}$/.test(id)))throw Error('diagnostic_scope');
  const begin=now(),attempts=[],verified=[],pending=[],details=[],errors={},outcomes={};
  let halt=null,resumeNotBeforeUtc=null,cursor=0,transports=0;
  const call=async(mode,q,args)=>{
    if(attempts.length)await wait();
    if(now()-begin>=360000){halt='window_budget';return null;}
    const r=await request(q,args,{attempts:1});
    attempts.push({mode,status:r.status,elapsedMs:r.ms});
    const categories=(Array.isArray(r.json?.errors)?r.json.errors:[]).map(fields);
    for(const c of categories)errors[c]=(errors[c]??0)+1;
    if(isRateLimited(r)||r.status===503&&r.responseHeaders?.retryAfter){
      halt='provider_wait';resumeNotBeforeUtc=cooldown(r.responseHeaders?.retryAfter,now());
    }else if([401,403,503].includes(r.status)){
      halt='provider_access_or_unavailable';
    }else if(r.status===0&&++transports>=2){
      halt='provider_transport_budget';
    }
    return {r,categories};
  };
  const pend=(id,reason)=>{pending.push({id,reason});outcomes[reason]=(outcomes[reason]??0)+1;};
  for(const id of ids){
    const detail=await call('single_detail',PAGED_QUERY,{pk:id,first:12,after:null});
    if(!detail)break;
    cursor++;
    const {r,categories}=detail;
    if(halt){pend(id,halt);break;}
    const loc=r.json?.data?.chargingLocation;
    if(r.status===200&&!categories.length){
      const x=reconcile([id],{...r,json:{data:{s0:loc}}});
      if(x.verified.length){
        verified.push({...x.verified[0],observedAt:new Date(now()).toISOString()});
        outcomes.single_detail_complete=(outcomes.single_detail_complete??0)+1;
        continue;
      }
      if(x.pending[0]?.reason==='evse_pages_remaining'||x.pending[0]?.reason==='connector_pages_remaining'){
        pend(id,x.pending[0].reason);
        continue;
      }
    }
    if(r.status!==200){pend(id,'single_detail_transport_unverified');continue;}
    if(!identityOnly){pend(id,'single_detail_unresolved');continue;}
    const identity=await call('identity_only',IDENTITY_QUERY,{pk:id});
    if(!identity||halt){pend(id,halt??'identity_not_attempted');break;}
    const present=identity.r.status===200&&!identity.categories.length&&
      textId(identity.r.json?.data?.chargingLocation?.chargingLocationPk)===id;
    const locPresent=textId(loc?.chargingLocationPk)===id;
    const reason=present?'identity_verified_detail_unresolved':'identity_and_detail_unresolved';
    details.push({id,locPresent,identityPresent:present,detailErrors:categories,identityErrors:identity.categories});
    pend(id,reason);
  }
  for(const id of ids.slice(cursor))pend(id,'not_attempted');
  const explicitPrices=verified.flatMap(x=>x.detail.evses.edges.flatMap(e=>e.node.connectors.edges.map(c=>c.node)))
    .filter(x=>x.isChargingFree===true||x.priceComponents?.length||x.complexPricingDetail?.restrictions?.length).length;
  return {checkpoint:{version:1,scope:'provider_details_before_irve',verified,pending,details,halt,resumeNotBeforeUtc},
    proof:{elapsedMs:now()-begin,requested:ids.length,verified:verified.length,pending:pending.length,attempts,diagnostics:errors,outcomes,
      explicitPrices,halt,resumeNotBeforeUtc,publication:false}};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const [, , parentPath, priorPath, requestPath, output]=process.argv;
  const read=async p=>JSON.parse(await fs.readFile(p,'utf8'));
  const [parent,prior,plan]=await Promise.all([parentPath,priorPath,requestPath].map(read));
  const universe=new Set(parent.chunks.flatMap(c=>c.siteIds));
  const exclude=new Set([...parent.paged,...parent.resumeIds,...prior.ids]);
  if(plan.schemaVersion!==1||plan.scope!=='france_010_residual_before_irve'||
    plan.parentArtifact!==15995400527||plan.ids.length!==16||universe.size!==100||exclude.size!==34||
    !plan.ids.every(i=>universe.has(i)&&!exclude.has(i)))throw Error('recovery_scope');
  if(process.env.EV_PLAN_VALIDATE_ONLY==='1'){
    const r=await diagnose(plan.ids,async()=>({status:403,ms:0}),async()=>{},()=>Date.now(),{identityOnly:false});
    if(r.proof.requested!==16||r.proof.attempts.length!==1||r.proof.halt!=='provider_access_or_unavailable')throw Error('recovery_validation');
  }else{
    const client=new DirectElectroverseClient({timeoutMs:45000});
    const result=await diagnose(plan.ids,client.request.bind(client),undefined,undefined,{identityOnly:false});
    const proof={...result.proof,realCalls:result.proof.attempts.length};
    await fs.writeFile(output,JSON.stringify({...result,proof})+'\n',{mode:0o600,flag:'wx'});
  }
}

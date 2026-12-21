import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {SOURCE} from './ev_fr_after.mjs';

const file=name=>new URL('./ev_fr_profiles/'+name,import.meta.url);
const hash=name=>createHash('sha256').update(readFileSync(file(name))).digest('hex');
function require(ok,code='UNREVIEWED_PROFILE'){
  if(!ok)throw Error(code);
}

// Access evidence, transport and quota are versioned together on reviewed main.
// Dispatch inputs cannot supply URLs, headers, module paths or grants.
export function supplierGate(kind,id,now=Date.now()){
  require(['fixture','provider'].includes(kind),'NO_VERIFIED_ACCESS');
  require(id,'NO_VERIFIED_ACCESS');
  require(/^[a-z][a-z0-9-]{1,47}$/.test(id));
  const matches=JSON.parse(readFileSync(file('registry.json'))).filter(p=>p.id===id);
  require(matches.length===1);
  const p=matches[0];
  require(p.kind===kind&&p.source===SOURCE&&p.country==='FR'&&
    ['inventory','details','tariffs'].every(k=>p.scope.includes(k))&&
    p.proof===hash(id+'.txt')&&p.transport===hash(id+'.mjs')&&
    Number.isSafeInteger(p.minIntervalMs)&&p.minIntervalMs>=0&&Number.isSafeInteger(p.maxCalls)&&p.maxCalls>0);
  require(Date.parse(p.validFrom)<=now&&now<Date.parse(p.expires),'EXPIRED_PROFILE');
  if(kind==='provider'){
    require(p.id!=='fixture'&&p.approved===true&&p.coversAutomatedCollection===true&&
      p.redactionReviewed===true&&p.grantReference&&p.reviewCommit?.match(/^[0-9a-f]{40}$/)&&
      /^fr-live-[a-z0-9-]{8,40}$/.test(p.generation));
  }
  return Object.freeze(p);
}

export async function openProfile(kind,id){
  const profile=supplierGate(kind,id);
  const api=await import(file(profile.id+'.mjs'));
  const client=await api.open();
  require(typeof client.tileReply==='function'&&typeof client.detailReply==='function');
  // Rate budgets must also be checked against the authorized provider's durable window.
  if(kind==='provider')require(typeof client.reserve==='function'&&typeof client.project==='function');
  let calls=0,last=0;
  const wrap=method=>async(...args)=>{
    require(++calls<=profile.maxCalls,'PROFILE_CALL_LIMIT');
    const delay=last+profile.minIntervalMs-Date.now();
    if(delay>0)await new Promise(r=>setTimeout(r,delay));
    if(kind==='provider')require(await client.reserve(method)===true,'QUOTA_NOT_CONFIRMED');
    supplierGate(kind,id);
    last=Date.now();
    const response=await client[method](...args);
    if(kind==='fixture')return response;
    const clean=await client.project(response);
    require(clean.status===response.status&&clean.retryAfter===response.retryAfter&&
      clean.responseHeaders?.retryAfter===response.responseHeaders?.retryAfter&&
      clean.quotaUntil===response.quotaUntil,'GUARD_MISMATCH');
    return clean;
  };
  return {profile,tileReply:wrap('tileReply'),detailReply:wrap('detailReply')};
}

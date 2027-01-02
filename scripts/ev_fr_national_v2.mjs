// France national v2; deliberately isolated from ev_fr_after.mjs v1.
// Pure state reducer and CAS protocol. This module has no network or supplier transport.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {read as readV1} from './ev_fr_after.mjs';
const schema='fr-national/v2';
export const digest=x=>createHash('sha256').update(JSON.stringify(x)+'\n').digest('hex');
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const gid=x=>typeof x==='string'&&/^fr-(?:live-)?national-[a-z0-9-]{8,40}$/.test(x);
const ids=x=>Array.isArray(x)&&x.every(s=>typeof s==='string'&&/^\d{1,20}$/.test(s))&&new Set(x).size===x.length;
const sorted=x=>[...x].sort();
const plain=x=>JSON.parse(JSON.stringify(x));
// Key order and content are unchanged. Immutable strings are shared; every mutable container is copied.
const clone=s=>({...s,done:[...s.done],queue:[...s.queue],retry:[...s.retry],reports:s.reports.map(r=>({...r})),
  attempts:{...s.attempts},claim:plain(s.claim),...(s.recovery===undefined?{}:{recovery:plain(s.recovery)})});
const retryable=new Set(['evse_pages_remaining','local_deadline','provider_wait','provider_transport_unverified']);
const eq=(a,b)=>assert.deepEqual(a,b);
// Bounded transport recovery. A status 0 is neither a supplier refusal nor a proven local deadline: the
// journal stays stopped, a cooldown elapses, then one minimal real probe must succeed before normal lots resume.
export const RECOVERY=Object.freeze({limit:3,cooldownsMs:[900000,3600000,14400000],cleanLots:3,probeSites:5});
// Recorded in each reservation, so every earlier event keeps replaying with the plan it was reserved under.
// The pinned collector admits five paged sites and sixty calls: five calls per paged site, one per five grouped sites.
export const MIXED='mixed-v1';
// Same lots, then a complementary pass: once the queue is empty, sites the supplier answered with an error are asked
// again together, 200 per lot, at most three attempts in all. A site over its page budget needs another collector.
export const COMPLEMENT='complement-v1';
// Same lots and same pass, and large sites are read to their last page: an answer that says "more pages" is not a failure, a
// site over five pages waits until nothing else is left, then up to thirty such sites share the sixty calls of a lot.
export const LARGE='large-v1';
const again=plan=>plan===COMPLEMENT||plan===LARGE;
const askedAgain=new Set(['provider_site_graphql_error','provider_page_unverified','connector_detail_unverified']);
export const failures=s=>s.reports.filter(r=>!r.resolution&&r.attempts<3&&askedAgain.has(r.reason))
  .sort((a,b)=>a.attempts-b.attempts||(a.id<b.id?-1:1)).map(r=>r.id);
const TAIL=30;
const ABANDONED_MS=6*3600000;
const transportHalt='provider_transport_budget';
const noRecovery=()=>({count:0,haltedAt:0,probe:null,clean:0});
function check(s){
  assert(s.schema===schema&&gid(s.generation)&&hex(s.inventoryPin)&&hex(s.geometryPin)&&hex(s.sourceReceipt));
  assert(Number.isSafeInteger(s.lot)&&s.lot>=0&&Number.isSafeInteger(s.due)&&s.due>=0);
  assert(ids(s.selected)&&ids(s.done)&&ids(s.queue)&&ids(s.reports.map(r=>r.id)));
  const all=[...s.done,...s.queue,...s.reports.map(r=>r.id)];
  // Same exact partition as comparing the sorted lists: unique IDs, equal size, every ID selected, selection ordered.
  const queued=new Set(s.queue), selected=new Set(s.selected);
  assert(new Set(all).size===all.length&&all.length===selected.size&&all.every(x=>selected.has(x)));
  assert(s.selected.every((x,i)=>i===0||s.selected[i-1]<x));
  assert(ids(s.retry)&&s.retry.every(x=>queued.has(x)));
  if(s.long!==undefined)assert(ids(s.long)&&s.long.every(x=>queued.has(x)));
  assert(Object.entries(s.attempts).every(([id,n])=>selected.has(id)&&Number.isSafeInteger(n)&&n>=0));
  assert(s.reports.every(r=>typeof r.reason==='string'&&r.reason&&Number.isSafeInteger(r.attempts)&&r.attempts>=0));
  assert(['verified','in-flight'].includes(s.stage));
  if(s.stage==='in-flight')assert(s.claim&&hex(s.claim.parent)&&s.claim.request);
  else assert(s.claim===null);
  if(s.recovery!==undefined){
    const v=s.recovery;
    eq(Object.keys(v).sort(),['clean','count','haltedAt','probe']);
    assert(Number.isSafeInteger(v.count)&&v.count>=0&&v.count<=RECOVERY.limit&&Number.isSafeInteger(v.haltedAt)&&v.haltedAt>=0);
    assert(Number.isSafeInteger(v.clean)&&v.clean>=0&&v.clean<RECOVERY.cleanLots);
    assert(v.probe===null||(ids(v.probe)&&v.probe.length>0&&v.probe.length<=RECOVERY.probeSites&&v.probe.every(x=>queued.has(x))&&!s.stop&&v.count>0));
  }
}
export function parent(s){check(s);return digest(s)}
function base({generation,selected,inventoryPin,geometryPin,sourceReceipt,done=[],reports=[],due=0}){
  assert(ids(selected)&&ids(done)&&ids(reports.map(r=>r.id)));
  const seen=new Set([...done,...reports.map(r=>r.id)]),scope=new Set(selected);assert(seen.size===done.length+reports.length&&[...seen].every(x=>scope.has(x)));
  const s={schema,generation,inventoryPin,geometryPin,sourceReceipt,selected:sorted(selected),done:sorted(done),
    queue:sorted(selected.filter(x=>!seen.has(x))),reports:[...reports].sort((a,b)=>a.id.localeCompare(b.id)),
    retry:[],attempts:Object.fromEntries(reports.map(x=>[x.id,x.attempts])),lot:0,due,
    stop:null,stage:'verified',claim:null,previous:null};
  check(s);return s;
}
export async function initializeFromPilot({root,generation,selected,geometryPin,inventoryPin,journalPin}){
  assert(gid(generation)&&hex(geometryPin)&&hex(inventoryPin)&&hex(journalPin));
  const bytes=readFileSync(resolve(root,'lot-000000/raw.json'));
  assert(createHash('sha256').update(bytes).digest('hex')===inventoryPin,'inventory pin mismatch');
  const first=JSON.parse(bytes);
  const expected=Object.keys(first.inventory.tiles);
  const {state,parent:receipt,count}=await readV1(root,'fr-live-20261221-02',expected,journalPin);
  assert(count===112&&receipt===journalPin&&state.done.length===5369&&state.queue.length===0&&state.deferred.length===323);
  const offered=new Set(first.inventory.allIds);assert(ids(selected)&&selected.every(id=>offered.has(id)));
  const done=state.done.filter(id=>selected.includes(id));
  assert(done.length===state.done.length,'pilot success outside national selection must be reviewed');
  const deferred=new Set(state.deferred),latest=new Map();
  for(let i=1;i<count;i++){
    const raw=JSON.parse(readFileSync(resolve(root,'lot-'+String(i).padStart(6,'0')+'/raw.json')));
    for(const row of raw.result.checkpoint.pending)if(deferred.has(row.id)&&row.reason!=='not_attempted')latest.set(row.id,row);
  }
  const reports=state.deferred.map(id=>{
    const row=latest.get(id);assert(row,'missing deferred evidence');
    return {id,reason:row.reason,attempts:state.attempts[id],resolution:null,originReceipt:journalPin};
  });
  assert(reports.every(r=>selected.includes(r.id)));
  return base({generation,selected,geometryPin,inventoryPin,sourceReceipt:receipt,done,reports,due:state.due});
}
// Exact old receipt plus scope proof must be checked by the admission layer before calling.
export function initializeFixture(args){return base(args)}
export function next(s,now,plan){check(s);return nextOf(s,now,plan)}
function nextOf(s,now,plan){
  assert([undefined,MIXED,COMPLEMENT,LARGE].includes(plan),'UNKNOWN_PLAN');
  assert(Number.isSafeInteger(now)&&now>=0);
  if(s.stage!=='verified')return {kind:'hold',reason:'unresolved_reservation'};
  // A halt recorded before this contract has no recovery field: recover() enforces its cooldown from the event itself.
  if(s.stop===transportHalt){
    const v=s.recovery??{count:0,haltedAt:0};
    if(again(plan)&&!s.queue.length&&!failures(s).length)return s.reports.some(r=>!r.resolution)?{kind:'review',count:s.reports.filter(r=>!r.resolution).length}:{kind:'terminal'};
    if(v.count>=RECOVERY.limit)return {kind:'hold',reason:'transport_recovery_exhausted'};
    const until=Math.max(s.due,v.haltedAt+RECOVERY.cooldownsMs[v.count]);
    return now<until?{kind:'wait',until}:{kind:'recover'};
  }
  if(s.stop)return {kind:'hold',reason:s.stop};
  if(now<s.due)return {kind:'wait',until:s.due};
  if(s.recovery?.probe)return {kind:'collect',request:{paged:[],group:s.recovery.probe}};
  if(plan===LARGE&&s.queue.length&&s.retry.length===s.queue.length){
    const long=new Set(s.long??[]);
    return {kind:'collect',request:{paged:[...s.retry.filter(x=>!long.has(x)),...s.retry.filter(x=>long.has(x))].slice(0,TAIL),group:[],whole:true}};
  }
  if(plan!==undefined&&s.queue.length){
    const long=new Set(plan===LARGE?s.long??[]:[]),paged=s.retry.filter(x=>!long.has(x)).slice(0,5),held=new Set(s.retry),limit=Math.min(200,5*(60-5*paged.length));
    return {kind:'collect',request:{paged,group:s.queue.filter(x=>!held.has(x)).slice(0,limit)}};
  }
  if(s.retry.length)return {kind:'collect',request:{paged:s.retry.slice(0,5),group:[]}};
  if(s.queue.length)return {kind:'collect',request:{paged:[],group:s.queue.slice(0,200)}};
  if(again(plan)){
    const group=failures(s).slice(0,200);
    if(group.length)return {kind:'collect',request:{paged:[],group},complement:true};
  }
  if(s.reports.some(r=>!r.resolution))return {kind:'review',count:s.reports.filter(r=>!r.resolution).length};
  return {kind:'terminal'};
}
export function reserve(s,expected,now,run,plan){
  assert(parent(s)===expected,'STALE_HANDOFF');return reserveAt(s,expected,now,run,plan);
}
function reserveAt(s,expected,now,run,plan){
  assert(typeof run==='string'&&/^[a-zA-Z0-9-]+$/.test(run));
  const n=nextOf(s,now,plan);assert(n.kind==='collect','NOT_READY');
  const after=clone(s);
  after.stage='in-flight';after.claim={parent:expected,request:n.request,run,startedAt:now,...(plan===LARGE?{plan}:{})};
  if(n.complement){
    // The earlier report travels with the claim: a site that is not reached goes back to it unchanged.
    const asked=new Set(n.request.group);
    after.claim.complement=after.reports.filter(r=>asked.has(r.id));
    after.reports=after.reports.filter(r=>!asked.has(r.id));after.queue=sorted([...after.queue,...asked]);
  }
  check(after);return after;
}
// Append-only recovery of one halted transport, bound to the immediately preceding verified event. `last` must be
// that exact event; the journal adapter also binds its raw SHA-256. No completed site is ever requeued.
export function recover(s,expected,now,last){
  assert(parent(s)===expected,'STALE_HANDOFF');return recoverAt(s,expected,now,last);
}
function recoverAt(s,expected,now,last){
  assert(s.stage==='verified','STALE_HANDOFF');
  assert(s.stop===transportHalt,'RECOVERY_NOT_TRANSPORT');
  const c=last?.result?.checkpoint,p=last?.result?.proof;
  assert(last?.kind==='verified'&&c?.halt===transportHalt&&p?.halt===transportHalt,'RECOVERY_EVIDENCE');
  const codes=p.attempts.map(a=>a.status);
  assert(codes.length>0&&codes.every(x=>x===200||x===0)&&codes.at(-1)===0,'RECOVERY_NOT_TRANSPORT_ONLY');
  assert(last.quotaUntil===0&&last.retryAfterUntil===0&&c.resumeNotBeforeUtc===null,'RECOVERY_PROVIDER_PAUSE');
  const prior=s.recovery??{count:0,haltedAt:last.finishedAt,probe:null,clean:0};
  assert(prior.haltedAt===last.finishedAt,'RECOVERY_EVIDENCE');
  assert(prior.count<RECOVERY.limit,'RECOVERY_EXHAUSTED');
  assert(Number.isSafeInteger(now)&&now>=Math.max(s.due,last.finishedAt+RECOVERY.cooldownsMs[prior.count]),'RECOVERY_COOLDOWN');
  const queued=new Set(s.queue);
  const failed=c.pending.filter(x=>x.reason==='provider_transport_unverified'&&queued.has(x.id)).map(x=>x.id);
  const some=(failed.length?failed:s.queue).slice(0,RECOVERY.probeSites);
  // With nothing queued, the bounded recovery only reopens the complementary pass.
  assert(some.length||failures(s).length,'RECOVERY_NO_PROBE');
  const probe=some.length?some:null;
  const after=clone(s);
  after.stop=null;after.recovery={count:prior.count+1,haltedAt:prior.haltedAt,probe,clean:0};after.previous=expected;
  check(after);return after;
}
// Result contract is the existing collector checkpoint/proof; no transport is called here.
export function verify(s,expected,run,result,finishedAt,quotaUntil=0,retryAfterUntil=0){
  assert(parent(s)===expected,'STALE_HANDOFF');return verifyAt(s,expected,run,result,finishedAt,quotaUntil,retryAfterUntil);
}
function verifyAt(s,expected,run,result,finishedAt,quotaUntil=0,retryAfterUntil=0){
  assert(s.stage==='in-flight'&&s.claim.run===run,'STALE_HANDOFF');
  assert(Number.isSafeInteger(finishedAt)&&finishedAt>=s.claim.startedAt);
  assert([quotaUntil,retryAfterUntil].every(x=>Number.isSafeInteger(x)&&x>=0));
  const {checkpoint:c,proof:p}=result;
  const asked=[...s.claim.request.group,...s.claim.request.paged];
  const ok=c.verified.map(x=>x.id),pending=c.pending.map(x=>x.id);
  assert(c.scope==='provider_details_before_irve'&&p.publication===false&&p.requested===asked.length&&p.verified===ok.length&&p.pending===pending.length);
  assert(ids([...ok,...pending]));eq(sorted([...ok,...pending]),sorted(asked));
  assert(p.halt===c.halt&&p.resumeNotBeforeUtc===c.resumeNotBeforeUtc&&Number.isSafeInteger(p.realCalls)&&p.realCalls>0&&p.realCalls<=60);
  assert(Array.isArray(p.attempts)&&p.attempts.length===p.realCalls&&p.attempts.every(a=>Number.isInteger(a.status)));
  for(const row of c.verified){
    assert(String(row.detail.chargingLocationPk)===row.id&&Date.parse(row.observedAt)>=s.claim.startedAt&&Date.parse(row.observedAt)<=finishedAt);
    const conn=x=>{assert(x.pageInfo.hasNextPage===false&&Array.isArray(x.edges)&&x.edges.every(e=>e.node?.pk!=null&&String(e.node.pk))&&new Set(x.edges.map(e=>String(e.node.pk))).size===x.edges.length);return x.edges.map(e=>e.node)};
    for(const evse of conn(row.detail.evses))conn(evse.connectors);
  }
  const codes=p.attempts.map(a=>a.status),bad=codes.findIndex(x=>[401,403,429].includes(x));
  assert(bad<0||bad===codes.length-1,'requests after provider refusal');
  const after=clone(s);after.stage='verified';after.claim=null;after.previous=expected;after.lot++;
  const waitUntil=c.resumeNotBeforeUtc==null?0:Date.parse(c.resumeNotBeforeUtc);
  assert(Number.isSafeInteger(waitUntil)&&waitUntil>=0);
  after.due=Math.max(s.due,quotaUntil,retryAfterUntil,waitUntil);
  if(codes.includes(401)||codes.includes(403))after.stop='access';
  else if(codes.includes(429)||c.halt==='provider_wait')after.due=Math.max(after.due,finishedAt+900000);
  else if(c.halt)after.stop=c.halt;
  const remove=new Set(ok);after.done=sorted([...after.done,...ok]);
  const earlier=new Map((s.claim.complement??[]).map(r=>[r.id,r]));
  const large=s.claim.plan===LARGE,long=new Set(s.long??[]);
  for(const row of c.pending){
    if(row.reason==='not_attempted'){
      if(earlier.has(row.id)){remove.add(row.id);after.reports.push({...earlier.get(row.id)})}
      continue;
    }
    if(large&&row.reason==='page_budget'&&s.claim.request.group.length){long.add(row.id);continue}
    // More pages: the site stays in the queue with at least one reading page by page left, whatever failed before.
    if(large&&row.reason==='evse_pages_remaining'){after.attempts[row.id]=Math.min(2,(after.attempts[row.id]??0)+1);continue}
    const attempts=(after.attempts[row.id]??0)+1;after.attempts[row.id]=attempts;
    if(attempts>=3||!retryable.has(row.reason)){
      remove.add(row.id);after.reports.push({id:row.id,reason:row.reason,attempts,resolution:null,originReceipt:digest(result)});
    }
  }
  after.queue=after.queue.filter(id=>!remove.has(id));
  after.retry=after.queue.filter(id=>(after.attempts[id]??0)>0);
  if(large)after.long=after.queue.filter(id=>long.has(id));
  after.reports.sort((a,b)=>a.id.localeCompare(b.id));
  if(after.stop===transportHalt&&s.recovery!==undefined)after.recovery={...s.recovery,haltedAt:finishedAt,probe:null,clean:0};
  else if(after.recovery){
    if(after.stop)after.recovery={...after.recovery,probe:null};
    else if(after.recovery.probe){
      // Only an answered, halt-free request ends the probe. A 429 keeps the same probe after the supplier's delay.
      const left=after.recovery.probe.filter(id=>after.queue.includes(id));
      after.recovery.probe=codes.every(x=>x===200)||!left.length?null:left;
    }else if(after.recovery.count&&codes.every(x=>x===200)){
      // Several consecutive clean lots close the incident; an isolated success does not restore the budget.
      after.recovery.clean++;if(after.recovery.clean>=RECOVERY.cleanLots)after.recovery=noRecovery();
    }else after.recovery.clean=0;
  }
  check(after);return after;
}
// One journal transition, shared by the collector and the independent consumer. `prior` is {bytes,event} of the
// immediately preceding event file, so a recovery is bound to the exact raw evidence it reviewed.
// `s` must be a checked initial state or the result of the previous step: every transition checks its own result.
export function step(s,event,prior){
  const pin=digest(s);
  if(event.kind==='reservation')return reserveAt(s,pin,event.startedAt,event.run,event.plan);
  if(event.kind==='verified')return verifyAt(s,pin,event.run,event.result,event.finishedAt,event.quotaUntil,event.retryAfterUntil);
  if(event.kind==='recovery'){
    assert(event.providerCalls===0&&event.published===false&&/^[a-zA-Z0-9-]+$/.test(event.run),'NATIONAL_JOURNAL_EVENT');
    assert(event.evidencePin===createHash('sha256').update(prior.bytes).digest('hex'),'RECOVERY_EVIDENCE_PIN');
    return recoverAt(s,pin,event.startedAt,prior.event);
  }
  throw Error('NATIONAL_JOURNAL_EVENT');
}
// Trusted-admission caller must bind the evidence to a review receipt; this module does not claim
// authenticity or provider cursor validity. A generic report is not enough to requeue a site.
export function resolveReport(s,expected,{id,action,proof,transient=false,terminal=false}){
  assert(parent(s)===expected&&s.stage==='verified'&&!s.stop,'STALE_HANDOFF');
  assert(hex(proof));const r=s.reports.find(x=>x.id===id);assert(r&&!r.resolution);
  const after=clone(s);
  if(action==='retry'){
    assert(transient&&r.attempts<3,'reviewed transient evidence and remaining budget required');
    after.reports=after.reports.filter(x=>x.id!==id);after.queue=sorted([...after.queue,id]);after.retry=sorted([...after.retry,id]);
  }else if(action==='terminal'){
    assert(terminal,'explicit terminal source evidence required');
    after.reports.find(x=>x.id===id).resolution={action,proof};
  }else throw Error('UNREVIEWED_REPORT');
  after.previous=expected;check(after);return after;
}
// Why a generation may be followed by the next one, or null while it still has work or an unanswered refusal.
// Sites still in error are never lost: the next inventory asks all of them again.
export function closing(s,now){
  check(s);
  if(s.stage==='in-flight')return now-s.claim.startedAt>=ABANDONED_MS?'abandoned_reservation':null;
  const n=nextOf(s,now,COMPLEMENT);
  if(n.kind==='terminal'||n.kind==='review')return n.kind;
  return n.kind==='hold'&&n.reason==='transport_recovery_exhausted'?n.reason:null;
}
export function renew(s,expected,now,args){
  assert(parent(s)===expected&&closing(s,now)&&now>=s.due,'TERMINAL_REQUIRED');
  assert(args.generation!==s.generation&&args.inventoryPin!==s.inventoryPin,'FRESH_INVENTORY_REQUIRED');
  const after=base({...args,sourceReceipt:expected,due:Math.max(now,args.due??0),done:[],reports:[]});
  after.recovery=noRecovery();after.previous=expected;check(after);return after;
}
// Recurring generations: one per admitted weekday, named after it. The reviewed rule replaces a manual admission per
// cycle; supplier identity, access, code, geometry and limits stay those of the reviewed manifest.
const cycle=/^fr-live-national-(20\d\d)(\d\d)(\d\d)-01$/;
const admittedDay=(r,day)=>r?.approved===true&&/^20\d\d-\d\d-\d\d$/.test(r.from)&&Array.isArray(r.weekdays)&&r.weekdays.length>0&&r.weekdays.length<=2&&
  r.weekdays.every(d=>Number.isInteger(d)&&d>=0&&d<=6)&&day>=r.from&&r.weekdays.includes(new Date(day+'T00:00:00Z').getUTCDay());
export function slotGeneration(renewal,now){
  for(let i=0;i<7;i++){
    const day=new Date(now-i*86400000).toISOString().slice(0,10);
    if(admittedDay(renewal,day))return 'fr-live-national-'+day.replaceAll('-','')+'-01';
  }
  return null;
}
export function manifestFor(manifest,{generation,inventoryPin,selected}){
  if(generation===manifest?.generation)return manifest;
  const day=cycle.exec(generation)?.slice(1).join('-'),r=manifest?.renewal;
  assert(day&&admittedDay(r,day),'NO_REVIEWED_RENEWAL');
  assert(Number.isSafeInteger(r.minSites)&&selected.length>=r.minSites&&selected.length<=r.maxSites,'RENEWAL_SCOPE');
  const {bootstrap,previous,renewal,...shared}=manifest;
  return {...shared,generation,inventoryPin,selectionPin:digest(selected),bootstrap:{kind:'renewal'}};
}
// Native git ref compare-and-swap. No network; tested against an isolated bare/local repo.
// Active refs are prohibited; a production adapter must use its standard scoped Git CAS and access reviewer.
import {execFileSync} from 'node:child_process';
export function casLocal(repo,ref,expected,nextCommit){
  assert(/^refs\/heads\/review\/ev-fr-national-fixture-[a-z0-9-]+$/.test(ref));
  assert(/^[a-f0-9]{40}$/.test(expected)&&/^[a-f0-9]{40}$/.test(nextCommit));
  execFileSync('git',['-C',repo,'update-ref',ref,nextCommit,expected],{stdio:['ignore','ignore','pipe']});
}

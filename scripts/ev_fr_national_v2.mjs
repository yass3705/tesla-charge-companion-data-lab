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
const clone=x=>JSON.parse(JSON.stringify(x));
const retryable=new Set(['evse_pages_remaining','local_deadline','provider_wait','provider_transport_unverified']);
const eq=(a,b)=>assert.deepEqual(a,b);
function check(s){
  assert(s.schema===schema&&gid(s.generation)&&hex(s.inventoryPin)&&hex(s.geometryPin)&&hex(s.sourceReceipt));
  assert(Number.isSafeInteger(s.lot)&&s.lot>=0&&Number.isSafeInteger(s.due)&&s.due>=0);
  assert(ids(s.selected)&&ids(s.done)&&ids(s.queue)&&ids(s.reports.map(r=>r.id)));
  const all=[...s.done,...s.queue,...s.reports.map(r=>r.id)];
  assert(ids(all));eq(sorted(all),s.selected);
  const queued=new Set(s.queue), selected=new Set(s.selected);
  assert(ids(s.retry)&&s.retry.every(x=>queued.has(x)));
  assert(Object.entries(s.attempts).every(([id,n])=>selected.has(id)&&Number.isSafeInteger(n)&&n>=0));
  assert(s.reports.every(r=>typeof r.reason==='string'&&r.reason&&Number.isSafeInteger(r.attempts)&&r.attempts>=0));
  assert(['verified','in-flight'].includes(s.stage));
  if(s.stage==='in-flight')assert(s.claim&&hex(s.claim.parent)&&s.claim.request);
  else assert(s.claim===null);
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
export function next(s,now){
  check(s);assert(Number.isSafeInteger(now)&&now>=0);
  if(s.stage!=='verified')return {kind:'hold',reason:'unresolved_reservation'};
  if(s.stop)return {kind:'hold',reason:s.stop};
  if(now<s.due)return {kind:'wait',until:s.due};
  if(s.retry.length)return {kind:'collect',request:{paged:s.retry.slice(0,5),group:[]}};
  if(s.queue.length)return {kind:'collect',request:{paged:[],group:s.queue.slice(0,200)}};
  if(s.reports.some(r=>!r.resolution))return {kind:'review',count:s.reports.filter(r=>!r.resolution).length};
  return {kind:'terminal'};
}
export function reserve(s,expected,now,run){
  assert(parent(s)===expected,'STALE_HANDOFF');
  assert(typeof run==='string'&&/^[a-zA-Z0-9-]+$/.test(run));
  const n=next(s,now);assert(n.kind==='collect','NOT_READY');
  const after=clone(s);
  after.stage='in-flight';after.claim={parent:expected,request:n.request,run,startedAt:now};
  check(after);return after;
}
// Result contract is the existing collector checkpoint/proof; no transport is called here.
export function verify(s,expected,run,result,finishedAt,quotaUntil=0,retryAfterUntil=0){
  assert(parent(s)===expected&&s.stage==='in-flight'&&s.claim.run===run,'STALE_HANDOFF');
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
  for(const row of c.pending){
    if(row.reason==='not_attempted')continue;
    const attempts=(after.attempts[row.id]??0)+1;after.attempts[row.id]=attempts;
    if(attempts>=3||!retryable.has(row.reason)){
      remove.add(row.id);after.reports.push({id:row.id,reason:row.reason,attempts,resolution:null,originReceipt:digest(result)});
    }
  }
  after.queue=after.queue.filter(id=>!remove.has(id));
  after.retry=after.queue.filter(id=>(after.attempts[id]??0)>0);
  after.reports.sort((a,b)=>a.id.localeCompare(b.id));
  check(after);return after;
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
export function renew(s,expected,now,args){
  assert(parent(s)===expected&&next(s,now).kind==='terminal','TERMINAL_REQUIRED');
  assert(args.generation!==s.generation&&args.inventoryPin!==s.inventoryPin,'FRESH_INVENTORY_REQUIRED');
  const after=base({...args,sourceReceipt:expected,due:Math.max(now,args.due??0),done:[],reports:[]});
  after.previous=expected;return after;
}
// Native git ref compare-and-swap. No network; tested against an isolated bare/local repo.
// Active refs are prohibited; a production adapter must use its standard scoped Git CAS and access reviewer.
import {execFileSync} from 'node:child_process';
export function casLocal(repo,ref,expected,nextCommit){
  assert(/^refs\/heads\/review\/ev-fr-national-fixture-[a-z0-9-]+$/.test(ref));
  assert(/^[a-f0-9]{40}$/.test(expected)&&/^[a-f0-9]{40}$/.test(nextCommit));
  execFileSync('git',['-C',repo,'update-ref',ref,nextCommit,expected],{stdio:['ignore','ignore','pipe']});
}

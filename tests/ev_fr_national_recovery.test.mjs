import assert from 'node:assert/strict';
import {test} from 'node:test';
import {mkdtempSync,rmSync,readFileSync,readdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
import {parent,digest,initializeFixture,next,reserve,recover,verify,step,renew,RECOVERY,MIXED} from '../scripts/ev_fr_national_v2.mjs';
import {initializeNativeFixture,executeFixture} from '../scripts/ev_fr_national_entry.mjs';
import {inspectNational,epochAt} from '../scripts/ev_fr_national_tcc_source.mjs';
import {classify,transport} from '../scripts/ev_fr_profiles/historical.mjs';
const hex=x=>String(x).repeat(64),sha=x=>String(x).repeat(40),iso=t=>new Date(t).toISOString();
const t=1797930000000,halt='provider_transport_budget',quarter=900000;
const args={generation:'fr-national-fixture-20261224',selected:Array.from({length:900},(_,i)=>String(1000+i)),inventoryPin:hex(1),geometryPin:hex(2),sourceReceipt:hex(3)};
// Exact shape of the historical collector: five sites per grouped call, a status 0 halts and leaves the rest unattempted.
const answer=(request,at,codes)=>{
  const asked=[...request.group,...request.paged],bad=codes.findIndex(x=>x!==200),verified=[],pending=[];
  asked.forEach((id,i)=>{const call=Math.floor(i/5);
    if(bad<0||call<bad)verified.push({id,observedAt:iso(at),detail:{chargingLocationPk:id,evses:{pageInfo:{hasNextPage:false},edges:[]}}});
    else pending.push({id,reason:call>bad?'not_attempted':codes[bad]===0?'provider_transport_unverified':codes[bad]===429?'provider_wait':'provider_access_or_unavailable'})});
  const h=bad<0?null:codes[bad]===0?halt:codes[bad]===429?'provider_wait':'provider_access_or_unavailable';
  return {checkpoint:{scope:'provider_details_before_irve',verified,pending,halt:h,resumeNotBeforeUtc:null},
    proof:{publication:false,requested:asked.length,verified:verified.length,pending:pending.length,halt:h,resumeNotBeforeUtc:null,realCalls:codes.length,attempts:codes.map(status=>({status}))}};
};
const run=(s,at,codes,{quota=0}={})=>{const c=reserve(s,parent(s),at,'r');const ok=codes??Array(Math.ceil((c.claim.request.group.length||c.claim.request.paged.length)/5)).fill(200);
  const last={kind:'verified',run:'r',result:answer(c.claim.request,at+5,ok),finishedAt:at+10,quotaUntil:quota,retryAfterUntil:quota};
  return {s:verify(c,parent(c),'r',last.result,last.finishedAt,quota,quota),last}};
const halted=(at=t)=>run(initializeFixture(args),at,[200,200,0]);

test('one untyped transport halt is recovered once, after its cooldown, by the exact failed request only',()=>{
  const {s,last}=halted();
  assert.equal(s.stop,halt);assert.equal(s.done.length,10);assert.equal(s.recovery,undefined);
  assert.throws(()=>reserve(s,parent(s),t+quarter*9,'x'),/NOT_READY/);
  assert.throws(()=>recover(s,parent(s),last.finishedAt+quarter-1,last),/RECOVERY_COOLDOWN/);
  assert.throws(()=>recover(s,hex(9),last.finishedAt+quarter,last),/STALE_HANDOFF/);
  const r=recover(s,parent(s),last.finishedAt+quarter,last);
  assert.deepEqual(r.recovery.probe,['1010','1011','1012','1013','1014']);
  assert.deepEqual(next(r,last.finishedAt+quarter).request,{paged:[],group:r.recovery.probe});
  assert.deepEqual(r.done,s.done);assert.deepEqual(r.queue,s.queue);assert.equal(r.previous,parent(s));
  assert.throws(()=>recover(r,parent(r),last.finishedAt+quarter*9,last),/RECOVERY_NOT_TRANSPORT/);
  const p=run(r,last.finishedAt+quarter,[200]).s;
  assert.equal(p.recovery.probe,null);assert.equal(p.recovery.count,1);assert.equal(p.done.length,15);
  assert.equal(next(p,p.due).request.group.length,200);
});
test('refusals, supplier pauses, mixed statuses and unrelated evidence never open a recovery',()=>{
  const {s,last}=halted(),at=last.finishedAt+quarter,edit=f=>{const x=structuredClone(last);f(x);return x};
  for(const bad of [edit(x=>{x.result.proof.attempts[2].status=403}),edit(x=>{x.result.proof.attempts[1].status=429}),edit(x=>{x.result.proof.attempts[1].status=503}),
    edit(x=>{x.quotaUntil=at+1}),edit(x=>{x.retryAfterUntil=1}),edit(x=>{x.result.checkpoint.resumeNotBeforeUtc=iso(at)}),
    edit(x=>{x.result.checkpoint.halt='window_budget'}),edit(x=>{x.kind='reservation'}),undefined])assert.throws(()=>recover(s,parent(s),at,bad),/RECOVERY_/);
  const refused=run(initializeFixture(args),t,[200,403]);
  assert.equal(next(refused.s,at).kind,'hold');assert.throws(()=>recover(refused.s,parent(refused.s),at,refused.last),/RECOVERY_NOT_TRANSPORT/);
});
test('repeated failures back off, then stop for review; isolated success does not refill the budget',()=>{
  let {s,last}=halted();
  for(let i=0;i<RECOVERY.limit;i++){
    const due=last.finishedAt+RECOVERY.cooldownsMs[i];
    if(i)assert.deepEqual(next(s,due-1),{kind:'wait',until:due});
    assert.equal(next(s,due).kind,'recover');
    s=recover(s,parent(s),due,last);assert.equal(s.recovery.count,i+1);
    ({s,last}=run(s,due,i===1?undefined:[0])); // the second probe succeeds, then the next normal lot halts again
    if(i===1){assert.equal(s.recovery.probe,null);({s,last}=run(s,due+100,[0]));}
  }
  assert.deepEqual(next(s,last.finishedAt+1e9),{kind:'hold',reason:'transport_recovery_exhausted'});
  assert.throws(()=>recover(s,parent(s),last.finishedAt+1e9,last),/RECOVERY_EXHAUSTED/);
});
test('three consecutive clean lots close the incident and a later halt remains recoverable',()=>{
  let {s,last}=halted(),at=last.finishedAt+quarter;
  s=recover(s,parent(s),at,last);
  ({s}=run(s,at));for(let i=1;i<=3;i++)({s}=run(s,at+=100));
  assert.deepEqual(s.recovery,{count:0,haltedAt:0,probe:null,clean:0});
  ({s,last}=run(s,at+=100,[0]));
  assert.deepEqual(next(s,at+11),{kind:'wait',until:last.finishedAt+quarter});
  assert.equal(recover(s,parent(s),last.finishedAt+quarter,last).recovery.count,1);
});
test('a 429 during the probe keeps the probe and the supplier delay; a refusal stops',()=>{
  const {s,last}=halted(),at=last.finishedAt+quarter,r=recover(s,parent(s),at,last);
  const wait=run(r,at,[429],{quota:at+2*quarter}).s;
  assert.deepEqual(next(wait,at+quarter),{kind:'wait',until:at+2*quarter});
  assert.deepEqual(next(wait,at+2*quarter).request.group,r.recovery.probe);
  const no=run(r,at,[403]).s;assert.deepEqual(next(no,at+1e9),{kind:'hold',reason:'access'});
});
test('mixed lots fill the unchanged sixty-call budget and never alter an earlier reservation',()=>{
  const s=initializeFixture(args),retry=n=>({...s,retry:s.queue.slice(0,n),attempts:Object.fromEntries(s.queue.slice(0,n).map(x=>[x,1]))});
  for(const [n,paged,group] of [[0,0,200],[1,1,200],[4,4,200],[5,5,175],[9,5,175]]){
    const x=retry(n),{request}=next(x,t,MIXED);
    assert.deepEqual([request.paged.length,request.group.length],[paged,group]);
    assert(5*paged+Math.ceil(group/5)<=60);assert(!request.group.some(id=>x.retry.includes(id)));
    if(n)assert.deepEqual(next(x,t).request,{paged:x.retry.slice(0,5),group:[]});
  }
  const x=retry(9),mixed=step(x,{kind:'reservation',run:'1',startedAt:t,plan:MIXED}),legacy=step(x,{kind:'reservation',run:'1',startedAt:t});
  assert.equal(mixed.claim.request.group.length,175);assert.equal(legacy.claim.request.group.length,0);
  assert.throws(()=>next(x,t,'other'),/UNKNOWN_PLAN/);
  const only={...args,selected:['1','2']},y={...initializeFixture(only),retry:['1','2'],attempts:{1:1,2:1}};
  assert.deepEqual(next(y,t,MIXED).request,{paged:['1','2'],group:[]});
  const {s:h,last}=halted(),at=last.finishedAt+quarter,r=recover(h,parent(h),at,last);
  assert.deepEqual(next(r,at,MIXED).request,{paged:[],group:r.recovery.probe});
});
test('replay binds a recovery to the preceding raw evidence and renewals start recoverable',()=>{
  const {s,last}=halted(),bytes=Buffer.from(JSON.stringify(last)),startedAt=last.finishedAt+quarter;
  const event={kind:'recovery',run:'1',startedAt,evidencePin:createHash('sha256').update(bytes).digest('hex'),providerCalls:0,published:false};
  assert.equal(digest(step(s,event,{bytes,event:last})),digest(recover(s,parent(s),startedAt,last)));
  for(const bad of [{evidencePin:hex(7)},{providerCalls:1},{published:true},{startedAt:startedAt-1}])assert.throws(()=>step(s,{...event,...bad},{bytes,event:last}));
  assert.throws(()=>step(s,{kind:'reset'},{bytes,event:last}),/NATIONAL_JOURNAL_EVENT/);
  const small={...args,selected:['1']},done=run(initializeFixture(small),t).s;
  assert.equal(renew(done,parent(done),t+100,{...small,generation:'fr-national-fixture-20261225',inventoryPin:hex(4)}).recovery.count,0);
});
test('transport classification claims a local deadline only for our own signal and leaks no message',async()=>{
  const reason=new DOMException('x','TimeoutError'),signal=AbortSignal.abort(reason);
  assert.deepEqual(classify(reason,signal,'await_response'),{transportKind:'local_deadline',transportPhase:'await_response',transportCode:null});
  assert.equal(classify(new DOMException('x','TimeoutError'),signal,'await_response').transportKind,'network_unverified');
  assert.deepEqual(classify(Object.assign(TypeError('secret'),{cause:{code:'ECONNRESET'}}),new AbortController().signal,'response_body'),{transportKind:'network_unverified',transportPhase:'response_body',transportCode:'ECONNRESET'});
  assert.equal(classify(Object.assign(Error('k'),{code:'private-value'}),undefined,'await_response').transportCode,null);
  const c=transport(()=>({}),async()=>{throw Object.assign(TypeError('Api-Key abc'),{cause:{code:'UND_ERR_SOCKET'}})});
  const out=await c.detailReply('q',{});assert.equal(out.status,0);assert.equal(out.transportCode,'UND_ERR_SOCKET');assert(!JSON.stringify(out).includes('abc'));
  const cut=transport(()=>({}),async()=>({status:200,headers:new Headers({'retry-after':'60'}),arrayBuffer:async()=>{throw TypeError('cut')}}));
  const body=await cut.detailReply('q',{});assert.equal(body.transportPhase,'response_body');assert.equal(body.retryAfter,'60');
});
test('diagnostics leave the admitted request, identity and redirect policy unchanged',{skip:!process.env.NATIONAL_NATIVE_TEST},async()=>{
  const {open}=await import('../scripts/ev_fr_profiles/historical.mjs');
  const name='ELECTROVERSE_API_KEY',fetch0=globalThis.fetch,key=process.env[name];let seen;
  globalThis.fetch=async(url,o)=>{seen={url,o};return Response.json({data:{}})};process.env[name]='fixture-only';
  try{
    const client=await open();assert.equal((await client.detailReply('q',{a:1})).status,200);
    const {signal,...rest}=seen.o;assert(signal instanceof AbortSignal);assert.equal(seen.url,'https://api.electroverse.com/graphql/');
    assert.deepEqual(rest,{redirect:'error',headers:{'Api-Key':'fixture-only','User-Agent':'TCC-Data-Lab/1.0','Content-Type':'application/json'},method:'POST',body:'{"query":"q","variables":{"a":1}}'});
  }finally{globalThis.fetch=fetch0;if(key===undefined)delete process.env[name];else process.env[name]=key}
});
test('authority epochs are exact, ordered and cannot lend authority to one another',()=>{
  const now={manifestPin:hex(1),profileProof:hex(2),profileTransport:hex(3),workflowHead:sha(4),reviewCommit:sha(5),generation:'g'};
  const old={lastSequence:666,manifestPin:hex(6),profileProof:hex(2),profileTransport:hex(7),workflowHead:sha(8),reviewCommit:sha(9)};
  const a={...now,epochs:[old]};
  assert.equal(epochAt(a,666).workflowHead,sha(8));assert.equal(epochAt(a,667).workflowHead,sha(4));assert.equal(epochAt(now,1),now);
  for(const bad of [[{...old,lastSequence:-1}],[old,old],[{...old,workflowHead:'main'}],[{...old,manifestPin:''}],{}])assert.throws(()=>epochAt({...now,epochs:bad},1));
});
test('native git journal: real collector halts, recovery is CAS-reserved, probe resumes, stale runner refused',{skip:!process.env.NATIONAL_NATIVE_TEST},async()=>{
  const dir=mkdtempSync(join(tmpdir(),'ev-national-recover-')),prior=process.env.GIT_ALLOW_PROTOCOL;process.env.GIT_ALLOW_PROTOCOL='file';
  try{
    execFileSync('git',['init','--bare','-q',dir]);const url=pathToFileURL(dir).href,source=resolve('historical');
    const {openProfile}=await import('../scripts/ev_fr_access.mjs');
    let calls=0,failAt=3;const opener=async()=>{const real=await openProfile('fixture','fixture');
      return {tileReply:real.tileReply,detailReply:async(...a)=>++calls===failAt?{status:0,ms:45001,transportKind:'local_deadline',transportPhase:'await_response',transportCode:null}:real.detailReply(...a)}};
    const small={...args,selected:Array.from({length:201},(_,i)=>String(100+i))},a=await initializeNativeFixture(url,initializeFixture(small));
    const base={url,generation:args.generation,source,opener},one=await executeFixture({...base,expected:a,run:'one'});
    assert.equal(calls,3);assert.equal(one.verified,10);assert.equal(one.action.kind,'recover');
    await assert.rejects(executeFixture({...base,expected:one.tip,run:'early'}),/RECOVERY_COOLDOWN/);assert.equal(calls,3);
    const later=()=>Date.now()+quarter+60000;
    const two=await executeFixture({...base,expected:one.tip,run:'two',clock:later});
    assert.equal(calls,4);assert.equal(two.verified,15);assert.equal(two.action.kind,'collect');
    await assert.rejects(executeFixture({...base,expected:one.tip,run:'stale',clock:later}),/STALE_HANDOFF/);assert.equal(calls,4);
    const three=await executeFixture({...base,expected:two.tip,run:'three',clock:later});assert.equal(three.verified,201);assert.equal(three.action.kind,'terminal');
    const local=join(dir,'consumer');execFileSync('git',['clone','-q','--single-branch','--branch','review/ev-fr-national-fixture-20261224',url,local]);
    const events=readdirSync(join(local,'events')).sort().map(f=>JSON.parse(readFileSync(join(local,'events',f))));
    assert.deepEqual(events.map(e=>e.kind),['fixture-init','reservation','verified','recovery','reservation','verified','reservation','verified']);
    assert.deepEqual(events[2].transport.map(x=>[x.call,x.kind,x.phase,x.sites.length]),[[3,'local_deadline','await_response',5]]);
    assert.equal(events[3].cause,'local_deadline');assert.equal(events[3].providerCalls,0);
    const view=await inspectNational({root:local,commit:three.tip,fixture:true});
    assert.deepEqual(view.entries.map(x=>x.sites),[10,5,186]);
  }finally{if(prior===undefined)delete process.env.GIT_ALLOW_PROTOCOL;else process.env.GIT_ALLOW_PROTOCOL=prior;rmSync(dir,{recursive:true,force:true})}
});

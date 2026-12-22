import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {digest,parent,initializeFromPilot,initializeFixture,next,reserve,verify,resolveReport,renew,casLocal} from '../scripts/ev_fr_national_v2.mjs';
const gen='fr-national-fixture-20261222';
const hex=x=>String(x).repeat(64),iso=t=>new Date(t).toISOString();
const args={generation:gen,selected:['1','2','3'],inventoryPin:hex(1),geometryPin:hex(2),sourceReceipt:hex(3)};
const t=1797930000000;
const fixture=(request,{pending=[],codes=[200],halt=null,due=null,observed=t+10}={})=>{
  const asked=[...request.paged,...request.group], missing=new Set(pending.map(x=>x.id));
  const rows=asked.filter(id=>!missing.has(id)).map(id=>({id,observedAt:iso(observed),
    detail:{chargingLocationPk:id,evses:{pageInfo:{hasNextPage:false},edges:[]}}}));
  return {checkpoint:{scope:'provider_details_before_irve',verified:rows,pending,halt,resumeNotBeforeUtc:due},proof:{publication:false,requested:asked.length,verified:rows.length,pending:pending.length,halt,resumeNotBeforeUtc:due,realCalls:codes.length,attempts:codes.map(status=>({status}))}};
};
test('deterministic init, CAS and exact successful continuation',()=>{
 const s=initializeFixture(args),same=initializeFixture({...args,selected:['3','1','2']});
 assert.equal(parent(s),parent(same));assert.deepEqual(next(s,t).request.group,['1','2','3']);
 const c=reserve(s,parent(s),t,'1');assert.equal(next(c,t).reason,'unresolved_reservation');
 assert.throws(()=>reserve(c,parent(s),t,'2'),/STALE_HANDOFF/);
 assert.throws(()=>verify(c,parent(c),'other',fixture(c.claim.request),t+100),/STALE_HANDOFF/);
 const n=verify(c,parent(c),'1',fixture(c.claim.request),t+100);
 assert.deepEqual(n.done,['1','2','3']);assert.equal(next(n,t+100).kind,'terminal');
 assert.throws(()=>reserve(n,parent(n),t+100,'2'),/NOT_READY/);
 const fresh=renew(n,parent(n),t+100,{...args,generation:'fr-national-fixture-20261223',inventoryPin:hex(4),selected:['1','3','7']});
 assert.deepEqual(fresh.queue,['1','3','7']);assert.equal(fresh.done.length,0);assert.equal(fresh.previous,parent(n));
 assert.throws(()=>renew(n,parent(n),t+100,args),/FRESH_INVENTORY_REQUIRED/);
});
test('429 obeys provider Retry-After or minimum 15 minutes; 403 stops and never renews',()=>{
 const s=initializeFixture(args),c=reserve(s,parent(s),t,'1');
 const pending=['1','2','3'].map(id=>({id,reason:'not_attempted'}));
 const a=verify(c,parent(c),'1',fixture(c.claim.request,{pending,codes:[429]}),t+10,0,t+100);
 assert.equal(a.due,t+900010);assert.equal(next(a,t+900009).kind,'wait');assert.equal(next(a,t+900010).kind,'collect');
 const b=verify(c,parent(c),'1',fixture(c.claim.request,{pending,codes:[429]}),t+10,0,t+1800000);assert.equal(b.due,t+1800000);
 const d=verify(c,parent(c),'1',fixture(c.claim.request,{pending,codes:[403]}),t+10);assert.equal(next(d,t+100).reason,'access');
 assert.throws(()=>renew(d,parent(d),t+100,{...args,generation:'fr-national-fixture-20261223',inventoryPin:hex(4)}));
 assert.throws(()=>verify(c,parent(c),'1',fixture(c.claim.request,{pending,codes:[429,200]}),t+10),/requests after provider refusal/);
});
test('generic site errors are held; only explicit reviewed decisions can retry or terminally resolve',()=>{
 const s=initializeFixture(args),c=reserve(s,parent(s),t,'1');let a=verify(c,parent(c),'1',fixture(c.claim.request,{pending:[{id:'2',reason:'provider_site_graphql_error'},{id:'3',reason:'page_budget'}]}),t+10);
 assert.deepEqual(a.done,['1']);assert.equal(next(a,t+10).kind,'review');assert.equal(a.reports.length,2);
 assert.throws(()=>resolveReport(a,parent(a),{id:'2',action:'retry',proof:hex(4)}));
 a=resolveReport(a,parent(a),{id:'2',action:'retry',proof:hex(4),transient:true});
 assert.deepEqual(next(a,t+10).request.paged,['2']);const b=reserve(a,parent(a),t+20,'2');
 a=verify(b,parent(b),'2',fixture(b.claim.request,{observed:t+21,pending:[{id:'2',reason:'provider_site_graphql_error'}]}),t+21);
 a=resolveReport(a,parent(a),{id:'2',action:'retry',proof:hex(5),transient:true});
 const m=reserve(a,parent(a),t+30,'3');a=verify(m,parent(m),'3',fixture(m.claim.request,{observed:t+31,pending:[{id:'2',reason:'provider_site_graphql_error'}]}),t+31);
 assert.throws(()=>resolveReport(a,parent(a),{id:'2',action:'retry',proof:hex(6),transient:true}));
 assert.throws(()=>resolveReport(a,parent(a),{id:'2',action:'terminal',proof:hex(6)}));
 a=resolveReport(a,parent(a),{id:'2',action:'terminal',proof:hex(6),terminal:true});
 assert.equal(next(a,t+31).kind,'review');assert.equal(a.done.length,1);
});
test('local git CAS refuses stale and non-fixture refs',()=>{
 const dir=mkdtempSync(join(tmpdir(),'ev-national-fixture-'));try{
 const git=(...a)=>execFileSync('git',['-C',dir,...a],{encoding:'utf8'}).trim();
 git('init','-q');git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--allow-empty','-qm','a');
 const a=git('rev-parse','HEAD');git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--allow-empty','-qm','b');const b=git('rev-parse','HEAD');
 const ref='refs/heads/review/ev-fr-national-fixture-ci';
 git('update-ref',ref,a);casLocal(dir,ref,a,b);assert.equal(git('rev-parse',ref),b);
 assert.throws(()=>casLocal(dir,ref,a,b));assert.throws(()=>casLocal(dir,'refs/heads/main',a,b));
 }finally{rmSync(dir,{recursive:true,force:true})}
});
test('actual immutable journal initializes v2 without requeueing pilot successes',{skip:!process.env.NATIONAL_OFFLINE_PLAN},async()=>{
 const p=JSON.parse(readFileSync(process.env.NATIONAL_OFFLINE_PLAN));
 const head=JSON.parse(readFileSync('journal/head.json'));
 const bytes=readFileSync('journal/lot-000000/raw.json');
 const params={root:'journal',generation:'fr-national-20261222-draft',selected:p.selected,geometryPin:p.geometryPin,inventoryPin:createHash('sha256').update(bytes).digest('hex'),journalPin:head.pin};
 const s=await initializeFromPilot(params);
 assert.equal(s.selected.length,41280);assert.equal(s.done.length,5369);assert.equal(s.queue.length,35588);assert.equal(s.reports.length,323);
 assert.equal(s.reports.filter(r=>r.reason==='page_budget').length,17);
 assert.equal(s.reports.filter(r=>r.reason==='provider_site_graphql_error').length,306);
 const c=reserve(s,parent(s),Math.max(t,s.due),'offline-fixture');assert.equal(c.claim.request.group.length,200);
 assert.equal(c.claim.request.group.some(id=>s.done.includes(id)),false);
 // Only a synthetic execution of the reducer; no persisted real journal/output/provider calls.
 const after=verify(c,parent(c),'offline-fixture',fixture(c.claim.request,{observed:Math.max(t,s.due)+10}),Math.max(t,s.due)+10);
 assert.equal(after.queue.length,35388);assert.equal(after.done.length,5569);
 assert.equal(next(after,Math.max(t,s.due)+10).request.group.some(id=>after.done.includes(id)),false);
 console.log(JSON.stringify({proof:'stored-journal-initialization + synthetic continuation only',selected:s.selected.length,inherited:s.done.length,fresh:s.queue.length,held:s.reports.length,syntheticAfter:after.done.length,providerCalls:0,published:false}));
});

test('native result verifier accepts the actual historic collector output contract across all 111 saved lots', {skip:!process.env.NATIONAL_OFFLINE_PLAN},()=>{
 let verified=0,held=0,pauses=0;
 for(let i=1;i<=111;i++){
   const raw=JSON.parse(readFileSync('journal/lot-'+String(i).padStart(6,'0')+'/raw.json'));
   const wanted=[...raw.request.paged,...raw.request.group],begin=Date.parse(raw.startedAt),end=Date.parse(raw.endedAt);
   let s=initializeFixture({...args,selected:wanted});s.queue=wanted;s.retry=raw.request.paged;
   s.attempts=Object.fromEntries(raw.request.paged.map(id=>[id,1]));
   assert.deepEqual(next(s,begin).request,raw.request);
   const c=reserve(s,parent(s),begin,'archive-fixture-'+i);
   try {
     const out=verify(c,parent(c),'archive-fixture-'+i,raw.result,end,raw.quotaUntil?Date.parse(raw.quotaUntil):0,raw.retryAfterUntil?Date.parse(raw.retryAfterUntil):0);
     assert.equal(out.done.length,raw.result.checkpoint.verified.length);
     verified+=out.done.length;held+=out.reports.length;if(out.due>end)pauses++;
   }catch(error){throw new Error('historic-result-contract lot '+i,{cause:error})}
 }
 assert.equal(verified,5369);
 console.log(JSON.stringify({historicResultContract:true,lots:111,verified,heldAtLotLevel:held,pauses,providerCalls:0,published:false}));
});

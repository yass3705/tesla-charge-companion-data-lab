import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {fixtureHarness} from '../scripts/ev_fr_incident666_diagnostic_fixture.mjs';
const dir=process.env.EV_INCIDENT_DIR;assert(dir);
const input=()=>({head:'a7164c3ec9bf2ae07712cd46005d77e102e9fa38',eventBytes:readFileSync(dir+'/event.json'),stateBytes:readFileSync(dir+'/state.json')});
const harness=()=>fixtureHarness(input());
const run=(h,scenario='positive',extra={})=>h.run({expected:h.pin(),review:h.admission,now:h.binding.notBefore,scenario,...extra});
test('exact archived five unresolved units; simulated success is new evidence only, no state change',()=>{
 const h=harness();const original=h.pin();const r=run(h);
 assert.equal(h.binding.units.length,5);assert.equal(r.outcome.status,200);assert.equal(r.units,5);assert.equal(r.held,true);assert.equal(r.providerCalls,0);assert.equal(r.publication,false);assert.equal(r.newEvidenceOnly,true);assert.equal(h.snapshot().stage,'closed');assert.equal(h.snapshot().attempts,1);assert.notEqual(h.pin(),original);
 assert.equal(r.originalStatePin,h.binding.statePin);assert.equal(r.originalHead,h.binding.head);
});
test('all refusals, rate limit and unknown close the one-shot permanently',()=>{
 for(const [scenario,status] of [['denied',403],['unauthenticated',401],['rateLimited',429],['unknown',0]]){
   const h=harness();assert.equal(run(h,scenario).outcome.status,status);assert.equal(h.snapshot().held,true);assert.throws(()=>run(h),/FIXTURE_ONE_SHOT/);
 }
});
test('duplicate old reservation and second attempt at updated pin are rejected',()=>{
 const h=harness();const old=h.pin();run(h);assert.throws(()=>run(h,'positive',{expected:old}),/STALE_FIXTURE_RESERVATION/);assert.throws(()=>run(h),/FIXTURE_ONE_SHOT/);
});
test('wrong admission, pre-cooldown, stale claim and unrecognised response are blocked before reservation',()=>{
 const h=harness();const pin=h.pin();
 for(const x of [{review:{}},{now:h.binding.notBefore-1},{expected:'stale'},{scenario:'provider'}]){
   assert.throws(()=>run(h,'positive',x));assert.equal(h.pin(),pin);assert.equal(h.snapshot().attempts,0);
 }
});
test('tampered event, state and head cannot construct fixture',()=>{
 for(const x of [{head:'bad'},{eventBytes:Buffer.from('{}')},{stateBytes:Buffer.from('{}')}])assert.throws(()=>fixtureHarness({...input(),...x}));
});

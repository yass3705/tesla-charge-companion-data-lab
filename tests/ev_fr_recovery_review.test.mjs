import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {initializeFixture,parent,digest,reserve,verify,next} from '../scripts/ev_fr_national_v2.mjs';
import {reviewRecovery} from '../scripts/ev_fr_recovery_review.mjs';
const h='a'.repeat(64), head='b'.repeat(40), now=1000000;
function fixture(){
 const initial=initializeFixture({generation:'fr-live-national-fixture-01',selected:['1','2','3'],inventoryPin:h,geometryPin:h,sourceReceipt:h,done:['1']});
 const reserved=reserve(initial,parent(initial),0,'test');
 const result={checkpoint:{scope:'provider_details_before_irve',verified:[],pending:[{id:'2',reason:'local_deadline'},{id:'3',reason:'not_attempted'}],halt:'provider_transport_budget',resumeNotBeforeUtc:null},
 proof:{publication:false,requested:2,verified:0,pending:2,halt:'provider_transport_budget',resumeNotBeforeUtc:null,realCalls:1,
 attempts:[{status:0,transportKind:'local_deadline',transportPhase:'await_response',elapsedMs:45000,verified:0,attempted:1}]}};
 const tail={kind:'verified',published:false,run:'test',authority:{generation:initial.generation,profileTransport:h},result,finishedAt:45000,quotaUntil:0,retryAfterUntil:0};
 const state=verify(reserved,parent(reserved),'test',result,45000);
 const trusted={fixtureOnly:true,head,eventPin:digest(tail),statePin:parent(state),generation:state.generation,recoveryCount:0,diagnosticProfilePin:h,reviewReceiptPin:h};
 const proposal={kind:'reviewed-transport-recovery',generation:state.generation,parentHead:head,parentEventPin:trusted.eventPin,parentStatePin:trusted.statePin,reviewReceiptPin:h,notBefore:945000,units:['2'],maxRetries:1};
 return {state,reserved,tail,proposal,trusted,now};
}
function bind(x){x.trusted.eventPin=digest(x.tail);x.proposal.parentEventPin=x.trusted.eventPin;return x;}
test('typed synthetic case validates review only; stop and all state remain unchanged',()=>{const x=fixture();const before=JSON.stringify(x.state);assert.equal(reviewRecovery(x).held,true);assert.equal(JSON.stringify(x.state),before);assert.equal(next(x.state,now).kind,'hold')});
test('unknown, response-body, oversize, status refusal, repeat fail',()=>{for(const change of [
 a=>delete a.transportKind,a=>a.transportPhase='response_body',a=>a.transportKind='network_unverified',a=>a.status=429,a=>a.status=403,a=>a.status=401]){
 const x=fixture();change(x.tail.result.proof.attempts[0]);assert.throws(()=>reviewRecovery(bind(x)));
 }const x=fixture();x.tail.result.proof.attempts.push({...x.tail.result.proof.attempts[0]});assert.throws(()=>reviewRecovery(bind(x)),/REPEATED/);});
test('wrong head, generation, state pin, journal pin, profile, review receipt, retry count fail',()=>{for(const change of [
 x=>x.proposal.parentHead='c'.repeat(40),x=>x.trusted.generation='wrong',x=>x.trusted.statePin='b'.repeat(64),x=>x.trusted.eventPin='b'.repeat(64),x=>x.trusted.diagnosticProfilePin='b'.repeat(64),x=>delete x.trusted.reviewReceiptPin,x=>x.trusted.recoveryCount=1,x=>x.trusted.fixtureOnly=false]){
 const x=fixture();change(x);assert.throws(()=>reviewRecovery(x));}});
test('cannot reuse done, unattempted or widen scope; no shortened cooldown',()=>{for(const change of [
 x=>x.proposal.units=['1'],x=>x.proposal.units=['3'],x=>x.proposal.units=['2','3'],x=>x.proposal.maxRetries=2,x=>x.proposal.notBefore=944999,x=>x.now=944999,x=>x.tail.retryAfterUntil=1]){
 const x=fixture();change(x);assert.throws(()=>reviewRecovery(bind(x)));}});
test('archived event666 cannot pass type gate; remains held and unchanged',()=>{const dir=process.env.EV_INCIDENT_DIR;assert(dir);const state=JSON.parse(readFileSync(dir+'/state.json'));const tail=JSON.parse(readFileSync(dir+'/event.json'));const pin=parent(state);assert.equal(pin,'25c444d0f096e0cfa20ac0f65df3fad94866589dbeee266eef2af1c034239412');const x=fixture();x.state=state;x.tail=tail;x.reserved.claim.run=tail.run;x.trusted.generation=state.generation;x.trusted.statePin=pin;x.trusted.head='a7164c3ec9bf2ae07712cd46005d77e102e9fa38';assert.throws(()=>reviewRecovery(bind(x)),/UNPROVEN_PRE_RESPONSE_DEADLINE/);assert.equal(parent(state),pin);assert.equal(state.done.length,24994);assert.equal(next(state,Number.MAX_SAFE_INTEGER).kind,'hold');});

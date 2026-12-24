// OFFLINE simulation only. No provider API, credentials, URLs, network, dispatch,
// environment variables, process execution, or live journal mutation. The mock
// outcomes are a closed enum; the simulated admission is NOT actual authorization.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest,parent,next} from './ev_fr_national_v2.mjs';
const HEAD='a7164c3ec9bf2ae07712cd46005d77e102e9fa38';
const EVENT_BLOB='aa2294098a2fb7d877078841ae5363a40c3bc14e';
const STATE_PIN='25c444d0f096e0cfa20ac0f65df3fad94866589dbeee266eef2af1c034239412';
const GENERATION='fr-live-national-20261222-01';
const mockOutcomes=Object.freeze({
  positive:Object.freeze({status:200,classification:'synthetic_positive'}),
  denied:Object.freeze({status:403,classification:'synthetic_refused'}),
  unauthenticated:Object.freeze({status:401,classification:'synthetic_refused'}),
  rateLimited:Object.freeze({status:429,classification:'synthetic_rate_limit'}),
  unknown:Object.freeze({status:0,classification:'synthetic_unknown'}),
});
const clone=x=>JSON.parse(JSON.stringify(x));
export function fixtureHarness({head,eventBytes,stateBytes}){
  assert(head===HEAD,'FIXTURE_HEAD');
  const hash=createHash('sha1').update('blob '+eventBytes.length+'\0').update(eventBytes).digest('hex');
  assert(hash===EVENT_BLOB,'FIXTURE_EVENT');
  const event=JSON.parse(eventBytes),state=JSON.parse(stateBytes);
  assert(state.generation===GENERATION&&parent(state)===STATE_PIN,'FIXTURE_STATE');
  assert(event.authority.generation===GENERATION&&state.stage==='verified'&&state.stop==='provider_transport_budget');
  assert.equal(next(state,Number.MAX_SAFE_INTEGER).kind,'hold');
  assert.deepEqual(event.result.proof.attempts.at(-1),{status:0,elapsedMs:45002,verified:0,attempted:5});
  const units=event.result.checkpoint.pending.filter(r=>r.reason==='provider_transport_unverified').map(r=>r.id).sort();
  assert(units.length===5&&new Set(units).size===5&&units.every(id=>state.queue.includes(id)&&!state.done.includes(id)&&!state.reports.some(r=>r.id===id)));
  const binding=Object.freeze({fixtureOnly:true,head,eventBlob:EVENT_BLOB,statePin:STATE_PIN,generation:GENERATION,units:Object.freeze(units),
    notBefore:Math.max(state.due,event.finishedAt+900000),syntheticReviewOnly:true,maxSimulatedAttempts:1});
  let ledger={bindingPin:digest(binding),stage:'unused',attempts:0};
  const snapshot=()=>clone(ledger);
  const pin=()=>digest(ledger);
  // A simulated independent admission, not a supplier authorization. No input
  // capable of passing a real access gate is accepted by this module.
  const admission=Object.freeze({kind:'synthetic-offline-admission',bindingPin:digest(binding),reviewOnly:true});
  function run({expected,review,now,scenario}){
    assert(expected===pin(),'STALE_FIXTURE_RESERVATION');
    assert(ledger.stage==='unused'&&ledger.attempts===0,'FIXTURE_ONE_SHOT');
    assert.deepEqual(review,admission,'FIXTURE_REVIEW_REQUIRED');
    assert(Number.isSafeInteger(now)&&now>=binding.notBefore,'FIXTURE_COOLDOWN');
    assert(Object.hasOwn(mockOutcomes,scenario),'FIXTURE_SCENARIO_ONLY');
    // No dispatch. Simulate append of one durable claim in isolated memory.
    ledger={...ledger,stage:'reserved',attempts:1,parent:expected,time:now};
    const reservationPin=pin();
    const outcome=mockOutcomes[scenario]; // canned constant: no callback or IO
    ledger={...ledger,stage:'closed',reservationPin,outcome:clone(outcome),held:true};
    assert(parent(state)===STATE_PIN&&state.done.length===24994&&state.queue.length===13654&&state.reports.length===2632);
    return {synthetic:true,publication:false,providerCalls:0,held:true,outcome:clone(outcome),units:units.length,
      originalHead:HEAD,originalStatePin:STATE_PIN,newEvidenceOnly:true,ledgerPin:pin(),reservationPin};
  }
  return {binding,admission,pin,snapshot,run};
}

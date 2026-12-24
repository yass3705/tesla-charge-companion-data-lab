// OFFLINE review-only invariant checker. No transport, filesystem, journal writes,
// admission registration, or state mutation. Existing v2 replay still rejects this event.
import assert from 'node:assert/strict';
import {digest,parent,verify,next} from './ev_fr_national_v2.mjs';
const eq=(a,b)=>assert.deepEqual(a,b);
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const sha=x=>typeof x==='string'&&/^[a-f0-9]{40}$/.test(x);
const time=x=>Number.isSafeInteger(x)&&x>=0;
const sorted=x=>[...x].sort();
const clone=x=>JSON.parse(JSON.stringify(x));

// trusted is independently supplied from authenticated journal replay/review, not
// a receipt self-assertion. There is intentionally no production caller.
// Prior replay must cover the entire generation; recoveryCount is derived from it.
export function reviewRecovery({state,reserved,tail,proposal,trusted,now}){
  assert(trusted&&trusted.fixtureOnly===true,'OFFLINE_REVIEW_ONLY');
  assert(sha(trusted.head)&&hex(trusted.eventPin)&&hex(trusted.statePin),'UNPINNED_JOURNAL');
  assert(parent(state)===trusted.statePin&&digest(tail)===trusted.eventPin,'STALE_JOURNAL');
  assert(trusted.generation===state.generation&&tail.authority.generation===state.generation,'GENERATION_MISMATCH');
  assert(tail.kind==='verified'&&tail.published===false&&tail.run===reserved.claim.run,'UNVERIFIED_TAIL');
  assert(trusted.recoveryCount===0,'RETRY_BUDGET');
  const {proof,checkpoint}=tail.result;
  assert(state.stop==='provider_transport_budget'&&proof.halt===state.stop,'NOT_TRANSPORT_STOP');
  const failures=proof.attempts.filter(x=>x.status!==200);
  assert(failures.length===1&&failures[0]===proof.attempts.at(-1),'REPEATED_OR_REFUSED');
  const attempt=failures[0];
  assert(attempt.status===0&&attempt.transportKind==='local_deadline'&&attempt.transportPhase==='await_response','UNPROVEN_PRE_RESPONSE_DEADLINE');
  assert(attempt.verified===0&&Number.isSafeInteger(attempt.attempted)&&attempt.attempted>=1&&attempt.attempted<=5,'UNRESOLVED_BOUND');
  assert(hex(trusted.diagnosticProfilePin)&&tail.authority.profileTransport===trusted.diagnosticProfilePin,'UNPROVEN_PROFILE');
  assert(hex(trusted.reviewReceiptPin),'UNREVIEWED');
  assert(tail.retryAfterUntil===0&&proof.resumeNotBeforeUtc===null&&checkpoint.resumeNotBeforeUtc===null,'PROVIDER_WAIT');
  eq(verify(reserved,parent(reserved),tail.run,tail.result,tail.finishedAt,tail.quotaUntil,tail.retryAfterUntil),state);
  const retry=checkpoint.pending.filter(x=>x.reason==='local_deadline').map(x=>x.id);
  assert(retry.length===attempt.attempted&&new Set(retry).size===retry.length,'UNRESOLVED_SCOPE');
  assert(retry.every(id=>state.queue.includes(id)&&!state.done.includes(id)&&!state.reports.some(r=>r.id===id)&&(state.attempts[id]??0)===1),'RETRY_BUDGET');
  const earliest=Math.max(state.due,tail.finishedAt+900000);
  assert(time(now)&&time(proposal.notBefore)&&proposal.notBefore>=earliest&&now>=proposal.notBefore,'COOLDOWN');
  eq(proposal,{kind:'reviewed-transport-recovery',generation:state.generation,parentHead:trusted.head,parentEventPin:trusted.eventPin,
    parentStatePin:trusted.statePin,reviewReceiptPin:trusted.reviewReceiptPin,notBefore:proposal.notBefore,units:sorted(retry),maxRetries:1});
  // No state is rewritten or cleared. A separately reviewed reducer and admission
  // migration would need to implement CAS and consume this one-shot allowance.
  const snapshot=clone(state);
  eq(next(state,now),{kind:'hold',reason:'provider_transport_budget'});
  eq(state,snapshot);
  return {reviewOnly:true,held:true,proposalPin:digest(proposal),preservedStatePin:parent(state)};
}

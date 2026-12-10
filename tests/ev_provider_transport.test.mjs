import test from 'node:test';
import assert from 'node:assert/strict';
import { DirectElectroverseClient } from '../scripts/lib/electroverse_direct_client.mjs';
import { collectCheckpoint } from '../scripts/ev_provider_checkpoint.mjs';
import { collectPaged } from '../scripts/ev_provider_paged.mjs';

const fixedTime = Date.parse('2026-12-10T00:00:00Z');
const exercise = async (mock, paged=false) => {
  const savedFetch = globalThis.fetch;
  globalThis.fetch = mock;
  const client = new DirectElectroverseClient({apiKey:'fixture',endpoint:'https://example.invalid/',timeoutMs:8});
  const noSleep = async () => {};
  try {
    const req = client.request.bind(client);
    return paged ? await collectPaged('1',req,noSleep,()=>fixedTime)
      : await collectCheckpoint(['1'],req,noSleep,()=>fixedTime);
  } finally { globalThis.fetch = savedFetch; }
};

test('local timeout distinguished and checkpoint remains pending', async () => {
  const r = await exercise((_,{signal}) => new Promise((_,reject) =>
    signal.addEventListener('abort',()=>reject(signal.reason),{once:true})));
  assert.equal(r.proof.attempts[0].transportKind,'local_deadline');
  assert.equal(r.checkpoint.pending[0].reason,'provider_transport_unverified');
  assert.equal(r.checkpoint.verified.length,0);
});
test('network fault remains unverified and no error detail enters receipt', async () => {
  const r = await exercise(async () => { throw Error('private-error-fixture'); });
  assert.equal(r.proof.attempts[0].transportKind,'network_unverified');
  assert.equal(r.checkpoint.pending[0].reason,'provider_transport_unverified');
  assert.ok(!JSON.stringify(r).includes('private-error-fixture'));
});
test('rate limit still stops the checkpoint and respects Retry-After', async () => {
  const r = await exercise(async () => new Response('{}',{status:429,headers:{'Retry-After':'120'}}));
  assert.equal(r.checkpoint.halt,'provider_wait');
  assert.ok(Date.parse(r.checkpoint.resumeNotBeforeUtc)>=fixedTime+120000);
  assert.equal(r.proof.attempts[0].status,429);
  assert.ok(!('transportKind' in r.proof.attempts[0]));
});
test('only allowlisted classifications reach the receipt', async () => {
  const r=await collectCheckpoint(['1'], async()=>({status:0,ms:20,transportKind:'private-error-fixture'}), async()=>{},()=>fixedTime);
  assert.ok(!('transportKind' in r.proof.attempts[0]));
});
test('paged collector keeps the transport category without error detail', async () => {
  const r=await exercise(async()=>{throw Error('private-error-fixture')},true);
  assert.ok(JSON.stringify(r).includes('network_unverified'));
  assert.ok(!JSON.stringify(r).includes('private-error-fixture'));
});

for (const status of [429,503]) {
  test(`known HTTP ${status} with unreadable body preserves Retry-After`, async () => {
    const r=await exercise(async()=>({
      status,
      headers:new Headers({'Retry-After':'120'}),
      text:async()=>{throw Error('private-error-fixture');},
    }));
    assert.equal(r.proof.attempts[0].status,status);
    assert.equal(r.checkpoint.halt,'provider_wait');
    assert.ok(Date.parse(r.checkpoint.resumeNotBeforeUtc)>=fixedTime+120000);
    assert.ok(!JSON.stringify(r).includes('private-error-fixture'));
  });
}

test('grouped collector interrupts the entire lot after the first ambiguous transport', async () => {
  let calls = 0;
  const r = await collectCheckpoint(['1','2','3','4','5','6'], async()=>{
    calls++;
    return {status:0,ms:45003,transportKind:'local_deadline'};
  },async()=>{},()=>fixedTime);
  assert.equal(calls,1);
  assert.equal(r.proof.halt,'provider_transport_budget');
  assert.equal(r.checkpoint.pending.filter(x=>x.reason==='not_attempted').length,1);
});

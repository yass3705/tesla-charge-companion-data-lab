import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {transportWithDiagnostics as transport} from '../scripts/ev_fr_profiles/historical_transport_diagnostic.mjs';
import {parent,next} from '../scripts/ev_fr_national_v2.mjs';

const reply=(fn,signalFactory)=>transport(()=>({}),fn,()=>100,signalFactory);
const query='query { chargingLocationPk evses }';
const detail=p=>p.detailReply(query,{});
const timeout=()=>new DOMException('fixture','TimeoutError');
const factory=()=>new AbortController().signal;
test('own deadline before any response is typed but remains status zero',async()=>{
  const controller=new AbortController();
  const p=reply(async (_u,_b,s)=>{controller.abort(timeout());throw s.reason},()=>controller.signal);
  const x=await detail(p);assert.equal(x.status,0);assert.equal(x.transportKind,'local_deadline');assert.equal(x.transportPhase,'await_response');
});
test('unrelated timeout name alone cannot qualify',async()=>{
  const x=await detail(reply(async()=>{throw timeout()},factory));assert.equal(x.transportKind,'network_unverified');
});
test('abort of different reason is not our deadline',async()=>{
  const c=new AbortController();const x=await detail(reply(async()=>{c.abort(timeout());throw timeout()},()=>c.signal));assert.equal(x.transportKind,'network_unverified');
});
test('body abort after response is not a pre-response deadline',async()=>{
  const c=new AbortController();const p=reply(async()=>({status:200,headers:new Headers(),arrayBuffer:async()=>{c.abort(timeout());throw c.signal.reason}}),()=>c.signal);
  const x=await detail(p);assert.equal(x.status,0);assert.equal(x.transportKind,'network_unverified');assert.equal(x.transportPhase,'response_body');
});
test('invalid JSON and oversize stay unknown',async()=>{
  const x=await detail(reply(async()=>new Response('not json',{status:200}),factory));assert.equal(x.status,0);assert.equal(x.transportKind,'network_unverified');assert.equal(x.transportPhase,'response_decode');
  const y=await detail(reply(async()=>new Response(new Uint8Array(20*1024*1024+1),{status:200}),factory));assert.equal(y.transportKind,'network_unverified');assert.equal(y.transportPhase,'body_oversize');
});
test('refusals and Retry-After still halt reservations',async()=>{
  for(const status of [401,403,429,503]){
    const p=reply(async()=>new Response('',{status,headers:status===503?{'Retry-After':'60'}:{}}),factory);const x=await detail(p);assert.equal(x.status,status);assert.equal(p.reserve(),false);assert.equal(x.transportKind,undefined);
  }
});
test('successful body remains unchanged and ordinary transport failures opaque',async()=>{
  const x=await detail(reply(async()=>new Response('{"data":{"ok":true}}'),factory));assert.equal(x.status,200);assert.deepEqual(x.json.data,{ok:true});assert.equal(x.transportKind,undefined);
  const y=await detail(reply(async()=>{throw Error('SECRET_DO_NOT_LOG')},factory));assert.equal(y.transportKind,'network_unverified');assert(!JSON.stringify(y).includes('SECRET'));
});
test('exact archived incident remains held, not retrospectively retyped',()=>{
  const path=process.env.EV_INCIDENT_DIR;assert(path);
  const eventBytes=readFileSync(path+'/event.json'),stateBytes=readFileSync(path+'/state.json');
  const blob=createHash('sha1').update('blob '+eventBytes.length+'\0').update(eventBytes).digest('hex');
  assert.equal(blob,'aa2294098a2fb7d877078841ae5363a40c3bc14e');
  const e=JSON.parse(eventBytes),s=JSON.parse(stateBytes);
  assert.deepEqual(e.result.proof.attempts.at(-1),{status:0,elapsedMs:45002,verified:0,attempted:5});
  assert.equal(e.result.proof.halt,'provider_transport_budget');
  assert.equal(parent(s),'25c444d0f096e0cfa20ac0f65df3fad94866589dbeee266eef2af1c034239412');
  assert.equal(s.done.length,24994);assert.equal(s.queue.length,13654);assert.equal(s.reports.length,2632);
  assert.deepEqual(next(s,Number.MAX_SAFE_INTEGER),{kind:'hold',reason:'provider_transport_budget'});
});

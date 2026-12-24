// Re-admission of the SAME national generation after a reviewed collector change. No network, no supplier call.
// Proves on the real journal that the change is replay-identical, that scope, identity, access method, rate envelope
// and expiry are unchanged, and that no verified site can be requeued. Usage: JOURNAL REVIEW_COMMIT OUTPUT|--verify
import assert from 'node:assert/strict';
import {readFileSync as read,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {SOURCE} from './ev_fr_after.mjs';
import {supplierGate} from './ev_fr_access.mjs';
import {digest,parent,step,next,recover,RECOVERY} from './ev_fr_national_v2.mjs';
import {admitProvider} from './ev_fr_national_entry.mjs';
const PREVIOUS={commit:'5544bb1abf654c3dbe123f592f14d84d11064a2e',manifest:'99abd916c191f775bc81bd83a14d0fd9b4ab8080a5b439afa5189443509a1a0e'};
const HALT={tip:'a7164c3ec9bf2ae07712cd46005d77e102e9fa38',sequence:666,statePin:'25c444d0f096e0cfa20ac0f65df3fad94866589dbeee266eef2af1c034239412'};
const [journal,reviewCommit,output]=process.argv.slice(2);
assert(journal&&/^[a-f0-9]{40}$/.test(reviewCommit)&&output);
const hash=x=>createHash('sha256').update(x).digest('hex');
const git=(cwd,...a)=>execFileSync('git',['-C',cwd,...a],{encoding:'utf8',maxBuffer:30000000});
const old=p=>JSON.parse(git('.','show',PREVIOUS.commit+':'+p));
const previous=old('config/ev-fr-national-v2-admission.json');assert.equal(digest(previous),PREVIOUS.manifest);
const before=old('scripts/ev_fr_profiles/registry.json').find(p=>p.id==='historical');
const profile=supplierGate('provider','historical');
// Only the diagnostic transport hash and its review commit may differ.
assert.deepEqual({...profile,transport:before.transport,reviewCommit:before.reviewCommit},before);
assert.equal(profile.reviewCommit,reviewCommit);
assert.equal(git(journal,'rev-parse','HEAD').trim(),HALT.tip);
const head=JSON.parse(read(join(journal,'head.json')));assert(head.sequence===HALT.sequence&&head.statePin===HALT.statePin);
let state,prior;
for(let i=0;i<=HALT.sequence;i++){
  const bytes=read(join(journal,'events',String(i).padStart(8,'0')+'.json')),event=JSON.parse(bytes);
  if(i)state=step(state,event,prior);else{state=event.initialState;parent(state)}
  prior={bytes,event};
}
assert.equal(hash(prior.bytes),head.eventPin);assert.equal(parent(state),HALT.statePin);
const recovered=recover(state,HALT.statePin,Date.now(),prior.event),request=next(recovered,Date.now()).request;
assert.deepEqual(recovered.done,state.done);assert(![...request.group,...request.paged].some(x=>state.done.includes(x)));
const paths={adapter:'scripts/ev_fr_national_entry.mjs',reducer:'scripts/ev_fr_national_v2.mjs',access:'scripts/ev_fr_access.mjs',after:'scripts/ev_fr_after.mjs',diagnostics:'scripts/ev_fr_diagnostics.mjs',
  registry:'scripts/ev_fr_profiles/registry.json',workflow:'.github/workflows/ev-fr-national-v2-inactive.yml'};
const codeHashes=Object.fromEntries(Object.entries(paths).map(([k,p])=>[k,hash(read(p))]));codeHashes.historical=hash(SOURCE);
for(const k of ['access','after','diagnostics','workflow','historical'])assert.equal(codeHashes[k],previous.codeHashes[k],k+' must be unchanged');
const manifest={...previous,profileTransport:profile.transport,reviewCommit,codeHashes,
  ownerAttestation:{...previous.ownerAttestation,latest:'Owner confirmation 2026-12-24: supplier access valid for this use; identity, access method and secrets unchanged, no scope extension; resume the existing generation'},
  previous:{...PREVIOUS,lastSequence:HALT.sequence,lastTip:HALT.tip},
  recovery:{halt:'provider_transport_budget',cause:'undetermined',evidencePin:head.eventPin,...RECOVERY}};
admitProvider({manifest,profile,state:recovered,codeHashes,branchHead:HALT.tip,workflowHead:HALT.tip,now:Date.now()});
if(output==='--verify')assert.deepEqual(JSON.parse(read('config/ev-fr-national-v2-admission.json')),JSON.parse(JSON.stringify(manifest)));
else writeFileSync(output,JSON.stringify(manifest)+'\n');
console.log(JSON.stringify({readmission:output==='--verify'?'verified':'prepared',manifestPin:digest(manifest),replayedEvents:HALT.sequence+1,statePin:HALT.statePin,done:state.done.length,queue:state.queue.length,reports:state.reports.length,probe:request.group,providerCalls:0,publication:false}));

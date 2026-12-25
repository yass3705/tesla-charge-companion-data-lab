// Re-admission of the SAME national generation after a reviewed collector change. No network, no supplier call.
// Proves on the real journal that the change is replay-identical, that scope, identity, access method, rate envelope and
// collector code are unchanged (the owner instruction of 25 December only moves the review date of the access), and that no
// verified site can be requeued. Usage: JOURNAL REVIEW_COMMIT OUTPUT|--verify
import assert from 'node:assert/strict';
import {readFileSync as read,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {SOURCE} from './ev_fr_after.mjs';
import {supplierGate} from './ev_fr_access.mjs';
import {digest,parent,step,next,failures,COMPLEMENT} from './ev_fr_national_v2.mjs';
import {admitProvider} from './ev_fr_national_entry.mjs';
const PREVIOUS={commit:'7df5ce9da3cc09a52fd098b4b2facfb6860e6900',manifest:'1f137a3d16eea807160f303f263a6278fff82e55f3539453944db678c1a511b3'};
// A verified event of the live journal already produced by the previous admission; the epoch boundary is recorded later
// in the TCC admission, once the switch has happened.
const BASE='c383cf7520746e290f93f75d8306ea63fcda76a0';
const [journal,reviewCommit,output]=process.argv.slice(2);
assert(journal&&/^[a-f0-9]{40}$/.test(reviewCommit)&&output);
const hash=x=>createHash('sha256').update(x).digest('hex');
const git=(cwd,...a)=>execFileSync('git',['-C',cwd,...a],{encoding:'utf8',maxBuffer:30000000});
const old=p=>JSON.parse(git('.','show',PREVIOUS.commit+':'+p));
const previous=old('config/ev-fr-national-v2-admission.json');assert.equal(digest(previous),PREVIOUS.manifest);
const before=old('scripts/ev_fr_profiles/registry.json').find(p=>p.id==='historical');
const profile=supplierGate('provider','historical');
assert.deepEqual({...profile,proof:before.proof},{...before,expires:'2028-01-21T00:00:00Z'},'transport, identity, scope and limits must be unchanged');
assert(read('scripts/ev_fr_profiles/historical.txt','utf8').startsWith(git('.','show',PREVIOUS.commit+':scripts/ev_fr_profiles/historical.txt')),'the attestation may only be extended');
assert.equal(git(journal,'rev-parse','HEAD').trim(),BASE);
const head=JSON.parse(read(join(journal,'head.json')));assert.equal(head.event,'verified');
let state,prior;
for(let i=0;i<=head.sequence;i++){
  const bytes=read(join(journal,'events',String(i).padStart(8,'0')+'.json')),event=JSON.parse(bytes);
  if(i)state=step(state,event,prior);else{state=event.initialState;parent(state)}
  prior={bytes,event};
}
assert.equal(hash(prior.bytes),head.eventPin);assert.equal(parent(state),head.statePin);
const {kind,request}=next(state,Math.max(Date.now(),state.due),COMPLEMENT),done=new Set(state.done);
const waiting=new Set(failures(state));
// The generation is finished: nothing is left to ask, so the next supplier call belongs to the next generation.
assert(kind==='review'&&!request&&state.queue.length===0&&waiting.size===0);
const paths={adapter:'scripts/ev_fr_national_entry.mjs',reducer:'scripts/ev_fr_national_v2.mjs',access:'scripts/ev_fr_access.mjs',after:'scripts/ev_fr_after.mjs',diagnostics:'scripts/ev_fr_diagnostics.mjs',
  registry:'scripts/ev_fr_profiles/registry.json',workflow:'.github/workflows/ev-fr-national-v2-inactive.yml',selection:'scripts/ev_fr_national_selection.py'};
const codeHashes=Object.fromEntries(Object.entries(paths).map(([k,p])=>[k,hash(read(p))]));codeHashes.historical=hash(SOURCE);
for(const k of ['adapter','reducer','access','after','diagnostics','workflow','selection','historical'])assert.equal(codeHashes[k],previous.codeHashes[k],k+' must be unchanged');
const envelope=previous.ownerAttestation.localRateEnvelope;assert.equal(envelope.expires,before.expires);
const manifest={...previous,profileProof:profile.proof,reviewCommit,codeHashes,previous:{...PREVIOUS,provenAt:BASE},ownerAttestation:{...previous.ownerAttestation,extension:'Owner instruction 2026-12-25: access kept after 2027-01-21, same identity and same limits',localRateEnvelope:{...envelope,expires:profile.expires}}};
admitProvider({manifest,profile,state,codeHashes,branchHead:BASE,workflowHead:BASE,now:Date.now()});
if(output==='--verify')assert.deepEqual(JSON.parse(read('config/ev-fr-national-v2-admission.json')),JSON.parse(JSON.stringify(manifest)));
else writeFileSync(output,JSON.stringify(manifest)+'\n');
console.log(JSON.stringify({readmission:output==='--verify'?'verified':'prepared',manifestPin:digest(manifest),replayedEvents:head.sequence+1,statePin:head.statePin,done:state.done.length,queue:state.queue.length,reports:state.reports.length,askedAgain:waiting.size,providerCalls:0,publication:false}));

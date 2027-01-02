// Re-admission of the national collection after a reviewed collector change. No network, no supplier call.
// Proves on the real journal that the change is replay-identical, that scope, identity, access method, attestation, rate envelope
// and workflow are unchanged (2 January 2027: only the reading of large sites, and of a map tile the supplier would cut, is new),
// and that the last generation is finished, so the next supplier call belongs to the next one. Usage: JOURNAL REVIEW_COMMIT OUTPUT|--verify
import assert from 'node:assert/strict';
import {readFileSync as read,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {SOURCE} from './ev_fr_after.mjs';
import {supplierGate} from './ev_fr_access.mjs';
import {digest,parent,step,next,failures,manifestFor,LARGE} from './ev_fr_national_v2.mjs';
import {admitProvider} from './ev_fr_national_entry.mjs';
const PREVIOUS={commit:'5fa0f5ada4f0a71ccb6f5fdcd73bdae0bfdc38ec',manifest:'db70add66f50d72cdd7f61ffba728eb5a43f97f2d1fc60b1193f537c933a4836'};
// Last verified event of the generation that the previous admission finished.
const BASE='33125ec64db523f8f86aec0444dea4f108000d6b';
const [journal,reviewCommit,output]=process.argv.slice(2);
assert(journal&&/^[a-f0-9]{40}$/.test(reviewCommit)&&output);
const hash=x=>createHash('sha256').update(x).digest('hex');
const git=(cwd,...a)=>execFileSync('git',['-C',cwd,...a],{encoding:'utf8',maxBuffer:30000000});
const old=p=>JSON.parse(git('.','show',PREVIOUS.commit+':'+p));
const previous=old('config/ev-fr-national-v2-admission.json');assert.equal(digest(previous),PREVIOUS.manifest);
const before=old('scripts/ev_fr_profiles/registry.json').find(p=>p.id==='historical');
const profile=supplierGate('provider','historical');
assert.deepEqual(profile,before,'transport, identity, scope and limits must be unchanged');
assert.equal(read('scripts/ev_fr_profiles/historical.txt','utf8'),git('.','show',PREVIOUS.commit+':scripts/ev_fr_profiles/historical.txt'),'the attestation must be unchanged');
assert.equal(git(journal,'rev-parse','HEAD').trim(),BASE);
const head=JSON.parse(read(join(journal,'head.json')));assert.equal(head.event,'verified');
let state,prior;
for(let i=0;i<=head.sequence;i++){
  const bytes=read(join(journal,'events',String(i).padStart(8,'0')+'.json')),event=JSON.parse(bytes);
  if(i)state=step(state,event,prior);else{state=event.initialState;parent(state)}
  prior={bytes,event};
}
assert.equal(hash(prior.bytes),head.eventPin);assert.equal(parent(state),head.statePin);
const {kind,request}=next(state,Math.max(Date.now(),state.due),LARGE),done=new Set(state.done);
const waiting=new Set(failures(state));
assert(kind==='review'&&!request&&state.queue.length===0&&waiting.size===0);
const paths={adapter:'scripts/ev_fr_national_entry.mjs',reducer:'scripts/ev_fr_national_v2.mjs',access:'scripts/ev_fr_access.mjs',after:'scripts/ev_fr_after.mjs',diagnostics:'scripts/ev_fr_diagnostics.mjs',
  registry:'scripts/ev_fr_profiles/registry.json',workflow:'.github/workflows/ev-fr-national-v2-inactive.yml',selection:'scripts/ev_fr_national_selection.py',large:'scripts/ev_large_sites.mjs'};
const codeHashes=Object.fromEntries(Object.entries(paths).map(([k,p])=>[k,hash(read(p))]));codeHashes.historical=hash(SOURCE);
for(const k of ['access','after','diagnostics','registry','workflow','selection','historical'])assert.equal(codeHashes[k],previous.codeHashes[k],k+' must be unchanged');
const envelope=previous.ownerAttestation.localRateEnvelope;assert.equal(envelope.expires,before.expires);
const manifest={...previous,reviewCommit,codeHashes,previous:{...PREVIOUS,provenAt:BASE},batch:{...previous.batch,plan:LARGE}};
admitProvider({manifest:manifestFor(manifest,state),profile,state,codeHashes,branchHead:BASE,workflowHead:BASE,now:Date.now()});
if(output==='--verify')assert.deepEqual(JSON.parse(read('config/ev-fr-national-v2-admission.json')),JSON.parse(JSON.stringify(manifest)));
else writeFileSync(output,JSON.stringify(manifest)+'\n');
console.log(JSON.stringify({readmission:output==='--verify'?'verified':'prepared',manifestPin:digest(manifest),replayedEvents:head.sequence+1,statePin:head.statePin,done:state.done.length,queue:state.queue.length,reports:state.reports.length,askedAgain:waiting.size,providerCalls:0,publication:false}));

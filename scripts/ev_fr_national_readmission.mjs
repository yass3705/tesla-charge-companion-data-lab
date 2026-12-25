// Re-admission of the SAME national generation after a reviewed collector change. No network, no supplier call.
// Proves on the real journal that the change is replay-identical, that scope, identity, access method, rate envelope
// and expiry are unchanged (the owner instruction of 25 December only adds the two weekly generations and the pass), and that no verified site can be requeued. Usage: JOURNAL REVIEW_COMMIT OUTPUT|--verify
import assert from 'node:assert/strict';
import {readFileSync as read,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {SOURCE} from './ev_fr_after.mjs';
import {supplierGate} from './ev_fr_access.mjs';
import {digest,parent,step,next,failures,COMPLEMENT} from './ev_fr_national_v2.mjs';
import {admitProvider} from './ev_fr_national_entry.mjs';
const PREVIOUS={commit:'b3e7908626b35a4e3834743067cdb9649a2b796f',manifest:'2d1b147d4588fcfabd932dc1185ca0f48d6407131bf8b64c003861ccc24058a7'};
// A verified event of the live journal already produced by the previous admission; the epoch boundary is recorded later
// in the TCC admission, once the switch has happened.
const BASE='34a310650edb7b0966c90eaf3b525e75b233acfa';
const RENEWAL={approved:true,from:'2026-12-28',weekdays:[1,4],minSites:35000,maxSites:50000};
const [journal,reviewCommit,output]=process.argv.slice(2);
assert(journal&&/^[a-f0-9]{40}$/.test(reviewCommit)&&output);
const hash=x=>createHash('sha256').update(x).digest('hex');
const git=(cwd,...a)=>execFileSync('git',['-C',cwd,...a],{encoding:'utf8',maxBuffer:30000000});
const old=p=>JSON.parse(git('.','show',PREVIOUS.commit+':'+p));
const previous=old('config/ev-fr-national-v2-admission.json');assert.equal(digest(previous),PREVIOUS.manifest);
const before=old('scripts/ev_fr_profiles/registry.json').find(p=>p.id==='historical');
const profile=supplierGate('provider','historical');
assert.deepEqual({...profile,proof:before.proof},{...before,renewals:true},'transport, identity, scope, limits and expiry must be unchanged');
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
assert.equal(kind,'collect');assert(state.queue.length===0&&request.group.every(x=>waiting.has(x)));assert(![...request.group,...request.paged].some(x=>done.has(x)));
assert(request.paged.length<=5&&5*request.paged.length+Math.ceil(request.group.length/5)<=60);
const paths={adapter:'scripts/ev_fr_national_entry.mjs',reducer:'scripts/ev_fr_national_v2.mjs',access:'scripts/ev_fr_access.mjs',after:'scripts/ev_fr_after.mjs',diagnostics:'scripts/ev_fr_diagnostics.mjs',
  registry:'scripts/ev_fr_profiles/registry.json',workflow:'.github/workflows/ev-fr-national-v2-inactive.yml',selection:'scripts/ev_fr_national_selection.py'};
const codeHashes=Object.fromEntries(Object.entries(paths).map(([k,p])=>[k,hash(read(p))]));codeHashes.historical=hash(SOURCE);
for(const k of ['access','after','diagnostics','historical'])assert.equal(codeHashes[k],previous.codeHashes[k],k+' must be unchanged');
const manifest={...previous,profileProof:profile.proof,workflowHash:codeHashes.workflow,reviewCommit,codeHashes,renewal:RENEWAL,previous:{...PREVIOUS,provenAt:BASE},batch:{plan:COMPLEMENT,maxCalls:60,maxPaged:5,minLotGapMs:120000}};
admitProvider({manifest,profile,state,codeHashes,branchHead:BASE,workflowHead:BASE,now:Date.now()});
if(output==='--verify')assert.deepEqual(JSON.parse(read('config/ev-fr-national-v2-admission.json')),JSON.parse(JSON.stringify(manifest)));
else writeFileSync(output,JSON.stringify(manifest)+'\n');
console.log(JSON.stringify({readmission:output==='--verify'?'verified':'prepared',manifestPin:digest(manifest),replayedEvents:head.sequence+1,statePin:head.statePin,done:state.done.length,queue:state.queue.length,reports:state.reports.length,askedAgain:waiting.size,nextLot:{paged:request.paged.length,group:request.group.length},providerCalls:0,publication:false}));

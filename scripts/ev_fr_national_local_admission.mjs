// Create only the local national-generation admission from an actually replayed journal.
// Owner attestation preserves existing FR scope; it does not assert independent supplier terms.
import assert from 'node:assert/strict';
import {readFileSync as read,writeFileSync as write} from 'node:fs';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {SOURCE} from './ev_fr_after.mjs';
import {supplierGate} from './ev_fr_access.mjs';
import {initializeFromPilot,digest,parent,next} from './ev_fr_national_v2.mjs';
import {admitProvider} from './ev_fr_national_entry.mjs';
const gen='fr-live-national-20261222-01',review='0db9dc7b2c128fe309df10526614e85671d6a09e';
const geometry='4a9c47a3c13173113d2dd690fb3df22f22057d6363fb9aad9147e0973ee90fe6';
const hash=x=>createHash('sha256').update(x).digest('hex');
const pathHash=p=>hash(read(p));
const git=(cwd,...args)=>execFileSync('git',['-C',cwd,...args],{encoding:'utf8'}).trim();
const [selectionFile,root,output]=process.argv.slice(2);
assert(selectionFile&&root&&output);
const approvedPrevious='0db9dc7b2c128fe309df10526614e85671d6a09e';
const previousRegistry=JSON.parse(execFileSync('git',['show',approvedPrevious+':scripts/ev_fr_profiles/registry.json'],{encoding:'utf8'}));
const before=previousRegistry.find(p=>p.id==='historical'),profile=supplierGate('provider','historical');
assert(before.generation==='fr-live-20261221-02'&&before.proof==='a5969234e35c66ff96fa5462cec62f55f5b2834669b2e8857ea804f6177245a8'&&before.transport==='e398a44dc6030044ac448602127651d09d9a4df9b519281098ece6f14f533125');
assert.equal(before.expires,'2027-01-21T00:00:00Z');assert.equal(before.minIntervalMs,750);assert.equal(before.maxCalls,688);
assert.equal(before.country,'FR');assert.deepEqual(before.scope,['inventory','details','tariffs']);
assert.deepEqual(profile,{...before,generation:gen,reviewCommit:review}); // only these two local review fields change.
assert.equal(git(root,'rev-parse','HEAD'),'ae60a5d9342c374d827f838575d59135eed1830b');
const {selected,geometryPin}=JSON.parse(read(selectionFile));assert.equal(geometryPin,geometry);
const inventoryPin=pathHash(root+'/lot-000000/raw.json'),journalPin=JSON.parse(read(root+'/head.json')).pin;
const state=await initializeFromPilot({root,generation:gen,selected,geometryPin,inventoryPin,journalPin});
assert.equal(state.selected.length,41280);assert.equal(state.done.length,5369);assert.equal(state.queue.length,35588);assert.equal(state.reports.length,323);
assert.equal(next(state,Math.max(Date.now(),state.due)).request.group.length,200);
const paths={adapter:'scripts/ev_fr_national_entry.mjs',reducer:'scripts/ev_fr_national_v2.mjs',access:'scripts/ev_fr_access.mjs',after:'scripts/ev_fr_after.mjs',diagnostics:'scripts/ev_fr_diagnostics.mjs',
 registry:'scripts/ev_fr_profiles/registry.json',workflow:'.github/workflows/ev-fr-national-v2-inactive.yml'};
const codeHashes=Object.fromEntries(Object.entries(paths).map(([k,p])=>[k,pathHash(p)]));codeHashes.historical=hash(SOURCE);
const manifest={schema:'fr-national-admission/v2',approved:true,repository:'yass3705/tesla-charge-companion-data-lab',generation:gen,profileId:'historical',profileProof:profile.proof,profileTransport:profile.transport,
 source:SOURCE,reviewCommit:review,geometryPin,inventoryPin,selectionPin:digest(state.selected),workflowHash:codeHashes.workflow,codeHashes,
 ownerAttestation:{prior:'Owner confirmation 2026-12-21 (historical.txt)',latest:'Sentinel_61284ae43f2881918631a08e7ca2f221',scope:'unchanged FR fresh inventory/detail/pricing only; existing protected binding; serial historical pacing; no provider terms independently asserted',
  localRateEnvelope:{inventoryCallsPerManualRun:568,segmentsPerManualRun:2,maxRequestsPerSegment:60,minIntervalMs:750,maxCalls:688,expires:profile.expires}},
 bootstrap:{kind:'pilot',parent:git(root,'rev-parse','HEAD'),selected:state.selected,journalPin}};
admitProvider({manifest,profile,state,codeHashes,branchHead:git('.','rev-parse','HEAD'),workflowHead:git('.','rev-parse','HEAD'),now:Date.now()});
write(output,JSON.stringify(manifest)+'\n',{mode:0o600,flag:'wx'});
console.log(JSON.stringify({localAdmissionPrepared:true,publication:false,providerCalls:0,generation:gen,manifestPin:digest(manifest),inventoryPin,selectionPin:manifest.selectionPin,statePin:parent(state),inherited:state.done.length,fresh:state.queue.length,held:state.reports.length,profileUnchangedExcept:['generation','reviewCommit']}));

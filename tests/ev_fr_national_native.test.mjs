import assert from 'node:assert/strict';
import {test} from 'node:test';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
import {SOURCE} from '../scripts/ev_fr_after.mjs';
import {digest,initializeFixture} from '../scripts/ev_fr_national_v2.mjs';
import {initializeNativeFixture,executeFixture,renewNativeFixture,admitProvider} from '../scripts/ev_fr_national_entry.mjs';
const hex=x=>String(x).repeat(64),sha=x=>String(x).repeat(40);
const source=resolve('historical');
const at=Date.now();
const gen='fr-national-fixture-20261222';
const args={generation:gen,selected:Array.from({length:201},(_,i)=>String(100+i)),inventoryPin:hex(1),geometryPin:hex(2),sourceReceipt:hex(3)};
test('reviewed scope required; fixture or earlier profile cannot admit a national provider call',()=>{
 const state=initializeFixture({...args,generation:'fr-live-national-20261222'});
 const codeHashes=Object.fromEntries(['adapter','reducer','access','after','diagnostics','registry','historical','workflow'].map(k=>[k,hex(1)]));
 const profile={id:'synthetic-example-only',kind:'provider',approved:true,coversAutomatedCollection:true,redactionReviewed:true,generation:state.generation,country:'FR',scope:['inventory','details','tariffs'],source:SOURCE,proof:hex(3),transport:hex(7),validFrom:new Date(at-60000).toISOString(),expires:new Date(at+60000).toISOString()};
 const manifest={schema:'fr-national-admission/v2',approved:true,repository:'yass3705/tesla-charge-companion-data-lab',generation:state.generation,profileId:profile.id,profileProof:profile.proof,profileTransport:profile.transport,geometryPin:state.geometryPin,inventoryPin:state.inventoryPin,selectionPin:digest(state.selected),source:SOURCE,workflowHash:codeHashes.workflow,reviewCommit:sha(4),codeHashes};
 const context={state,manifest,profile,codeHashes,branchHead:sha(5),workflowHead:sha(5),now:at};
 admitProvider(context); // purely synthetic admission fixture; not a call, grant or approved actual profile.
 for(const bad of [{manifest:undefined},{profile:{...profile,kind:'fixture'}},{profile:{...profile,generation:'fr-live-20261221-02'}},{manifest:{...manifest,geometryPin:hex(8)}},{codeHashes:{...codeHashes,adapter:hex(9)}},{branchHead:sha(7)},{now:at+62000}]){
   assert.throws(()=>admitProvider({...context,...bad}));
 }
});
test('native git journal runs the real historical collector interface on fixture transport and rolls over',{skip:!process.env.NATIONAL_NATIVE_TEST},async()=>{
 const dir=mkdtempSync(join(tmpdir(),'ev-national-bare-'));const prior=process.env.GIT_ALLOW_PROTOCOL;process.env.GIT_ALLOW_PROTOCOL='file';
 try {
  execFileSync('git',['init','--bare','-q',dir]);const url=pathToFileURL(dir).href,state=initializeFixture(args);
  const a=await initializeNativeFixture(url,state);
  const first=await executeFixture({url,generation:gen,expected:a,run:'fixture-1',source});
  assert.equal(first.verified,200);assert.equal(first.remaining,1);assert.equal(first.action.kind,'collect');
  await assert.rejects(executeFixture({url,generation:gen,expected:a,run:'stale',source,opener:()=>{throw Error('must not open stale transport')}}),/STALE_HANDOFF/);
  const second=await executeFixture({url,generation:gen,expected:first.tip,run:'fixture-2',source});
  assert.equal(second.verified,201);assert.equal(second.remaining,0);assert.equal(second.action.kind,'terminal');
  const nextArgs={...args,generation:'fr-national-fixture-20261223',inventoryPin:hex(4)};const now=Date.now();
  const renewal=await renewNativeFixture(url,gen,second.tip,now,nextArgs);
  assert.equal(await renewNativeFixture(url,gen,second.tip,now,nextArgs),renewal);
  console.log(JSON.stringify({fixtureNative:true,verified:second.verified,terminal:true,renewalIdempotent:true,providerCalls:0,published:false}));
 }finally{if(prior===undefined)delete process.env.GIT_ALLOW_PROTOCOL;else process.env.GIT_ALLOW_PROTOCOL=prior;rmSync(dir,{recursive:true,force:true})}
});
test('native failed opener reserves durable hold and does not retry blindly',{skip:!process.env.NATIONAL_NATIVE_TEST},async()=>{
 const dir=mkdtempSync(join(tmpdir(),'ev-national-crash-'));const prior=process.env.GIT_ALLOW_PROTOCOL;process.env.GIT_ALLOW_PROTOCOL='file';
 try{
  execFileSync('git',['init','--bare','-q',dir]);const url=pathToFileURL(dir).href,a=await initializeNativeFixture(url,initializeFixture(args));
  await assert.rejects(executeFixture({url,generation:gen,expected:a,run:'fixture-crash',source,opener:()=>{throw Error('simulated opener fault')}}),/simulated opener fault/);
  const ref='refs/heads/review/ev-fr-national-fixture-20261222';
  const b=execFileSync('git',['-C',dir,'rev-parse',ref],{encoding:'utf8'}).trim();assert.notEqual(a,b);
  const held=await executeFixture({url,generation:gen,expected:b,run:'fixture-post-crash',source,opener:()=>{throw Error('must not reopen')}});
  assert.equal(held.action.kind,'hold');assert.equal(held.action.reason,'unresolved_reservation');
 }finally{if(prior===undefined)delete process.env.GIT_ALLOW_PROTOCOL;else process.env.GIT_ALLOW_PROTOCOL=prior;rmSync(dir,{recursive:true,force:true})}
});

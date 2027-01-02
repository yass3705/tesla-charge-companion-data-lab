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
import {inspectNational,qualificationInput,queuePlan,officialRun,TCC_CONSUMER} from '../scripts/ev_fr_national_tcc_source.mjs';
import {openProfile} from '../scripts/ev_fr_access.mjs';
import {validateNationalProposal} from '../scripts/ev_fr_national_tcc_stage.mjs';
const hex=x=>String(x).repeat(64),sha=x=>String(x).repeat(40);
const source=resolve('historical');
const at=Date.now();
const gen='fr-national-fixture-20261222';
const args={generation:gen,selected:Array.from({length:201},(_,i)=>String(100+i)),inventoryPin:hex(1),geometryPin:hex(2),sourceReceipt:hex(3)};
test('reviewed scope required; fixture or earlier profile cannot admit a national provider call',()=>{
 const state=initializeFixture({...args,generation:'fr-live-national-20261222'});
 const codeHashes=Object.fromEntries(['adapter','reducer','access','after','diagnostics','registry','historical','workflow','selection','large'].map(k=>[k,hex(1)]));
 const profile={id:'synthetic-example-only',kind:'provider',approved:true,coversAutomatedCollection:true,redactionReviewed:true,generation:state.generation,country:'FR',scope:['inventory','details','tariffs'],source:SOURCE,proof:hex(3),transport:hex(7),validFrom:new Date(at-60000).toISOString(),expires:new Date(at+60000).toISOString()};
 const manifest={schema:'fr-national-admission/v2',approved:true,repository:'yass3705/tesla-charge-companion-data-lab',generation:state.generation,profileId:profile.id,profileProof:profile.proof,profileTransport:profile.transport,geometryPin:state.geometryPin,inventoryPin:state.inventoryPin,selectionPin:digest(state.selected),source:SOURCE,workflowHash:codeHashes.workflow,reviewCommit:sha(4),codeHashes};
 const context={state,manifest,profile,codeHashes,branchHead:sha(5),workflowHead:sha(5),now:at};
 admitProvider(context); // purely synthetic admission fixture; not a call, grant or approved actual profile.
 for(const bad of [{manifest:undefined},{profile:{...profile,kind:'fixture'}},{profile:{...profile,generation:'fr-live-20261221-02'}},{profile:{...profile,generation:'fr-live-20261221-02',renewals:true}},{manifest:{...manifest,geometryPin:hex(8)}},{codeHashes:{...codeHashes,adapter:hex(9)}},{branchHead:sha(7)},{now:at+62000}]){
   assert.throws(()=>admitProvider({...context,...bad}));
 }
 admitProvider({...context,profile:{...profile,generation:'fr-live-20261221-02',renewals:true},manifest:{...manifest,bootstrap:{kind:'renewal'}}});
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
  const local=mkdtempSync(join(tmpdir(),'ev-national-consumer-'));
  try{
    execFileSync('git',['clone','-q','--single-branch','--branch','review/ev-fr-national-fixture-20261222',url,local]);
    const view=await inspectNational({root:local,commit:second.tip,fixture:true});
    assert.deepEqual(view.entries.map(x=>[x.lot,x.sites,x.complete,x.eligible]),[[1,200,true,false],[2,1,true,false]]);
    const queue=queuePlan(view,sha(4));assert.equal(queue.consumer.workflowId,464106426);assert.equal(queue.qualify.length,0);assert.equal(queue.held.length,2);
    assert.throws(()=>qualificationInput(view,1),/NON_PROMOTABLE_FIXTURE/);
    assert.throws(()=>validateNationalProposal(view,{schema:'data-lab/ev-fr-native-national-delta/v2',publication:false,lot:1,rows:[],additions:[]},sha(4)),/NON_PROMOTABLE_FIXTURE/);
    assert.throws(()=>validateNationalProposal(view,{publication:false,lot:1,rows:[],additions:[]},sha(4)),/NATIONAL_DELTA_SCHEMA/);
    await assert.rejects(inspectNational({root:local,commit:second.tip,fixture:false}),/NATIONAL_NOT_NATIVE/);
    console.log(JSON.stringify({nativeV2TccFixture:true,held:queue.held.length,qualify:queue.qualify.length,consumerWorkflow:queue.consumer.workflowId,published:false}));
  }finally{rmSync(local,{recursive:true,force:true})}
  const nextArgs={...args,generation:'fr-national-fixture-20261223',inventoryPin:hex(4)};const now=Date.now();
  const renewal=await renewNativeFixture(url,gen,second.tip,now,nextArgs);
  assert.equal(await renewNativeFixture(url,gen,second.tip,now,nextArgs),renewal);
  console.log(JSON.stringify({fixtureNative:true,verified:second.verified,terminal:true,renewalIdempotent:true,providerCalls:0,published:false}));
 }finally{if(prior===undefined)delete process.env.GIT_ALLOW_PROTOCOL;else process.env.GIT_ALLOW_PROTOCOL=prior;rmSync(dir,{recursive:true,force:true})}
});
test('one native lot mixes five paged retries with 175 new sites, in series and within sixty calls',{skip:!process.env.NATIONAL_NATIVE_TEST},async()=>{
 const dir=mkdtempSync(join(tmpdir(),'ev-national-mixed-')),local=mkdtempSync(join(tmpdir(),'ev-national-mixed-read-'));const prior=process.env.GIT_ALLOW_PROTOCOL;process.env.GIT_ALLOW_PROTOCOL='file';
 try{
  execFileSync('git',['init','--bare','-q',dir]);const url=pathToFileURL(dir).href,fresh=initializeFixture(args),retry=fresh.queue.slice(0,5);
  const a=await initializeNativeFixture(url,{...fresh,retry,attempts:Object.fromEntries(retry.map(id=>[id,1]))});
  let active=0,peak=0;const calls=[];
  // Two synthetic pages per paged site: the shared generated profile only answers grouped queries.
  const page=({pk,after})=>{const n=after?2:1,edge=(node,more)=>({pageInfo:{hasNextPage:more,endCursor:'c'+n},edges:[{cursor:'c'+n,node}]});
   const plug={pk:`p${pk}-${n}`,kilowatts:22,standard:{name:'IEC_62196_T2'},priceComponents:[{__typename:'ConsumptionRate',formattedValue:'1 EUR'}]};
   return {status:200,ms:1,json:{data:{chargingLocation:{chargingLocationPk:pk,evses:edge({pk:`u${pk}-${n}`,physicalReference:`FRTEST${pk}${n}`,status:'AVAILABLE',connectors:edge(plug,false)},n===1)}}}}};
  const opener=async()=>{const {detailReply}=await openProfile('fixture','fixture');return {detailReply:async(...x)=>{active++;peak=Math.max(peak,active);calls.push(x[1].pk?'paged':'group');try{return x[1].pk?page(x[1]):await detailReply(...x)}finally{active--}}}};
  const first=await executeFixture({url,generation:gen,expected:a,run:'fixture-mixed',source,opener});
  assert.equal(first.verified,180);assert.equal(first.remaining,21);assert.equal(peak,1);assert(calls.length<=60);
  assert.equal(calls.filter(x=>x==='paged').length,10);assert.equal(calls.filter(x=>x==='group').length,35);
  const second=await executeFixture({url,generation:gen,expected:first.tip,run:'fixture-mixed-2',source});
  assert.equal(second.verified,201);assert.equal(second.action.kind,'terminal');
  execFileSync('git',['clone','-q','--single-branch','--branch','review/ev-fr-national-fixture-20261222',url,local]);
  const view=await inspectNational({root:local,commit:second.tip,fixture:true});
  assert.deepEqual(view.entries.map(x=>[x.lot,x.sites,x.complete]),[[1,180,true],[2,21,true]]);
 }finally{if(prior===undefined)delete process.env.GIT_ALLOW_PROTOCOL;else process.env.GIT_ALLOW_PROTOCOL=prior;for(const d of [dir,local])rmSync(d,{recursive:true,force:true})}
});
test('large sites are read to their last charging point and the journal replays in the consumer',{skip:!process.env.NATIONAL_NATIVE_TEST},async()=>{
 const dir=mkdtempSync(join(tmpdir(),'ev-national-large-')),local=mkdtempSync(join(tmpdir(),'ev-national-large-read-'));const prior=process.env.GIT_ALLOW_PROTOCOL;process.env.GIT_ALLOW_PROTOCOL='file';
 try{
  execFileSync('git',['init','--bare','-q',dir]);const url=pathToFileURL(dir).href;
  // 30 and 150 charging points, 800 (more than the sixty calls of one lot), and one that always fails on its second page.
  const sizes={100:30,101:150,102:800,103:20},broken='103';
  const plug=(pk,i)=>({pk:`p${pk}-${i}`,kilowatts:22,standard:{name:'IEC_62196_T2'},priceComponents:[{__typename:'ConsumptionRate',formattedValue:'1 EUR'}]});
  const page=(pk,from)=>{const size=sizes[pk]??1,to=Math.min(from+12,size);return {chargingLocationPk:pk,evses:{pageInfo:{hasNextPage:to<size,endCursor:'c'+(to-1)},
   edges:Array.from({length:to-from},(_,k)=>({cursor:'c'+(from+k),node:{pk:`u${pk}-${from+k}`,physicalReference:`FRTEST${pk}${from+k}`,status:'AVAILABLE',connectors:{pageInfo:{hasNextPage:false,endCursor:'x'},edges:[{node:plug(pk,from+k)}]}}}))}}};
  let calls=0;const opener=async()=>({detailReply:async(query,vars)=>{calls++;
   if(vars.pk){const from=vars.after?Number(vars.after.slice(1))+1:0;if(vars.pk===broken&&from)return {status:200,ms:1,json:{data:{chargingLocation:null},errors:[{path:['chargingLocation']}]}};return {status:200,ms:1,json:{data:{chargingLocation:page(vars.pk,from)}}}}
   return {status:200,ms:1,json:{data:Object.fromEntries([...query.matchAll(/(s\d):\s*chargingLocation\(pk:\s*"(\d+)"/g)].map(([,k,id])=>[k,page(id,0)]))}};
  }});
  let at=await initializeNativeFixture(url,initializeFixture(args)),last,lots=0;
  do{const before=calls;last=await executeFixture({url,generation:gen,expected:at,run:'fixture-large-'+lots,source,opener});at=last.tip;assert(calls-before<=60);assert(++lots<12)}while(last.action.kind==='collect');
  assert.deepEqual(last.action,{kind:'review',count:2});
  execFileSync('git',['clone','-q','--single-branch','--branch','review/ev-fr-national-fixture-20261222',url,local]);
  const view=await inspectNational({root:local,commit:at,fixture:true}),count=id=>view.verified.find(x=>x.id===id)?.detail.evses.edges.length;
  assert.deepEqual(Object.keys(sizes).map(count),[30,150,undefined,undefined]);assert.equal(view.verified.length,199);
  assert.deepEqual(view.state.reports.map(r=>[r.id,r.reason,r.attempts]),[['102','page_budget',2],['103','provider_page_unverified',3]]);
  assert.deepEqual([view.state.queue,view.state.long,lots<=8],[[],[],true]);
 }finally{if(prior===undefined)delete process.env.GIT_ALLOW_PROTOCOL;else process.env.GIT_ALLOW_PROTOCOL=prior;for(const d of [dir,local])rmSync(d,{recursive:true,force:true})}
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

test('official run proof must bind exact distinct national workflow, branch, revision and actor',()=>{
 const expected={id:'123',workflowId:987654,workflowHead:sha(7)};
 const fixture={id:123,repository:{id:1339783323},head_repository:{id:1339783323},workflow_id:987654,path:'.github/workflows/ev-fr-national-v2-inactive.yml',head_branch:'qualify/ev-fr-national-v2',head_sha:sha(7),event:'workflow_dispatch',run_attempt:1,status:'completed',conclusion:'success',actor:{id:41898282,login:'github-actions[bot]'},triggering_actor:{id:41898282}};
 officialRun(fixture,expected); // synthetic metadata only, not a received GitHub admission.
 for(const row of [{workflow_id:462260751},{workflow_id:TCC_CONSUMER.workflowId},{head_branch:'qualify/v9-ev-provider-first-20261206'},{head_sha:sha(8)},{path:'.github/workflows/ev-fr-production.yml'},{conclusion:'failure'},{run_attempt:2},{triggering_actor:{id:7}}])assert.throws(()=>officialRun({...fixture,...row},expected));
});

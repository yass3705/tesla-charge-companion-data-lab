import assert from 'node:assert/strict';
import {test} from 'node:test';
import {mkdtempSync,rmSync,mkdirSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
import {parent,digest,initializeFixture,next,reserve,verify,recover,step,renew,closing,failures,manifestFor,slotGeneration,RECOVERY,COMPLEMENT,MIXED,LARGE} from '../scripts/ev_fr_national_v2.mjs';
import {wholeTile,FULL} from '../scripts/ev_large_sites.mjs';
import {inventoryDecision,inventoryFixture} from '../scripts/ev_fr_national_entry.mjs';
import {admissionFor,loadAdmission,inspectNational,qualificationInput,officialStart,withPrior} from '../scripts/ev_fr_national_tcc_source.mjs';
import {decide} from '../scripts/ev_fr_national_cycle.mjs';
const hex=x=>String(x).repeat(64),sha=x=>String(x).repeat(40),iso=t=>new Date(t).toISOString();
const t=Date.parse('2026-12-28T00:30:00Z'),hour=3600000,bad='provider_site_graphql_error',halt='provider_transport_budget';
const renewal={approved:true,from:'2026-12-28',weekdays:[1,4],minSites:2,maxSites:1000};
const args={generation:'fr-national-fixture-20261224',selected:Array.from({length:450},(_,i)=>String(1000+i)),inventoryPin:hex(1),geometryPin:hex(2),sourceReceipt:hex(3)};
const report=(id,attempts=1,reason=bad)=>({id,reason,attempts,resolution:null,originReceipt:hex(5)});
const failed=(n,more=[])=>{const reports=[...args.selected.slice(0,n).map(id=>report(id)),...more],gone=new Set(reports.map(r=>r.id));
  return initializeFixture({...args,done:args.selected.filter(id=>!gone.has(id)),reports});};
// `answer(id)` gives the reason of a failure, or nothing for a complete site; `reached` stops the lot after a lost connection.
const lot=(s,at,answer=()=>undefined,reached=Infinity)=>{
  const c=reserve(s,parent(s),at,'r',COMPLEMENT),asked=[...c.claim.request.group,...c.claim.request.paged],verified=[],pending=[];
  asked.forEach((id,i)=>{const reason=i>=reached+5?'not_attempted':i>=reached?'provider_transport_unverified':answer(id);
    if(reason)pending.push({id,reason});else verified.push({id,observedAt:iso(at+1),detail:{chargingLocationPk:id,evses:{pageInfo:{hasNextPage:false},edges:[]}}})});
  const h=reached<asked.length?halt:null,codes=Array(Math.ceil(Math.min(asked.length,reached+5)/5)).fill(200);if(h)codes[codes.length-1]=0;
  const result={checkpoint:{scope:'provider_details_before_irve',verified,pending,halt:h,resumeNotBeforeUtc:null},
    proof:{publication:false,requested:asked.length,verified:verified.length,pending:pending.length,halt:h,resumeNotBeforeUtc:null,realCalls:codes.length,attempts:codes.map(status=>({status}))}};
  return {asked,s:verify(c,parent(c),'r',result,at+10),last:{kind:'verified',run:'r',result,finishedAt:at+10,quotaUntil:0,retryAfterUntil:0}};
};

test('sites in error are asked again together after the queue, twice at most, and never the ones that succeeded',()=>{
  let s=failed(210,[report('1449',2,'page_budget')]);
  assert.equal(next(s,t).kind,'review');assert.equal(next(s,t,MIXED).kind,'review');assert.equal(failures(s).length,210);
  const first=lot(s,t,id=>id==='1003'?bad:undefined);assert.equal(first.asked.length,200);s=first.s;
  assert.deepEqual([s.done.length,s.queue.length,s.reports.length],[438,0,12]);assert.equal(s.reports.find(r=>r.id==='1003').attempts,2);
  const second=lot(s,t+100,id=>id==='1003'?bad:undefined);
  assert.deepEqual(second.asked.length,11);assert.equal(second.asked.at(-1),'1003'); // first failures before second ones
  s=second.s;assert.equal(s.reports.find(r=>r.id==='1003').attempts,3);
  assert.deepEqual(next(s,t+200,COMPLEMENT),{kind:'review',count:2});assert.equal(closing(s,t+200),'review');
  const untouched=failed(3),plain=initializeFixture(args);
  assert.deepEqual(next({...plain,reports:[]},t,COMPLEMENT),next(plain,t,MIXED));
  assert.equal(digest(step(plain,{kind:'reservation',run:'1',startedAt:t,plan:COMPLEMENT})),digest(step(plain,{kind:'reservation',run:'1',startedAt:t,plan:MIXED})));
  assert.throws(()=>reserve(untouched,parent(untouched),t,'1',MIXED),/NOT_READY/);
});
test('a lost connection in the complementary pass gives unreached sites back and stays recoverable',()=>{
  let {s,last,asked}=lot(failed(210),t,undefined,20);
  assert.equal(s.stop,halt);assert.deepEqual(s.queue,asked.slice(20,25));assert.equal(s.reports.length,185);
  assert(s.reports.every(r=>r.attempts===1));
  for(let i=0;i<RECOVERY.limit;i++){
    const at=last.finishedAt+RECOVERY.cooldownsMs[i];s=recover(s,parent(s),at,last);
    assert.deepEqual(s.recovery.probe,i===1?null:s.queue);assert(i===1||s.queue.length===5);({s,last}=lot(s,at,undefined,0));
  }
  assert.equal(closing(s,last.finishedAt+1),'transport_recovery_exhausted');
});
test('an earlier plan keeps its old outcome; the new one never abandons a site because it has more pages',()=>{
  const run=(plan,s,answer)=>{const c=reserve(s,parent(s),t,'r',plan),q=c.claim.request,asked=[...q.group,...q.paged],pending=asked.filter(id=>answer[id]).map(id=>({id,reason:answer[id]})),no=new Set(pending.map(x=>x.id));
    const verified=asked.filter(id=>!no.has(id)).map(id=>({id,observedAt:iso(t+1),detail:{chargingLocationPk:id,evses:{pageInfo:{hasNextPage:false},edges:[]}}}));
    return verify(c,parent(c),'r',{checkpoint:{scope:'provider_details_before_irve',verified,pending,halt:null,resumeNotBeforeUtc:null},
      proof:{publication:false,requested:asked.length,verified:verified.length,pending:pending.length,halt:null,resumeNotBeforeUtc:null,realCalls:1,attempts:[{status:200}]}},t+10);};
  const more='evse_pages_remaining',small=initializeFixture({...args,selected:args.selected.slice(0,201)}),twice={...failed(1),reports:[report('1000',2)],attempts:{1000:2}};
  const old=run(COMPLEMENT,twice,{1000:more});assert.deepEqual([old.queue,old.reports[0].attempts],[[],3]);assert(!('long' in old));
  let s=run(LARGE,twice,{1000:more});assert.deepEqual([s.queue,s.retry,s.attempts[1000],s.reports],[['1000'],['1000'],2,[]]);
  assert.deepEqual(next(s,t+20,LARGE).request,{paged:['1000'],group:[],whole:true});
  s=run(LARGE,s,{1000:'provider_page_unverified'});assert.deepEqual([s.queue,s.reports[0].attempts,next(s,t+20,LARGE).kind],[[],3,'review']); // no endless round
  // A site over five pages waits for the end, beside the others it is never asked again.
  s=run(LARGE,small,{1000:more});assert.deepEqual(next(s,t+20,LARGE).request,{paged:['1000'],group:['1200']});
  const over=run(LARGE,s,{1000:'page_budget',1200:more});assert.deepEqual([over.long,over.queue,over.reports],[['1000'],['1000','1200'],[]]);
  assert.deepEqual(next(over,t+20,LARGE).request,{paged:['1200','1000'],group:[],whole:true});assert.equal(closing(over,t+20),null);
  const before=run(COMPLEMENT,run(COMPLEMENT,small,{1000:more}),{1000:'page_budget'});assert.deepEqual(before.reports.map(r=>[r.id,r.reason]),[['1000','page_budget']]);
  const end=run(LARGE,over,{});assert.deepEqual([end.queue,end.long,next(end,t+20,LARGE).kind],[[],[],'terminal']);
});
test('a full map tile is asked again in four until nothing is cut',async()=>{
  const all=Array.from({length:FULL+700},(_,i)=>i),asked=[],cap=FULL+500;
  // Sites spread over the sixteen sub-tiles two levels below.
  const read=async t=>{asked.push(t.z);const n=2**(t.z-9),ids=all.filter(i=>(i%4)>>(2-(t.z-9))===t.x%n||t.z===9).slice(0,cap).map(String);return {status:200,tile:{...t,ids,pointFeatures:ids.map(x=>[x,48,2]),positionConflictCount:0}}};
  const r=await wholeTile(read,{z:9,x:0,y:0,region:'r'});
  assert.deepEqual([r.tile.z,r.tile.region,r.tile.ids.length,r.tile.pointFeatures.length,asked],[9,'r',all.length,all.length,[9,10,10,10,10]]);
  asked.length=0;assert.equal((await wholeTile(async t=>{asked.push(t.z);return {status:200,tile:{...t,ids:['1'],pointFeatures:[['1',48,2]]}}},{z:9,x:0,y:0})).tile.ids.length,1);assert.deepEqual(asked,[9]);
  assert.equal((await wholeTile(async t=>t.z===9?read(t):{status:403},{z:9,x:0,y:0})).status,403);
});
test('a generation closes only without work, refusal or fresh reservation',()=>{
  const s=failed(1),c=reserve(s,parent(s),t,'1',COMPLEMENT),fresh={...args,generation:'fr-national-fixture-20261228',inventoryPin:hex(4)};
  assert.equal(closing(s,t),null);assert.throws(()=>renew(s,parent(s),t,fresh),/TERMINAL_REQUIRED/);
  assert.equal(closing(c,t+hour),null);assert.equal(closing(c,t+6*hour),'abandoned_reservation');
  assert.equal(closing({...s,stop:'access'},t),null);
  const done=lot(s,t).s;assert.equal(closing(done,t+20),'terminal');
  const n=renew(done,parent(done),t+20,fresh);assert.equal(n.queue.length,450);assert.equal(n.reports.length,0);assert.equal(n.previous,parent(done));
  assert.throws(()=>renew({...done,due:t+hour},parent({...done,due:t+hour}),t+20,fresh),/TERMINAL_REQUIRED/);
});
test('one generation per admitted Monday and Thursday; the derived manifest changes nothing but its pins',()=>{
  const at=x=>slotGeneration(renewal,Date.parse(x));
  assert.deepEqual(['2026-12-27T23:59:00Z','2026-12-28T00:00:00Z','2026-12-30T23:00:00Z','2026-12-31T00:01:00Z','2027-01-03T12:00:00Z'].map(at),
    [null,'fr-live-national-20261228-01','fr-live-national-20261228-01','fr-live-national-20261231-01','fr-live-national-20261231-01']);
  assert.equal(slotGeneration({...renewal,approved:false},t),null);assert.equal(slotGeneration({...renewal,weekdays:[0,1,2]},t),null);assert.equal(slotGeneration(undefined,t),null);
  const manifest={generation:'fr-live-national-20261222-01',approved:true,profileProof:hex(6),codeHashes:{a:hex(7)},geometryPin:hex(2),inventoryPin:hex(1),selectionPin:hex(8),bootstrap:{kind:'pilot'},previous:{},renewal};
  const s={generation:'fr-live-national-20261228-01',inventoryPin:hex(4),selected:['1','2']},m=manifestFor(manifest,s);
  assert.equal(manifestFor(manifest,{generation:manifest.generation}),manifest);
  assert.deepEqual(m,{generation:s.generation,approved:true,profileProof:hex(6),codeHashes:{a:hex(7)},geometryPin:hex(2),inventoryPin:hex(4),selectionPin:digest(['1','2']),bootstrap:{kind:'renewal'}});
  for(const generation of ['fr-live-national-20261229-01','fr-live-national-20261228-02','fr-live-national-20261224-01','fr-live-national-20261228'])assert.throws(()=>manifestFor(manifest,{...s,generation}),/NO_REVIEWED_RENEWAL/);
  assert.throws(()=>manifestFor(manifest,{...s,selected:['1']}),/RENEWAL_SCOPE/);assert.throws(()=>manifestFor({...manifest,renewal:undefined},s),/NO_REVIEWED_RENEWAL/);
});
test('inventory attempts are bounded and obey refusals and pauses',()=>{
  const a=(status,more={})=>({startedAt:t,status,due:0,halt:null,...more});
  assert.equal(inventoryDecision([],t).kind,'collect');
  assert.deepEqual(inventoryDecision([a('stopped',{due:t+5*hour})],t+hour),{kind:'wait',until:t+5*hour});
  assert.equal(inventoryDecision([a('stopped')],t+hour).kind,'collect');assert.equal(inventoryDecision([a('in-flight')],t+5*hour).kind,'wait');
  assert.equal(inventoryDecision([a('stopped',{halt:'provider_access'})],t+99*hour).reason,'access');
  assert.equal(inventoryDecision([a('stopped'),a('stopped'),a('stopped')],t+99*hour).reason,'inventory_attempts');
});
test('the watch starts France at its turn on any day, resumes a broken relay and never doubles a run',()=>{
  const generation='fr-live-national-20261222-01',base={renewal,generation,now:t,active:false,startedAt:t-99*hour,other:{kind:'start',country:'CH',since:t-hour}},state=failed(1),done=lot(state,t-hour).s;
  assert.equal(decide({...base,active:true}).kind,'busy');
  assert.deepEqual(decide({...base,state:done}),{kind:'start',generation:'fr-live-national-20261228-01',prior:generation,closed:'terminal'});
  assert.deepEqual(decide({...base,state}),{kind:'collect',generation,work:'complement'}); // the pass ends before the next generation
  for(const other of [{kind:'start',country:'LU',since:0},{kind:'continue',country:'CH'},{kind:'hold'}])assert.equal(decide({...base,other,state:done}).kind,'queued'); // others first
  assert.equal(decide({...base,state:done,now:Date.parse('2027-01-06T15:00:00Z')}).generation,'fr-live-national-20270104-01'); // a Wednesday
  assert.equal(decide({...base,state:done,attempts:[{startedAt:t,status:'stopped',halt:'provider_access'}]}).kind,'hold');
  assert.equal(decide({...base,state:done,generation:'fr-live-national-20261228-01'}).kind,'terminal');
  assert.deepEqual(decide({...base,state:{...state,stop:'access'}}),{kind:'hold',generation,reason:'access',waiting:'fr-live-national-20261228-01'});
});
test('the consumer derives the same pins and only trusts an official start',()=>{
  const root={generation:'fr-live-national-20261222-01',geometryPin:hex(2),renewal},config={approved:true,generation:root.generation,manifestPin:digest(root),geometryPin:hex(2),workflowHead:sha(5),epochs:[{lastSequence:1}]};
  const s={generation:'fr-live-national-20261228-01',geometryPin:hex(2),inventoryPin:hex(4),selected:['1','2']},first={kind:'reviewed-init',bootstrap:'renewal',inventory:{commit:sha(6),sha256:hex(4)},initialState:s};
  const a=admissionFor(config,root,first);
  assert.deepEqual([a.generation,a.manifestPin,a.inventoryCommit,a.epochs,a.workflowHead,a.renewal],[s.generation,digest(manifestFor(root,s)),sha(6),undefined,sha(5),true]);
  assert.equal(admissionFor(config,root,{initialState:{generation:root.generation}}),config);
  for(const x of [{bootstrap:'pilot'},{inventory:{commit:sha(6),sha256:hex(9)}},{initialState:{...s,geometryPin:hex(9)}},{initialState:{...s,generation:'fr-live-national-20261229-01'}}])assert.throws(()=>admissionFor(config,root,{...first,...x}));
  assert.throws(()=>admissionFor(config,{...root,extra:1},first),/NATIONAL_MANIFEST/);
  // After a reviewed change, the generations read before it keep their own manifest and revision.
  const fresh={...root,codeHashes:{a:hex(9)}},later={...config,manifestPin:digest(fresh),workflowHead:sha(8),past:[{through:s.generation,manifestPin:digest(root),manifest:root,workflowHead:sha(5)}]};
  assert.deepEqual([admissionFor(later,fresh,first).manifestPin,admissionFor(later,fresh,first).workflowHead,admissionFor(later,fresh,first).past],[a.manifestPin,sha(5),undefined]);
  const after=admissionFor(later,fresh,{...first,initialState:{...s,generation:'fr-live-national-20261231-01'}});
  assert.deepEqual([after.manifestPin,after.workflowHead],[digest(manifestFor(fresh,{...s,generation:'fr-live-national-20261231-01'})),sha(8)]);
  assert.throws(()=>admissionFor({...later,past:[{...later.past[0],manifest:fresh}]},fresh,first),/NATIONAL_PAST/);
  const run={id:7,repository:{id:1339783323},head_repository:{id:1339783323},workflow_id:9,path:'.github/workflows/ev-fr-national-v2-inactive.yml',head_branch:'qualify/ev-fr-national-v2',head_sha:sha(5),event:'workflow_dispatch',run_attempt:1,actor:{id:41898282},triggering_actor:{id:41898282}};
  const jobs={jobs:[{name:'prepare',run_id:7,head_sha:sha(5),run_attempt:1,status:'completed',conclusion:'success'}]},want={id:'7',workflowId:9,workflowHead:sha(5)};
  officialStart(run,jobs,want);
  for(const x of [{head_sha:sha(1)},{event:'push'},{actor:{id:3}},{run_attempt:2}])assert.throws(()=>officialStart({...run,...x},jobs,want));
  assert.throws(()=>officialStart(run,{jobs:[{...jobs.jobs[0],conclusion:'failure'}]},want),/NATIONAL_START_PROOF/);
  const view=(generation,rows)=>({generation,fixture:false,publication:false,state:{selected:['1','2','3']},verified:rows.map(([id,origin])=>({id,origin}))});
  const both=withPrior(view('fr-live-national-20261228-01',[['1','native-v2']]),view('fr-live-national-20261222-01',[['1','native-v2'],['2','native-v2'],['3','inherited-v1'],['4','native-v2']]));
  assert.deepEqual(both.verified,[{id:'1',origin:'native-v2'},{id:'2',origin:'prior-v2'},{id:'3',origin:'inherited-v1'}]);
});
test('a real 568-tile inventory survives lost answers, keeps its outcome and stops at a refusal',{skip:!process.env.NATIONAL_NATIVE_TEST},async()=>{
  const dir=mkdtempSync(join(tmpdir(),'ev-national-inventory-')),prior=process.env.GIT_ALLOW_PROTOCOL;process.env.GIT_ALLOW_PROTOCOL='file';
  try{
    execFileSync('git',['init','--bare','-q',dir]);const url=pathToFileURL(dir).href,source=resolve('historical');
    let calls=0,n=0;const tile=t=>{const id=String(5000+n++);return {status:200,tile:{...t,ids:[id],pointFeatures:[[id,48,2]],positionConflictCount:0}}};
    const reply=fail=>async()=>({tileReply:async t=>{calls++;const status=fail(calls);return status!==undefined?{status}:tile(t)}}),select=()=>['5000','5001'];
    const read=(ref,p)=>JSON.parse(execFileSync('git',['-C',dir,'show',ref+':'+p],{encoding:'utf8',maxBuffer:3e7})),at=g=>'refs/heads/review/ev-fr-national-fixture-inventory-'+g;
    const good='fr-national-fixture-20261224-01';
    const args={generation:good,url,source,select,open:reply(c=>c===3||c===4?0:c===9?502:undefined)};
    const one=await inventoryFixture(args);
    assert.equal(calls,571);assert.deepEqual(one.selected,['5000','5001']);assert.equal(execFileSync('git',['-C',dir,'rev-parse',at(good)],{encoding:'utf8'}).trim(),one.commit);
    assert.deepEqual(read(at(good),'attempts.json').map(a=>[a.status,a.verifiedTiles]),[['verified',568]]);assert.equal(read(at(good),'lot-000000/raw.json').inventory.allIds.length,568);
    calls=0;assert.deepEqual(await inventoryFixture(args),one);assert.equal(calls,0); // already issued: nothing is asked again
    const refused='fr-national-fixture-20261221-01';calls=0;
    await assert.rejects(inventoryFixture({...args,generation:refused,open:reply(c=>c===4?403:undefined)}),/INVENTORY_STOPPED/);assert.equal(calls,4);
    await assert.rejects(inventoryFixture({...args,generation:refused}),/INVENTORY_NOT_READY/);assert.equal(calls,4);
    assert.equal(read(at(refused),'attempts.json')[0].halt,'provider_access');
  }finally{if(prior===undefined)delete process.env.GIT_ALLOW_PROTOCOL;else process.env.GIT_ALLOW_PROTOCOL=prior;rmSync(dir,{recursive:true,force:true})}
});
test('the consumer reads a renewed generation end to end from its journal, and refuses a foreign start',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'ev-national-renewed-')),put=(root,p,v)=>{const f=join(root,p);mkdirSync(join(f,'..'),{recursive:true});writeFileSync(f,typeof v==='string'?v:JSON.stringify(v)+'\n')};
  const hash=x=>createHash('sha256').update(x).digest('hex'),SOURCE='b9a620d2510b77088d507e34518e44027da2397a';
  const repo=root=>{const git=(...a)=>execFileSync('git',['-C',root,...a],{encoding:'utf8'}).trim();git('init','-q');git('add','-A');git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-qm','x');return git('rev-parse','HEAD')};
  try{
    const [issuer,journal,inventory]=['issuer','journal','inventory'].map(x=>{mkdirSync(join(dir,x));return join(dir,x)}),ids=args.selected.slice(0,3);
    const raw=JSON.stringify({inventory:{scope:'provider_inventory_before_irve',tileCount:568,allIds:ids,tiles:Object.fromEntries(Array.from({length:568},(_,i)=>['9/0/'+i,{ids:i?[]:ids,pointFeatures:i?[]:ids.map(x=>[x,48,2])}]))},
      proof:{status:'tiles_verified',halt:null,failed:[],expectedTiles:568,verifiedTiles:568}});
    put(inventory,'lot-000000/raw.json',raw);const inventoryCommit=repo(inventory);
    const pins={profileProof:hex(6),profileTransport:hex(7)},manifest={generation:'fr-live-national-20261222-01',approved:true,geometryPin:hex(2),inventoryPin:hex(1),selectionPin:hex(8),bootstrap:{kind:'pilot'},renewal,...pins};
    const config={schema:'tcc/ev-fr-national-source-admission/v2',source:SOURCE,approved:true,generation:manifest.generation,manifestPin:digest(manifest),geometryPin:hex(2),inventoryPin:hex(1),selectionPin:hex(8),workflowHead:sha(5),reviewCommit:sha(4),workflowId:9,inventoryCommit:sha(1),epochs:[],...pins};
    put(issuer,'config/ev-fr-national-v2-admission.json',manifest);put(issuer,'config/ev-fr-national-tcc-admission-v2.json',config);
    const prior=lot(initializeFixture({...args,selected:ids}),t-hour).s;
    let state=renew(prior,parent(prior),t,{generation:'fr-live-national-20261228-01',selected:ids,geometryPin:hex(2),inventoryPin:hash(raw)});
    const authority={schema:'fr-national-collector-authority/v2',generation:state.generation,source:SOURCE,manifestPin:digest(manifestFor(manifest,state)),geometryPin:hex(2),inventoryPin:state.inventoryPin,selectionPin:digest(state.selected),workflowHead:sha(5),reviewCommit:sha(4),...pins};
    const events=[{kind:'reviewed-init',run:'7',bootstrap:'renewal',inventory:{commit:inventoryCommit,path:'lot-000000/raw.json',sha256:state.inventoryPin},authority,initialState:state},{kind:'reservation',run:'8',plan:COMPLEMENT,startedAt:t+100}];
    const done=lot(state,t+100),result=done.last.result;
    events.push({kind:'verified',fixture:false,run:'8',authority,result,finishedAt:t+110,quotaUntil:0,retryAfterUntil:0});
    state=step(step(state,events[1]),events[2]);
    events.forEach((e,i)=>put(journal,'events/'+String(i).padStart(8,'0')+'.json',e));
    put(journal,'state.json',state);put(journal,'head.json',{generation:state.generation,event:'verified',sequence:2,statePin:parent(state),eventFile:'events/00000002.json',eventPin:hash(JSON.stringify(events[2])+'\n')});
    const commit=repo(journal),admission=loadAdmission({issuerRoot:issuer,journalRoot:journal});
    const base=id=>({id:Number(id),repository:{id:1339783323},head_repository:{id:1339783323},workflow_id:9,path:'.github/workflows/ev-fr-national-v2-inactive.yml',head_branch:'qualify/ev-fr-national-v2',head_sha:sha(5),event:'workflow_dispatch',run_attempt:1,status:'completed',conclusion:'success',actor:{id:41898282,login:'github-actions[bot]'},triggering_actor:{id:41898282}});
    const jobs=id=>({jobs:[{name:'prepare',run_id:Number(id),head_sha:sha(5),run_attempt:1,status:'completed',conclusion:'success'}]});
    const input={root:journal,commit,inventoryRoot:inventory,inventoryCommit:admission.inventoryCommit,admission,fetchOfficialRun:base,fetchOfficialJobs:jobs,now:t+200};
    const view=await inspectNational(input);
    assert.deepEqual([view.generation,view.entries.length,view.entries[0].eligible,view.verified.length,view.inventoryCommit],['fr-live-national-20261228-01',1,true,3,inventoryCommit]);
    assert.deepEqual([...qualificationInput(view,1).targetIds].sort(),ids);
    await assert.rejects(inspectNational({...input,fetchOfficialRun:id=>({...base(id),...(id==='7'?{head_sha:sha(9)}:{})})}),/NATIONAL_RUN_ORIGIN/);
    await assert.rejects(inspectNational({...input,admission:{...admission,renewal:undefined}}),/NATIONAL_RENEWAL_SCOPE/);
  }finally{rmSync(dir,{recursive:true,force:true})}
});

// Inactive reviewed adapter. Uses only existing historical collector API and guarded openProfile.
// No CLI or workflow in this draft can make a provider request without an admitted national profile.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync,writeFileSync,mkdtempSync,mkdirSync,rmSync,existsSync,readdirSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {SOURCE} from './ev_fr_after.mjs';
import {business} from './ev_fr_diagnostics.mjs';
import {tail,wholeTile} from './ev_large_sites.mjs';
import {openProfile,supplierGate} from './ev_fr_access.mjs';
import {parent,digest,next as plan,reserve,recover,step,verify,renew,closing,manifestFor,slotGeneration,initializeFromPilot,LARGE} from './ev_fr_national_v2.mjs';
const next=(state,now)=>plan(state,now,LARGE);
const repo='yass3705/tesla-charge-companion-data-lab',remote='https://github.com/'+repo+'.git';
const generationPattern=/^fr-live-national-[a-z0-9-]{8,40}$/;
// Dispatch and start-up add about 143 s: this restores the 266 s median observed between lots 1 and 333.
const MIN_LOT_GAP_MS=120000;
const sha=x=>typeof x==='string'&&/^[a-f0-9]{40}$/.test(x);
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const git=(cwd,...args)=>execFileSync('git',['-C',cwd,...args],{encoding:'utf8',stdio:['ignore','pipe','pipe'],maxBuffer:30000000}).trim();
const gitBytes=(cwd,...args)=>execFileSync('git',['-C',cwd,...args],{stdio:['ignore','pipe','pipe'],maxBuffer:30000000});
const hashBytes=x=>createHash('sha256').update(x).digest('hex');
const storePath=g=>'refs/heads/ev-fr-national-v2/'+g;
const fixturePattern=/^fr-national-fixture-[a-z0-9-]{8,40}$/;
const inventoryRef=g=>'refs/heads/ev-fr-national-v2-inventory/'+g;
const refFor=(g,fixture)=>fixture?'refs/heads/review/ev-fr-national-fixture-'+g.slice('fr-national-fixture-'.length):storePath(g);
const read=(cwd,p)=>JSON.parse(readFileSync(join(cwd,p)));
function checkRemote(url,gen,fixture){
  assert(fixture?process.env.GIT_ALLOW_PROTOCOL==='file'&&url.startsWith('file:///')&&fixturePattern.test(gen):url===remote&&generationPattern.test(gen),'NATIONAL_REMOTE_SCOPE');
}
export function admitProvider({manifest,profile,state,codeHashes,branchHead,workflowHead,now}){
  assert(manifest?.schema==='fr-national-admission/v2'&&manifest.approved===true&&manifest.repository===repo,'NO_REVIEWED_NATIONAL_ADMISSION');
  assert(generationPattern.test(state.generation)&&manifest.generation===state.generation&&profile.kind==='provider'&&profile.approved===true&&profile.coversAutomatedCollection===true&&profile.redactionReviewed===true&&(profile.generation===state.generation||profile.renewals===true&&manifest.bootstrap?.kind==='renewal'),'NATIONAL_PROFILE_SCOPE');
  assert(profile.country==='FR'&&profile.scope.includes('inventory')&&profile.scope.includes('details')&&profile.scope.includes('tariffs')&&profile.source===SOURCE&&profile.id===manifest.profileId&&hex(profile.proof)&&hex(profile.transport)&&profile.proof===manifest.profileProof&&profile.transport===manifest.profileTransport,'NATIONAL_ACCESS_PROOF');
  assert(manifest.geometryPin===state.geometryPin&&manifest.inventoryPin===state.inventoryPin&&manifest.selectionPin===digest(state.selected),'NATIONAL_GEOMETRY_SCOPE');
  assert(sha(branchHead)&&branchHead===workflowHead&&manifest.source===SOURCE&&hex(manifest.workflowHash)&&sha(manifest.reviewCommit));
  const required=['adapter','reducer','access','after','diagnostics','registry','historical','workflow','selection','large'];
  assert(required.every(k=>hex(manifest.codeHashes?.[k])&&manifest.codeHashes[k]===codeHashes[k])&&manifest.workflowHash===codeHashes.workflow,'NATIONAL_CODE_VERSION');
  assert(Date.parse(profile.validFrom)<=now&&now<Date.parse(profile.expires),'EXPIRED_PROFILE');
}
function tip(cwd,url,ref){
  const line=git(cwd,'ls-remote','--refs',url,ref);
  return line?line.split(/\s+/)[0]:'';
}
function checkout(cwd,url,ref,expect){
  assert(tip(cwd,url,ref)===expect,'STALE_HANDOFF');
  git(cwd,'init','-q');
  if(expect){
    git(cwd,'fetch','-q','--depth=1',url,ref);assert(git(cwd,'rev-parse','FETCH_HEAD')===expect);
    git(cwd,'checkout','--detach','-q',expect);
    const state=read(cwd,'state.json'),head=read(cwd,'head.json');
    assert(head.statePin===parent(state)&&head.event===state.stage&&head.generation===state.generation,'NATIONAL_JOURNAL_CORRUPT');
    let replay,prior=null;
    const events=readdirSync(join(cwd,'events')).sort();assert(events.length===head.sequence+1,'NATIONAL_JOURNAL_GAP');
    for(const [seq,file] of events.entries()){
      assert(file===String(seq).padStart(8,'0')+'.json','NATIONAL_JOURNAL_GAP');
      const raw=readFileSync(join(cwd,'events/'+file)),event=JSON.parse(raw);
      if(seq===0){assert(['fixture-init','fixture-renewal','reviewed-init'].includes(event.kind)&&event.initialState);replay=event.initialState;parent(replay)}
      else replay=step(replay,event,prior);
      prior={bytes:raw,event};
    }
    assert(parent(replay)===parent(state),'NATIONAL_JOURNAL_REPLAY');
    if(head.eventFile){
      assert(head.eventFile==='events/'+String(head.sequence).padStart(8,'0')+'.json');
      const commitParent=git(cwd,'cat-file','-p',expect).split('\n').find(line=>line.startsWith('parent '))?.slice(7)??'';
      assert(commitParent===head.previous,'NATIONAL_JOURNAL_PARENT');
      const bytes=readFileSync(join(cwd,head.eventFile));assert(hashBytes(bytes)===head.eventPin,'NATIONAL_RAW_CORRUPT');
    }
    return {state,head};
  }
  return null;
}
function persist(cwd,url,ref,previous,state,event){
  assert(tip(cwd,url,ref)===previous,'STALE_HANDOFF');
  const current=existsSync(join(cwd,'head.json'))?read(cwd,'head.json'):null;
  const old=existsSync(join(cwd,'state.json'))?read(cwd,'state.json'):null;
  const seq=(current?.sequence??-1)+1;
  const eventFile='events/'+String(seq).padStart(8,'0')+'.json';
  mkdirSync(join(cwd,'events'),{recursive:true,mode:0o700});
  const bytes=JSON.stringify(seq===0?{...event,initialState:state}:event)+'\n';writeFileSync(join(cwd,eventFile),bytes,{flag:'wx',mode:0o600});
  writeFileSync(join(cwd,'state.json'),JSON.stringify(state)+'\n',{mode:0o600});
  const head={generation:state.generation,event:state.stage,sequence:seq,previous,previousStatePin:old?parent(old):null,statePin:parent(state),eventFile,eventPin:hashBytes(bytes)};
  writeFileSync(join(cwd,'head.json'),JSON.stringify(head)+'\n',{mode:0o600});
  git(cwd,'add','state.json','head.json',eventFile);
  git(cwd,'-c','user.name=Data Lab','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com','commit','-qm','FR national '+state.stage+' '+seq);
  const commit=git(cwd,'rev-parse','HEAD');
  git(cwd,'push','-q','--atomic','--force-with-lease='+ref+':'+previous,url,'HEAD:'+ref);
  assert(tip(cwd,url,ref)===commit,'NATIONAL_READBACK_FAILED');
  return commit;
}
const temporary=async fn=>{const cwd=mkdtempSync(join(tmpdir(),'ev-national-v2-'));try{return await fn(cwd)}finally{rmSync(cwd,{recursive:true,force:true})}};
// Fixture-only initialization; operational initialization must first be admitted by reviewed national inventory issuer.
export async function initializeNativeFixture(url,state){
  checkRemote(url,state.generation,true);
  return temporary(async cwd=>{
    const ref=refFor(state.generation,true);checkout(cwd,url,ref,'');
    return persist(cwd,url,ref,'',state,{kind:'fixture-init',providerCalls:0,published:false});
  });
}
// The same result contract as a mixed lot: only the number of pages read for one site is different.
async function largeSites(collectMixed,read,paged,clock,wait){
  const {checkpoint:c,proof:p}=await tail(collectMixed,read,paged,60,clock,wait);
  return {checkpoint:{version:1,scope:'provider_details_before_irve',...c},
    proof:{requested:paged.length,verified:c.verified.length,pending:c.pending.length,halt:c.halt,resumeNotBeforeUtc:c.resumeNotBeforeUtc,...p}};
}
async function historical(source,request,opener,fixture,clock){
  assert(git(source,'rev-parse','HEAD')===SOURCE&&!git(source,'status','--porcelain'),'HISTORICAL_SOURCE_CHANGED');
  const {collectMixed}=await import(pathToFileURL(join(source,'scripts/ev_provider_mixed_segment.mjs')).href);
  const {detailReply}=await opener();
  let until=0,stopped=false,offset=0;const observed=[],transport=[];let calls=0;
  const wait=fixture?async()=>{}:undefined;
  const read=async(...args)=>{
    assert(!stopped&&clock()>=until,'PROVIDER_HOLD');
    const vars=args[1],targets=vars.pk?[vars.pk]:request.group.slice(offset,offset+5);if(!vars.pk)offset+=5;
    const response=await detailReply(...args,targets),now=clock();calls++;
    // Typed, sanitized and durable. An unclassified failure stays network_unverified; nothing here permits a retry.
    if(response.status===0)transport.push({call:calls,ms:response.ms??null,kind:response.transportKind??'unclassified',phase:response.transportPhase??null,code:response.transportCode??null,sites:targets});
    const h=response.retryAfter??response.responseHeaders?.retryAfter;
    if(h!=null){const u=/^\d+$/.test(String(h))?now+Number(h)*1000:Date.parse(h);assert(Number.isSafeInteger(u)&&u>=0);until=Math.max(until,u)}
    if(response.quotaUntil!=null){assert(Number.isSafeInteger(response.quotaUntil)&&response.quotaUntil>=0);until=Math.max(until,response.quotaUntil)}
    if(response.status===429)until=Math.max(until,now+900000);
    if([401,403].includes(response.status))stopped=true;
    const data=business(response.json?.data??{});
    observed.push({sequence:observed.length+1,sites:Object.values(data).filter(Boolean)});
    return {...response,json:{data,errors:response.json?.errors?.map(e=>({path:e.path?.slice(0,1)}))}};
  };
  const result=request.whole?await largeSites(collectMixed,read,request.paged,clock,wait):await collectMixed(request.paged,request.group,read,wait,clock);
  const complete=new Set(result.checkpoint.verified.map(x=>x.id));
  for(const row of result.checkpoint.verified)if(request.paged.includes(row.id)){
    const site=observed.flatMap(x=>x.sites).find(x=>String(x.chargingLocationPk)===row.id);if(site)row.detail={...site,...row.detail};
  }
  const incomplete=observed.map(x=>({...x,sites:x.sites.filter(site=>!complete.has(String(site.chargingLocationPk)))})).filter(x=>x.sites.length);
  return {result,incomplete,until,transport};
}
async function execute({url,generation,expected,run,fixture,source,opener,authorize,clock=Date.now}){
  checkRemote(url,generation,fixture);assert(sha(expected));
  return temporary(async cwd=>{
    const ref=refFor(generation,fixture),before=checkout(cwd,url,ref,expected);
    assert(before.state.generation===generation);
    await authorize(before.state); // MUST precede any reservation or opener.
    let action=next(before.state,clock()),base=before.state,baseCommit=expected;
    if(action.kind==='recover'){
      // The recovery is its own CAS-reserved append-only event, bound to the raw evidence it reviewed, before any call.
      const bytes=readFileSync(join(cwd,before.head.eventFile)),last=JSON.parse(bytes),startedAt=clock();
      const cause=last.transport?.at(-1)?.kind??'undetermined';
      const recovered=recover(base,parent(base),startedAt,last);
      const authority=await authorize(recovered);
      baseCommit=persist(cwd,url,ref,expected,recovered,{kind:'recovery',fixture,run,startedAt,evidenceSequence:before.head.sequence,evidencePin:hashBytes(bytes),cause,probe:recovered.recovery.probe,...(fixture?{}:{authority}),providerCalls:0,published:false});
      base=recovered;action=next(base,clock());
    }
    if(action.kind!=='collect')return {action,tip:baseCommit};
    const claimed=reserve(base,parent(base),clock(),run,LARGE);
    const claimCommit=persist(cwd,url,ref,baseCommit,claimed,{kind:'reservation',run,plan:LARGE,startedAt:claimed.claim.startedAt,providerCalls:0});
    // Any failure leaves the claim durable. Do not retry blindly.
    const admitted=await authorize(claimed);assert(tip(cwd,url,ref)===claimCommit);
    const {result,incomplete,until,transport}=await historical(source,claimed.claim.request,opener,fixture,clock);
    const finishedAt=clock();const state=verify(claimed,parent(claimed),run,result,finishedAt,until,until);
    const commit=persist(cwd,url,ref,claimCommit,state,{kind:'verified',fixture,run,...(fixture?{}:{authority:admitted}),result,incomplete,transport,finishedAt,quotaUntil:until,retryAfterUntil:until,published:false});
    // Reload independent Git tip and receipt before emitting next instruction.
    return temporary(async checked=>{
      const verified=checkout(checked,url,ref,commit);assert(parent(verified.state)===parent(state));
      return {action:next(verified.state,clock()),tip:commit,verified:state.done.length,remaining:state.queue.length,reports:state.reports.length};
    });
  });
}
// One inventory per generation, on its own branch: every attempt is reserved before the first call and its outcome kept.
// A refusal ends the attempts, a supplier pause is waited out, and a generation never spends more than three.
export const INVENTORY_TRIES=3;
export function inventoryDecision(attempts,now){
  if(attempts.some(a=>a.halt==='provider_access'))return {kind:'hold',reason:'access'};
  const last=attempts.at(-1);
  if(attempts.length>=INVENTORY_TRIES)return {kind:'hold',reason:'inventory_attempts'};
  const until=last?Math.max(last.due??0,last.startedAt+(last.status==='in-flight'?6:1)*3600000):0;
  return now<until?{kind:'wait',until}:{kind:'collect'};
}
async function issueInventory({generation,url=remote,fixture=false,source,authorize,open,wait,pause=ms=>new Promise(r=>setTimeout(r,ms)),select,clock=Date.now}){
  checkRemote(url,generation,fixture);
  return temporary(async cwd=>{
    const ref=fixture?'refs/heads/review/ev-fr-national-fixture-inventory-'+generation:inventoryRef(generation),before=tip(cwd,url,ref);
    git(cwd,'init','-q');
    if(before){git(cwd,'fetch','-q','--depth=1',url,ref);assert(git(cwd,'rev-parse','FETCH_HEAD')===before);git(cwd,'checkout','--detach','-q',before)}
    const raw=join(cwd,'lot-000000/raw.json'),file=join(cwd,'attempts.json');
    let attempts=existsSync(file)?read(cwd,'attempts.json'):[],at=before;
    const save=message=>{
      writeFileSync(file,JSON.stringify(attempts)+'\n');git(cwd,'add','-A');
      git(cwd,'-c','user.name=Data Lab','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com','commit','-qm',message);
      const commit=git(cwd,'rev-parse','HEAD');git(cwd,'push','-q','--force-with-lease='+ref+':'+at,url,'HEAD:'+ref);
      assert(tip(cwd,url,ref)===commit,'NATIONAL_READBACK_FAILED');at=commit;
    };
    if(!existsSync(raw)){
      assert(inventoryDecision(attempts,clock()).kind==='collect','INVENTORY_NOT_READY');
      assert(git(source,'rev-parse','HEAD')===SOURCE&&!git(source,'status','--porcelain'),'HISTORICAL_SOURCE_CHANGED');
      const {tiles,collect}=await import(pathToFileURL(join(source,'scripts/ev_provider_inventory.mjs')).href);
      attempts.push({startedAt:clock(),status:'in-flight'});save('FR national inventory reserved');
      authorize();
      const {tileReply}=await open(),out=mkdtempSync(join(tmpdir(),'ev-inventory-'));
      try{
        let until=0,refused=false,spare=100;
        const ask=async t=>{
          assert(!refused&&clock()>=until,'PROVIDER_HOLD');
          const reply=await tileReply(t),now=clock(),h=reply.retryAfter??reply.responseHeaders?.retryAfter;
          if(h!=null){const u=/^\d+$/.test(String(h))?now+Number(h)*1000:Date.parse(h);assert(Number.isSafeInteger(u));until=Math.max(until,u)}
          if(reply.quotaUntil!=null)until=Math.max(until,reply.quotaUntil);
          if(reply.status===429)until=Math.max(until,now+900000);
          if([401,403].includes(reply.status))refused=true;
          return {...reply,tile:business(reply.tile)};
        };
        // One lost answer must not cost the 567 others: two bounded, spaced repeats, never after a refusal or a pause.
        const proof=await collect(out,tiles,t=>wholeTile(async t=>{
          let reply=await ask(t);
          for(let i=0;i<2&&spare>0&&!refused&&clock()>=until&&(reply.status===0||reply.status>=500);i++){spare--;await pause(5000);reply=await ask(t)}
          return reply;
        },t),wait);
        const complete=proof.status==='tiles_verified'&&!proof.halt;
        Object.assign(attempts.at(-1),{status:complete?'verified':'stopped',halt:refused?'provider_access':proof.halt,due:Math.max(until,proof.resumeNotBeforeUtc?Date.parse(proof.resumeNotBeforeUtc):0),
          calls:proof.attempts,verifiedTiles:proof.verifiedTiles,failed:proof.failed,endedAt:proof.endedAt});
        if(complete){mkdirSync(join(cwd,'lot-000000'),{recursive:true});writeFileSync(raw,JSON.stringify({inventory:JSON.parse(readFileSync(join(out,'inventory-v2.json'))),proof,selection:'metropolitan-interior-v1'})+'\n')}
        save('FR national inventory '+attempts.at(-1).status);
        assert(complete,'INVENTORY_STOPPED');
      }finally{rmSync(out,{recursive:true,force:true})}
    }
    const bytes=readFileSync(raw),{inventory:v,proof:p}=JSON.parse(bytes);
    assert(v.scope==='provider_inventory_before_irve'&&v.version===2&&v.tileCount===568&&p.status==='tiles_verified'&&!p.halt&&p.failed.length===0&&p.verifiedTiles===568&&p.expectedTiles===568);
    assert(v.generatedAt===p.endedAt&&Date.parse(p.startedAt)>=Date.parse(generation.replace(/^.*-(\d{4})(\d\d)(\d\d)-\d\d$/,'$1-$2-$3'))&&new Set(v.allIds).size===v.allIds.length&&v.allIds.length===p.rawCandidateIds,'FRESH_INVENTORY_REQUIRED');
    const selected=select(raw);
    const offered=new Set(v.allIds);assert(selected.every(id=>offered.has(id)));
    return {commit:at,sha256:hashBytes(bytes),selected};
  });
}
export const inventoryFixture=args=>issueInventory({...args,fixture:true,authorize:()=>{},wait:async()=>{},pause:async()=>{}});
export async function executeFixture({url,generation,expected,run,source,clock=Date.now,opener=()=>openProfile('fixture','fixture')}){
  return execute({url,generation,expected,run,fixture:true,source,opener,authorize:()=>{},clock});
}

export async function renewNativeFixture(url,priorGeneration,priorTip,now,args){
  checkRemote(url,priorGeneration,true);checkRemote(url,args.generation,true);
  return temporary(async old=>{
    const snapshot=checkout(old,url,refFor(priorGeneration,true),priorTip);
    const fresh=renew(snapshot.state,parent(snapshot.state),now,args);
    return temporary(async cwd=>{
      const ref=refFor(args.generation,true),existing=tip(cwd,url,ref);
      if(existing){const observed=checkout(cwd,url,ref,existing);assert(parent(observed.state)===parent(fresh),'RENEWAL_CONFLICT');return existing}
      checkout(cwd,url,ref,'');
      assert(tip(old,url,refFor(priorGeneration,true))===priorTip,'STALE_HANDOFF');
      return persist(cwd,url,ref,'',fresh,{kind:'fixture-renewal',priorGeneration,priorTip,published:false,providerCalls:0});
    });
  });
}

// Provider adapter remains inaccessible from draft refs and requires separately reviewed admission.
// No operator-supplied URL, transport module, key or proof bypass.
async function executeProvider({generation,expected,run,profileId,source,mode='collect'}){
  assert(process.env.GITHUB_REPOSITORY===repo&&process.env.GITHUB_REPOSITORY_ID==='1339783323'&&
    process.env.GITHUB_REF==='refs/heads/qualify/ev-fr-national-v2'&&process.env.GITHUB_EVENT_NAME==='workflow_dispatch'&&
    ['yass3705','github-actions[bot]'].includes(process.env.GITHUB_ACTOR)&&process.env.GITHUB_TRIGGERING_ACTOR===process.env.GITHUB_ACTOR&&process.env.GITHUB_RUN_ATTEMPT==='1','NATIONAL_WORKFLOW_REFUSED');
  const cwd=process.cwd(),revision=git(cwd,'rev-parse','HEAD');
  const readAdmission=()=>{
    // A standard authorized review must supply this manifest in main; it is deliberately absent in this draft.
    const main=tip(cwd,remote,'refs/heads/main');assert(sha(main));
    git(cwd,'fetch','-q','--depth=1',remote,'refs/heads/main');
    assert(git(cwd,'rev-parse','FETCH_HEAD')===main);
    return {main,manifest:JSON.parse(git(cwd,'show',main+':config/ev-fr-national-v2-admission.json'))};
  };
  const authorize=state=>{
    const {main,manifest:reviewed}=readAdmission(),manifest=manifestFor(reviewed,state);
    const profile=supplierGate('provider',profileId);
    for(const commit of [manifest.reviewCommit,profile.reviewCommit]){
      assert(sha(commit));const ancestor=execFileSync('gh',['api','repos/'+repo+'/compare/'+commit+'...'+main+'?per_page=1','--jq','.merge_base_commit.sha'],{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
      assert(ancestor===commit,'UNREVIEWED_NATIONAL_COMMIT');
    }
    const branchHead=tip(cwd,remote,process.env.GITHUB_REF);
    const workflow=gitBytes(cwd,'show',process.env.GITHUB_SHA+':.github/workflows/ev-fr-national-v2-inactive.yml');
    const hashes={
      adapter:hashBytes(readFileSync(join(cwd,'scripts/ev_fr_national_entry.mjs'))),
      reducer:hashBytes(readFileSync(join(cwd,'scripts/ev_fr_national_v2.mjs'))),
      access:hashBytes(readFileSync(join(cwd,'scripts/ev_fr_access.mjs'))),
      after:hashBytes(readFileSync(join(cwd,'scripts/ev_fr_after.mjs'))),
      diagnostics:hashBytes(readFileSync(join(cwd,'scripts/ev_fr_diagnostics.mjs'))),
      registry:hashBytes(readFileSync(join(cwd,'scripts/ev_fr_profiles/registry.json'))),
      selection:hashBytes(readFileSync(join(cwd,'scripts/ev_fr_national_selection.py'))),
      large:hashBytes(readFileSync(join(cwd,'scripts/ev_large_sites.mjs'))),
      historical:hashBytes(SOURCE),workflow:hashBytes(workflow)};
    for(const [name,path] of [['adapter','scripts/ev_fr_national_entry.mjs'],['reducer','scripts/ev_fr_national_v2.mjs'],['access','scripts/ev_fr_access.mjs'],['after','scripts/ev_fr_after.mjs'],['diagnostics','scripts/ev_fr_diagnostics.mjs'],['registry','scripts/ev_fr_profiles/registry.json'],['selection','scripts/ev_fr_national_selection.py'],['large','scripts/ev_large_sites.mjs']])
      assert(hashBytes(gitBytes(cwd,'show',main+':'+path))===hashes[name],'UNREVIEWED_CODE');
    assert(git(cwd,'rev-parse','HEAD')===revision&&tip(cwd,remote,'refs/heads/main')===main);
    admitProvider({manifest,profile,state,codeHashes:hashes,branchHead,workflowHead:process.env.GITHUB_SHA,now:Date.now()});
    return {schema:'fr-national-collector-authority/v2',generation:state.generation,source:SOURCE,manifestPin:digest(manifest),geometryPin:state.geometryPin,inventoryPin:state.inventoryPin,selectionPin:digest(state.selected),workflowHead:branchHead,reviewCommit:manifest.reviewCommit,profileProof:profile.proof,profileTransport:profile.transport};
  };
  if(mode==='prepare'){
    checkRemote(remote,generation,false);assert(sha(expected));
    const {manifest}=readAdmission(),b=manifest.bootstrap;
    // Preparation never opens a supplier transport. Profile and geometry proof still required.
    assert(b&&b.parent===expected&&Array.isArray(b.selected)&&digest(b.selected)===manifest.selectionPin,'UNREVIEWED_NATIONAL_BOOTSTRAP');
    const profile=supplierGate('provider',profileId);
    assert(profile.generation===generation&&manifest.generation===generation,'NATIONAL_PROFILE_SCOPE');
    let fresh;
    if(b.kind==='pilot'){
      assert(expected==='ae60a5d9342c374d827f838575d59135eed1830b'&&hex(b.journalPin),'PILOT_LINEAGE');
      fresh=await temporary(async dir=>{
        git(dir,'init','-q');
        const ref='refs/heads/ev-fr-journal/fr-live-20261221-02';
        assert(tip(dir,remote,ref)===expected);git(dir,'fetch','-q','--depth=1',remote,ref);
        assert(git(dir,'rev-parse','FETCH_HEAD')===expected);git(dir,'checkout','--detach','-q',expected);
        return initializeFromPilot({root:dir,generation,selected:b.selected,geometryPin:manifest.geometryPin,inventoryPin:manifest.inventoryPin,journalPin:b.journalPin});
      });
    }else throw Error('UNKNOWN_BOOTSTRAP');
    authorize(fresh);
    return temporary(async dir=>{
      const ref=refFor(generation,false),existing=tip(dir,remote,ref);
      if(existing){const e=checkout(dir,remote,ref,existing);assert(parent(e.state)===parent(fresh),'INITIALIZATION_CONFLICT');return {action:{kind:'already-prepared'},tip:existing}}
      checkout(dir,remote,ref,'');const authority=authorize(fresh);
      const inventory={commit:expected,path:'lot-000000/raw.json',sha256:manifest.inventoryPin};
      const commit=persist(dir,remote,ref,'',fresh,{kind:'reviewed-init',run,sourceParent:expected,inventory,authority,bootstrap:b.kind,published:false,providerCalls:0});
      return {action:{kind:'prepared'},tip:commit};
    });
  }
  if(mode==='start'){
    // Next generation of the reviewed calendar: a new inventory, the same selection rule, then the usual first event.
    const priorGeneration=process.env.NATIONAL_PRIOR;
    checkRemote(remote,generation,false);checkRemote(remote,priorGeneration,false);assert(sha(expected));
    const {manifest:reviewed}=readAdmission();
    assert(generation===slotGeneration(reviewed.renewal,Date.now())&&generation>priorGeneration,'NATIONAL_SLOT');
    return temporary(async dir=>{
      const prior=checkout(dir,remote,refFor(priorGeneration,false),expected).state,closed=closing(prior,Date.now());
      assert(closed&&Date.now()>=prior.due,'PRIOR_GENERATION_ACTIVE');
      authorize(prior);
      const existing=tip(dir,remote,refFor(generation,false));
      if(existing)return {action:{kind:'already-prepared'},tip:existing};
      const inventory=await issueInventory({generation,source,authorize:()=>authorize(prior),open:()=>openProfile('provider',profileId),
        select:raw=>JSON.parse(execFileSync('python3',['scripts/ev_fr_national_selection.py',raw,process.env.NATIONAL_GEOMETRY],{encoding:'utf8',maxBuffer:30000000})).selected});
      const at=Date.now(),fresh=renew(prior,parent(prior),at,{generation,selected:inventory.selected,geometryPin:reviewed.geometryPin,inventoryPin:inventory.sha256});
      authorize(fresh);assert(tip(dir,remote,refFor(priorGeneration,false))===expected,'STALE_HANDOFF');
      return temporary(async target=>{
        const ref=refFor(generation,false);checkout(target,remote,ref,'');const authority=authorize(fresh);
        const commit=persist(target,remote,ref,'',fresh,{kind:'reviewed-init',run,sourceParent:expected,inventory:{commit:inventory.commit,path:'lot-000000/raw.json',sha256:inventory.sha256},
          authority,bootstrap:'renewal',priorGeneration,closed,carriedReports:prior.reports.filter(r=>!r.resolution).length,published:false,providerCalls:0});
        return {action:{kind:'prepared'},tip:commit};
      });
    });
  }
  if(mode==='check'){
    checkRemote(remote,generation,false);assert(sha(expected));
    return temporary(async dir=>{
      const before=checkout(dir,remote,refFor(generation,false),expected);
      authorize(before.state);
      assert(['collect','recover'].includes(next(before.state,Date.now()).kind),'NATIONAL_NOT_READY');
      return {action:{kind:'verified-access-and-scope'},tip:expected};
    });
  }
  if(mode==='forward'||mode==='forward-init'){
    checkRemote(remote,generation,false);assert(sha(expected));
    return temporary(async dir=>{
      const ref=refFor(generation,false),before=checkout(dir,remote,ref,expected);
      assert(before.state.generation===generation);
      authorize(before.state);
      const event=read(dir,before.head.eventFile);
      assert((mode==='forward'?event.kind==='verified':event.kind==='reviewed-init'&&before.state.lot===0)&&event.run===run&&before.state.stage==='verified','UNVERIFIED_SUCCESSOR');
      const action=next(before.state,Date.now());
      assert(['wait','collect','recover'].includes(action.kind),'NO_SUCCESSOR');
      // Keep the national cadence observed before the 666 halt, even now that replay is faster.
      const until=Math.max(action.until??0,(event.finishedAt??0)+MIN_LOT_GAP_MS),delay=until-Date.now();
      assert(delay<=5*3600000,'LONG_QUOTA_HOLD');
      if(delay>0)await new Promise(r=>setTimeout(r,delay+1000));
      authorize(before.state);
      assert(tip(dir,remote,ref)===expected&&['collect','recover'].includes(next(before.state,Date.now()).kind),'STALE_HANDOFF');
      execFileSync('gh',['api','--method','POST','repos/'+repo+'/actions/workflows/ev-fr-national-v2-inactive.yml/dispatches','--input','-'],
        {input:JSON.stringify({ref:'qualify/ev-fr-national-v2',inputs:{generation,parent:expected,profile:profileId}}),stdio:['pipe','ignore','pipe']});
      return {action:{kind:'forwarded'},tip:expected};
    });
  }
  assert(mode==='collect','NATIONAL_INVALID_MODE');
  return execute({url:remote,generation,expected,run,fixture:false,source,
    opener:()=>openProfile('provider',profileId),authorize});
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const result=await executeProvider({generation:process.env.NATIONAL_GENERATION,expected:process.env.NATIONAL_PARENT,
    run:process.env.GITHUB_RUN_ID,profileId:process.env.NATIONAL_ACCESS_PROFILE,source:resolve('historical'),mode:process.argv[2]??'collect'});
  // No raw records printed. Dispatch only a validated collect successor; waiting/terminal/review is explicit.
  const a=result.action;console.log(JSON.stringify({kind:a.kind,until:a.until??null,tip:result.tip,verified:result.verified,remaining:result.remaining,reports:result.reports}));
  if(process.env.GITHUB_OUTPUT&&a.kind==='prepared'){const {appendFileSync}=await import('node:fs');appendFileSync(process.env.GITHUB_OUTPUT,'prepared='+result.tip+'\n')}
  if(process.env.GITHUB_OUTPUT&&result.verified!==undefined&&['collect','wait','recover'].includes(a.kind)){
    const {appendFileSync}=await import('node:fs');
    appendFileSync(process.env.GITHUB_OUTPUT,'next='+result.tip+'\nwaitUntil='+(a.until??0)+'\n');
  }
}

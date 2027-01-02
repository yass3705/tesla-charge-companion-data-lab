// National-v2 read-only input adapter. Does not fabricate or emit v1 receipts.
// A consumer must independently obtain official GitHub run metadata and a reviewed native admission.
import assert from 'node:assert/strict';
import {readFileSync as read,readdirSync as ls,lstatSync,existsSync,writeFileSync,renameSync} from 'node:fs';
import {serialize,deserialize} from 'node:v8';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {SOURCE,read as readV1} from './ev_fr_after.mjs';
import {parent,digest,step,manifestFor} from './ev_fr_national_v2.mjs';
const schema='fr-national-tcc-input/v2';
export const TCC_CONSUMER={repositoryId:1389080856,workflowId:464106426,path:'.github/workflows/ev-fr-native-auto.yml'};
const repository=1339783323, branch='qualify/ev-fr-national-v2',path='.github/workflows/ev-fr-national-v2-inactive.yml';
const sha=x=>createHash('sha256').update(x).digest('hex');
const hex=(s,n)=>typeof s==='string'&&s.length===n&&/^[a-f0-9]+$/.test(s);
const git=(cwd,...args)=>execFileSync('git',['-C',cwd,...args],{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
function checkout(root,commit){assert(hex(commit,40)&&git(root,'rev-parse','HEAD')===commit&&git(root,'status','--porcelain','--untracked-files=all','--ignored')==='','UNPINNED_JOURNAL')}
const file=(root,p)=>{const path=join(root,p);assert(lstatSync(path).isFile());return read(path)};
export function officialRun(run,{id,workflowId,workflowHead,jobsProof}){
  assert(Number.isSafeInteger(workflowId)&&workflowId>0&&hex(workflowHead,40)&&String(run.id)===String(id),'NATIONAL_RUN_ID');
  assert(run.repository.id===repository&&run.head_repository.id===repository&&run.workflow_id===workflowId&&run.path===path&&run.head_branch===branch&&run.head_sha===workflowHead,'NATIONAL_RUN_ORIGIN');
  assert(run.event==='workflow_dispatch'&&run.run_attempt===1&&run.status==='completed','NATIONAL_RUN_NOT_COMPLETE');
  assert((run.actor.id===302232195||(run.actor.id===41898282&&run.actor.login==='github-actions[bot]'))&&run.triggering_actor.id===run.actor.id,'NATIONAL_RUN_ACTOR');
  if(run.conclusion==='success')return 'native-run-success';
  // A downstream relay failure is not a failed extraction. Only the exact official successful collect/access jobs,
  // with the same run attempt and pinned workflow head, plus a verified terminal journal event can qualify.
  assert(run.conclusion==='failure'&&jobsProof?.total_count===5&&Array.isArray(jobsProof.jobs)&&jobsProof.jobs.length===5,'NATIONAL_COLLECT_JOB_PROOF_REQUIRED');
  const jobs=new Map(jobsProof.jobs.map(j=>[j.name,j]));
  assert.deepEqual([...jobs.keys()].sort(),['access','collect','prepare','relay','relay-init']);
  assert(new Set(jobsProof.jobs.map(j=>j.id)).size===5&&jobsProof.jobs.every(j=>Number.isSafeInteger(j.id)&&j.id>0&&j.run_id===run.id&&j.run_attempt===1&&j.head_sha===workflowHead&&j.status==='completed'),'NATIONAL_JOB_ORIGIN');
  const success=(name,step)=>{const j=jobs.get(name);assert(j.conclusion==='success'&&Array.isArray(j.steps)&&j.steps.every(x=>x.status==='completed'&&x.conclusion==='success')&&j.steps.filter(x=>x.name===step).length===1,'NATIONAL_COLLECTION_NOT_SUCCESSFUL');};
  success('access','Run node scripts/ev_fr_national_entry.mjs check');
  success('collect','Run umask 077');
  assert(jobs.get('prepare').conclusion==='skipped'&&jobs.get('relay-init').conclusion==='skipped'&&jobs.get('relay').conclusion==='failure'&&jobs.get('relay').steps?.some(x=>x.status==='completed'&&x.conclusion==='failure'),'NATIONAL_FAILURE_NOT_RELAY_ONLY');
  return 'native-collect-success-relay-failure';
}
function binding(authority,initial,admission){
  assert(authority?.schema==='fr-national-collector-authority/v2'&&authority.generation===initial.generation&&authority.source===SOURCE);
  for(const k of ['manifestPin','geometryPin','inventoryPin','selectionPin','profileProof','profileTransport'])assert(hex(authority[k],64));
  assert(authority.geometryPin===initial.geometryPin&&authority.inventoryPin===initial.inventoryPin&&authority.selectionPin===digest(initial.selected));
  assert(admission?.approved===true&&admission.generation===initial.generation&&admission.manifestPin===authority.manifestPin&&admission.geometryPin===authority.geometryPin&&admission.inventoryPin===authority.inventoryPin&&admission.selectionPin===authority.selectionPin&&admission.profileProof===authority.profileProof&&admission.profileTransport===authority.profileTransport&&admission.workflowHead===authority.workflowHead&&admission.reviewCommit===authority.reviewCommit,'NATIONAL_ADMISSION_MISMATCH');
  assert(hex(authority.workflowHead,40)&&hex(authority.reviewCommit,40));
}
// A reviewed collector change opens a new authority epoch. Each earlier epoch stays bound to its exact original
// manifest, workflow revision and last event, so neither old nor new evidence can borrow the other's authority.
export function epochAt(admission,seq){
  const past=admission?.epochs??[];
  assert(Array.isArray(past)&&past.every((e,i)=>Number.isSafeInteger(e.lastSequence)&&e.lastSequence>=(i?past[i-1].lastSequence+1:0)),'NATIONAL_EPOCH_ORDER');
  const e=past.find(x=>seq<=x.lastSequence);
  if(!e)return admission;
  for(const k of ['manifestPin','profileProof','profileTransport'])assert(hex(e[k],64),'NATIONAL_EPOCH');
  for(const k of ['workflowHead','reviewCommit'])assert(hex(e[k],40),'NATIONAL_EPOCH');
  return {...admission,manifestPin:e.manifestPin,profileProof:e.profileProof,profileTransport:e.profileTransport,workflowHead:e.workflowHead,reviewCommit:e.reviewCommit};
}
// A recurring generation has no admission file of its own. Its pins are derived from the reviewed collector manifest by
// the collector's own rule and from its first event, whose run must be an official run of the reviewed workflow revision.
export function admissionFor(config,manifest,first){
  assert(config?.approved===true&&digest(manifest)===config.manifestPin,'NATIONAL_MANIFEST');
  const s=first?.initialState;
  if(s?.generation===config.generation)return config;
  assert(first?.kind==='reviewed-init'&&first.bootstrap==='renewal'&&hex(first.inventory?.commit,40)&&first.inventory.sha256===s.inventoryPin&&s.geometryPin===config.geometryPin,'NATIONAL_RENEWAL');
  // A reviewed collector change also closes the recurring generations read before it: each keeps the manifest, the workflow
  // revision and the access proof it was read under, and no later generation can borrow them.
  const {epochs,past=[],...current}=config;
  assert(Array.isArray(past)&&past.every((p,i)=>(!i||past[i-1].through<p.through)&&digest(p.manifest)===p.manifestPin&&p.manifest.generation===config.generation&&hex(p.workflowHead,40)),'NATIONAL_PAST');
  const then=past.find(p=>s.generation<=p.through),rule=then?.manifest??manifest;
  const shared=then?{...current,workflowHead:then.workflowHead,reviewCommit:rule.reviewCommit,profileProof:rule.profileProof,profileTransport:rule.profileTransport}:current;
  return {...shared,generation:s.generation,manifestPin:digest(manifestFor(rule,s)),inventoryPin:s.inventoryPin,selectionPin:digest(s.selected),inventoryCommit:first.inventory.commit,renewal:true};
}
// The admission of whichever generation a pinned journal holds, from the reviewed files of the issuer checkout.
export function loadAdmission({issuerRoot,journalRoot}){
  const config=JSON.parse(file(issuerRoot,'config/ev-fr-national-tcc-admission-v2.json')),manifest=JSON.parse(file(issuerRoot,'config/ev-fr-national-v2-admission.json'));
  assert(config.schema==='tcc/ev-fr-national-source-admission/v2'&&config.source===SOURCE);
  return admissionFor(config,manifest,JSON.parse(file(journalRoot,'events/00000000.json')));
}
export function officialStart(run,jobs,{id,workflowId,workflowHead}){
  const job=jobs?.jobs?.find(j=>j.name==='prepare');
  assert(String(run.id)===String(id)&&run.repository.id===repository&&run.head_repository.id===repository&&run.workflow_id===workflowId&&run.path===path&&run.head_branch===branch&&run.head_sha===workflowHead&&
    run.event==='workflow_dispatch'&&run.run_attempt===1&&(run.actor.id===302232195||run.actor.id===41898282)&&run.triggering_actor.id===run.actor.id,'NATIONAL_RUN_ORIGIN');
  assert(job?.run_id===run.id&&job.head_sha===workflowHead&&job.run_attempt===1&&job.status==='completed'&&job.conclusion==='success','NATIONAL_START_PROOF');
}
// The previous generation keeps completing the picture until each site has been read again: its records are evidence of
// identity and the latest known price, never a lot of the current generation.
export function withPrior(view,prior){
  assert(view.generation>prior.generation&&view.fixture===prior.fixture&&view.publication===false&&prior.publication===false,'NATIONAL_PRIOR');
  // A site the supplier no longer lists is not carried over.
  const known=new Set(view.verified.map(x=>x.id)),listed=new Set(view.state.selected);
  return {...view,verified:[...view.verified,...prior.verified.filter(x=>!known.has(x.id)&&listed.has(x.id)).map(x=>({...x,origin:x.origin==='native-v2'?'prior-v2':x.origin}))]};
}
// Same-job reuse of one completed inspection. The key covers the exact journal, inventory and admission; the clean
// pinned checkout is proved again on every use. A separate job always starts without a cache and re-derives it.
export async function inspectNationalOnce(args,cache){
  if(!cache)return inspectNational(args);
  assert(!args.fixture);
  const key=digest([args.commit,args.inventoryCommit,args.admission]);
  if(existsSync(cache)){
    const saved=deserialize(read(cache));
    if(saved.key===key){checkout(args.root,args.commit);checkout(args.inventoryRoot,args.inventoryCommit);return saved.view}
  }
  const view=await inspectNational(args);
  writeFileSync(cache+'.tmp',serialize({key,view}),{mode:0o600});renameSync(cache+'.tmp',cache);
  return view;
}
// The fixture flag merely unlocks negative/structural testing. It never yields admissible evidence.
export async function inspectNational({root,commit,inventoryRoot,inventoryCommit,admission,fetchOfficialRun,fetchOfficialJobs,now=Date.now(),fixture=false}){
  checkout(root,commit);
  const h=JSON.parse(file(root,'head.json')), final=JSON.parse(file(root,'state.json'));
  assert(h.generation===final.generation&&h.event===final.stage&&h.statePin===parent(final)&&Number.isSafeInteger(h.sequence)&&h.sequence>=0&&hex(h.eventPin,64));
  assert(h.eventFile==='events/'+String(h.sequence).padStart(8,'0')+'.json'&&sha(file(root,h.eventFile))===h.eventPin);
  const list=ls(join(root,'events')).sort();assert(list.length===h.sequence+1);
  let state,initial,bootstrap,inventory,verified=[],entries=[],targetIds=new Set(),lastRun=null,prior=null;
  for(const [seq,name] of list.entries()){
    assert(name===String(seq).padStart(8,'0')+'.json');
    const bytes=file(root,'events/'+name),event=JSON.parse(bytes),eventPin=sha(bytes);
    if(seq===0){
      bootstrap=event;initial=event.initialState;parent(initial);assert(initial.generation===h.generation);
      assert(initial.lot===0&&initial.stage==='verified');
      if(fixture){assert(['fixture-init','fixture-renewal'].includes(event.kind));}
      else{
        assert(event.kind==='reviewed-init'&&/^fr-live-national-[a-z0-9-]{8,40}$/.test(initial.generation),'NATIONAL_NOT_NATIVE');
        binding(event.authority,initial,epochAt(admission,seq));
        assert(event.inventory.commit===inventoryCommit&&event.inventory.path==='lot-000000/raw.json'&&event.inventory.sha256===initial.inventoryPin,'NATIONAL_INVENTORY_SOURCE');
        checkout(inventoryRoot,inventoryCommit);const raw=file(inventoryRoot,event.inventory.path);
        assert(sha(raw)===initial.inventoryPin);inventory=JSON.parse(raw);
        assert(inventory.inventory.tileCount===568&&Object.keys(inventory.inventory.tiles).length===568);
        assert(inventory.inventory.scope==='provider_inventory_before_irve'&&inventory.proof.status==='tiles_verified'&&!inventory.proof.halt&&inventory.proof.failed.length===0&&inventory.proof.expectedTiles===568&&inventory.proof.verifiedTiles===568);
        const offered=new Set(inventory.inventory.allIds);assert(initial.selected.every(id=>offered.has(id)));
        if(event.bootstrap==='pilot'){
          assert(inventoryCommit==='ae60a5d9342c374d827f838575d59135eed1830b'&&event.sourceParent===inventoryCommit);
          const old=await readV1(inventoryRoot,'fr-live-20261221-02',Object.keys(inventory.inventory.tiles),initial.sourceReceipt);
          assert(old.count===112&&old.state.done.length===5369&&old.state.deferred.length===323);
          assert.deepEqual([...old.state.done].sort(),initial.done);assert.deepEqual([...old.state.deferred].sort(),initial.reports.map(r=>r.id).sort());
          // Inherited pilot data participates in identity uniqueness but may never be re-emitted as a new v2 lot.
          for(let i=1;i<old.count;i++){
            const l='lot-'+String(i).padStart(6,'0'),rb=file(inventoryRoot,l+'/receipt.json'),raw=file(inventoryRoot,l+'/raw.json'),receipt=JSON.parse(rb);
            assert(receipt.rawSha256===sha(raw));
            for(const row of JSON.parse(raw).result.checkpoint.verified)
              verified.push({...row,nativeReceipt:sha(rb),nativeRawSha256:receipt.rawSha256,origin:'inherited-v1'});
          }
        }else{
          assert(event.bootstrap==='renewal'&&initial.done.length===0&&initial.reports.length===0&&admission.renewal===true,'NATIONAL_RENEWAL_SCOPE');
          officialStart(await fetchOfficialRun(event.run),await fetchOfficialJobs(event.run),{id:event.run,workflowId:admission.workflowId,workflowHead:epochAt(admission,0).workflowHead});
        }
      }
      state=initial;prior={bytes,event};continue;
    }
    const reviewed=fixture?null:epochAt(admission,seq),before=state;
    if(event.kind!=='reservation')assert(['verified','recovery'].includes(event.kind)&&event.fixture===fixture,'NATIONAL_EVENT_SCOPE');
    state=step(state,event,prior);prior={bytes,event};
    if(event.kind==='reservation')continue;
    if(!fixture)binding(event.authority,initial,reviewed);
    if(event.kind==='recovery')continue; // no supplier data and nothing to qualify
    const claim=before.claim;assert(claim&&claim.run===event.run);
    if(!fixture){
      assert(typeof fetchOfficialRun==='function','NATIONAL_RUN_PROOF_MISSING');
      const run=await fetchOfficialRun(event.run);
      // Only a completed failed run requires job proof; it can never be inferred from local data.
      const jobsProof=run.conclusion==='failure'&&typeof fetchOfficialJobs==='function'?await fetchOfficialJobs(event.run):undefined;
      officialRun(run,{id:event.run,workflowId:admission.workflowId,workflowHead:reviewed.workflowHead,jobsProof});
    }
    const c=event.result.checkpoint,p=event.result.proof;
    // The reducer independently verifies every terminal location, EVSE and connector and partitions all requested IDs.
    // Pending locations never enter qualificationInput; a completed native event is not a nationwide-complete lot.
    const complete=c.verified.length>0&&p.verified===c.verified.length&&p.pending===c.pending.length&&p.requested===p.verified+p.pending;
    const eligible=!fixture&&complete&&event.finishedAt<=now&&now-event.finishedAt<=7*86400000;
    entries.push({schema,lot:state.lot,eventSequence:seq,receipt:eventPin,rawSha256:eventPin,run:String(event.run),complete,eligible,sites:c.verified.length,pending:c.pending.length,fullyComplete:c.pending.length===0&&!c.halt});
    for(const row of c.verified){assert(!targetIds.has(row.id));targetIds.add(row.id);verified.push({...row,nativeReceipt:eventPin,nativeRawSha256:eventPin,origin:'native-v2'})}
    lastRun=event.run;
  }
  assert(parent(state)===parent(final)&&h.sequence===list.length-1,'NATIONAL_JOURNAL_REPLAY');
  assert(new Set(verified.map(x=>x.id)).size===verified.length,'NATIONAL_DUPLICATE_DETAIL');
  const locations=[];
  if(inventory){
    const map=new Map();
    for(const tile of Object.values(inventory.inventory.tiles))for(const [id,lat,lon] of tile.pointFeatures){
      if(!map.has(id)&&Number.isFinite(lat)&&Number.isFinite(lon)&&lat>=41&&lat<=51.2&&lon>=-5.6&&lon<=9.8)
        map.set(id,{pk:String(id),lat,lon});
    }
    locations.push(...map.values()); // include neighboring competitors, identical to v1 identity source.
  }
  return {schema,generation:state.generation,journalCommit:commit,chain:h.statePin,eventChain:h.eventPin,source:SOURCE,
    inventoryCommit:inventoryCommit??null,inventoryPin:state.inventoryPin,geometryPin:state.geometryPin,selectionPin:digest(state.selected),
    admittedSource:!fixture,publication:false,fixture,entries,locations,verified,lastRun,state};
}
export function qualificationInput(view,lot){
  assert(view.schema===schema&&!view.fixture&&view.admittedSource&&view.publication===false,'NON_PROMOTABLE_FIXTURE');
  const entry=view.entries.find(x=>x.lot===lot);assert(entry?.eligible&&entry.complete,'NATIONAL_LOT_HELD');
  const native=view.verified.filter(x=>x.origin==='native-v2'&&x.nativeReceipt===entry.receipt);
  assert(native.length===entry.sites&&native.length>0);
  return {schema,lot,receipt:entry.receipt,run:entry.run,locations:view.locations,verified:view.verified,
    targetIds:new Set(native.map(x=>x.id)),origin:{journalVerified:true,journalCommit:view.journalCommit,journalPin:view.chain,nativeChainSha:view.eventChain,
      sourceKind:'native-v2',inventoryCommit:view.inventoryCommit,inventoryPin:view.inventoryPin,geometryPin:view.geometryPin,selectionPin:view.selectionPin},publication:false};
}
// Deliberately separate discovery namespace and V2 schema; old writer must not mistake it for v1.
export function queuePlan(view,parentTip){
  assert(hex(parentTip,40));
  return {schema:'data-lab/ev-fr-national-review-queue/v2',scope:'FR:Electroverse',generation:view.generation,parent:parentTip,
    journal:view.journalCommit,chain:view.chain,eventChain:view.eventChain,consumer:TCC_CONSUMER,publication:false,
    qualify:view.entries.filter(e=>e.eligible),held:view.entries.filter(e=>!e.eligible),fixture:view.fixture};
}

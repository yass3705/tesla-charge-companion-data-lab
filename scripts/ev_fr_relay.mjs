import {verifyCurrent} from './ev_fr_handoff.mjs';
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {appendFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {setTimeout as sleep} from 'node:timers/promises';
import {dispatch} from './ev_fr_entry.mjs';
import {supplierGate} from './ev_fr_access.mjs';

const previous='fr-live-20261221-01', gen='fr-live-20261221-02', repo='yass3705/tesla-charge-companion-data-lab';
const branch='qualify/v9-ev-provider-first-20261206';
const assert=(v,msg='STALE_HANDOFF')=>{if(!v)throw Error(msg)};
const sha=x=>/^[a-f0-9]{40}$/.test(x);
const git=(...args)=>execFileSync('git',args,{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
const tip=name=>git('ls-remote','origin','refs/heads/'+name).split(/\s+/)[0];
const get=(ref,path)=>execFileSync('gh',['api','-H','Accept: application/vnd.github.raw+json',
  'repos/'+repo+'/contents/'+path+'?ref='+ref],{stdio:['ignore','pipe','pipe'],maxBuffer:16000000});

export function validate(parent,c,base,receipt,now,inventory){
  const legacy=c.generation===previous;
  const target=legacy?previous:gen;
  if(!legacy)assert(inventory?.generation===gen&&inventory.number===0&&inventory.verified===0&&
    inventory.deferred===0&&Number.isSafeInteger(inventory.remaining)&&inventory.remaining>0);
  assert(sha(parent)&&sha(base)&&c.base===base&&c.stage==='verified'&&c.generation===target);
  assert(c.number>=(legacy?8:0)&&Number.isInteger(c.number)&&c.number===receipt.number&&receipt.generation===target);
  assert(c.stop===receipt.stop&&(!c.stop||c.stop==='provider_transport_budget'&&c.retryable===true),'STOP');
  assert([c.due,receipt.due,receipt.verified,receipt.remaining,receipt.deferred].every(x=>Number.isSafeInteger(x)&&x>=0));
  assert(receipt.verified>=(legacy?285:0)&&receipt.verified+receipt.remaining+receipt.deferred===(legacy?5694:inventory.remaining));
  return {more:receipt.remaining>0,delay:Math.max(0,c.due-now,receipt.due-now)};
}

function snapshot(parent,target=gen){
  assert(sha(parent)&&tip('ev-fr-control/'+target)===parent);
  const c=JSON.parse(get(parent,'control.json'));
  assert(c.generation===target);
  const base=tip('ev-fr-journal/'+target);
  assert(sha(base)&&Number.isSafeInteger(c.number));
  const bytes=get(base,'lot-'+String(c.number).padStart(6,'0')+'/receipt.json');
  const head=JSON.parse(get(base,'head.json'));
  assert(head.pin===createHash('sha256').update(bytes).digest('hex')&&head.count===c.number+1);
  const receipt=JSON.parse(bytes);
  const inventory=target===gen?JSON.parse(get(base,'lot-000000/receipt.json')):undefined;
  return {c,receipt,...validate(parent,c,base,receipt,Date.now(),inventory)};
}
async function run(e){
  assert(e.GITHUB_REPOSITORY===repo&&e.GITHUB_REF==='refs/heads/'+branch&&e.GITHUB_EVENT_NAME==='workflow_dispatch');
  const revision=git('rev-parse','HEAD');
  const current=()=>verifyCurrent({repo,revision,branch,branchSha:e.GITHUB_SHA,tip,get});
  current();
  const parent=e.PARENT;
  const fresh=parent==='82a2b66073e59d7ae44ce7be195373c03fefad56';
  let before;
  if(fresh){
    assert(e.GITHUB_ACTOR==='yass3705'&&process.argv[2]==='collect');
    const prior=snapshot(parent,previous);
    assert(!prior.more&&!prior.delay&&!prior.c.stop&&prior.c.number===113&&
      prior.c.base==='313b109b2b68558766de941fa3c567b33e959670');
    assert(!tip('ev-fr-control/'+gen)&&!tip('ev-fr-journal/'+gen));
    before={more:true,delay:0,c:{number:-1},receipt:{verified:0}};
  }else before=snapshot(parent);
  if(process.argv[2]==='forward'){
    assert(before.c.run===e.GITHUB_RUN_ID&&before.more);
    assert(before.delay<=5*3600000,'LONG_QUOTA_HOLD');
    if(before.delay)await sleep(before.delay+1000);
    current();
    assert(snapshot(parent).delay===0);
    execFileSync('gh',['api','--method','POST','repos/'+repo+'/actions/workflows/ev-fr-production.yml/dispatches',
      '--input','-'],{input:JSON.stringify({ref:branch,inputs:{mode:'collect',transport:'provider',parent}}),
      stdio:['pipe','ignore','pipe']});
    console.log('DISPATCH_ACCEPTED',parent);
    return;
  }
  assert(process.argv[2]==='collect'&&before.more&&!before.delay);
  assert(e.ACCESS_PROFILE==='historical'&&supplierGate('provider',e.ACCESS_PROFILE).generation===gen);
  console.log('RESUME',parent,before.c.number,before.receipt.verified);
  const result=await dispatch({kind:'provider',id:e.ACCESS_PROFILE,source:resolve('historical'),
    run:e.GITHUB_RUN_ID,attempt:e.GITHUB_RUN_ATTEMPT,revision,parent:fresh?'':parent});
  assert(result.writes>0);
  const next=tip('ev-fr-control/'+gen);
  const after=snapshot(next);
  assert(after.c.run===e.GITHUB_RUN_ID&&after.c.base===result.base&&after.c.number===before.c.number+result.writes);
  assert(after.receipt.verified===result.verified&&after.receipt.remaining===result.remaining);
  const report={parent,next,base:result.base,number:after.c.number,verified:result.verified,
    remaining:result.remaining,deferred:result.deferred,more:after.more};
  appendFileSync(e.GITHUB_STEP_SUMMARY,JSON.stringify(report)+'\n');
  if(after.more)appendFileSync(e.GITHUB_OUTPUT,'next='+next+'\n');
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)
  run(process.env).catch(e=>{console.error('::error::'+(['STOP','STALE_HANDOFF','LONG_QUOTA_HOLD','MISSING_HISTORICAL_CONFIGURATION'].includes(e.message)?e.message:'RELAY_FAILED'));process.exitCode=1});

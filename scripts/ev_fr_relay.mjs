import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {appendFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {setTimeout as sleep} from 'node:timers/promises';
import {dispatch} from './ev_fr_entry.mjs';
import {supplierGate} from './ev_fr_access.mjs';

const gen='fr-live-20261221-01', repo='yass3705/tesla-charge-companion-data-lab';
const branch='qualify/v9-ev-provider-first-20261206';
const assert=(v,msg='STALE_HANDOFF')=>{if(!v)throw Error(msg)};
const sha=x=>/^[a-f0-9]{40}$/.test(x);
const git=(...args)=>execFileSync('git',args,{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
const tip=name=>git('ls-remote','origin','refs/heads/'+name).split(/\s+/)[0];
const get=(ref,path)=>execFileSync('gh',['api','-H','Accept: application/vnd.github.raw+json',
  'repos/'+repo+'/contents/'+path+'?ref='+ref],{stdio:['ignore','pipe','pipe'],maxBuffer:16000000});

export function validate(parent,c,base,receipt,now){
  assert(sha(parent)&&sha(base)&&c.base===base&&c.stage==='verified'&&c.generation===gen);
  assert(c.number>=8&&Number.isInteger(c.number)&&c.number===receipt.number&&receipt.generation===gen);
  assert(c.stop===receipt.stop&&(!c.stop||c.stop==='provider_transport_budget'&&c.retryable===true),'STOP');
  assert([c.due,receipt.due,receipt.verified,receipt.remaining,receipt.deferred].every(x=>Number.isSafeInteger(x)&&x>=0));
  assert(receipt.verified>=285&&receipt.verified+receipt.remaining+receipt.deferred===5694);
  return {more:receipt.remaining>0,delay:Math.max(0,c.due-now,receipt.due-now)};
}

function snapshot(parent){
  assert(sha(parent)&&tip('ev-fr-control/'+gen)===parent);
  const c=JSON.parse(get(parent,'control.json'));
  const base=tip('ev-fr-journal/'+gen);
  assert(sha(base)&&Number.isSafeInteger(c.number));
  const bytes=get(base,'lot-'+String(c.number).padStart(6,'0')+'/receipt.json');
  const head=JSON.parse(get(base,'head.json'));
  assert(head.pin===createHash('sha256').update(bytes).digest('hex')&&head.count===c.number+1);
  const receipt=JSON.parse(bytes);
  return {c,receipt,...validate(parent,c,base,receipt,Date.now())};
}
async function run(e){
  assert(e.GITHUB_REPOSITORY===repo&&e.GITHUB_REF==='refs/heads/'+branch&&e.GITHUB_EVENT_NAME==='workflow_dispatch');
  const revision=git('rev-parse','HEAD');
  const current=()=>assert(tip('main')===revision&&tip(branch)===e.GITHUB_SHA);
  current();
  const parent=e.PARENT;
  const before=snapshot(parent);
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
    run:e.GITHUB_RUN_ID,attempt:e.GITHUB_RUN_ATTEMPT,revision,parent});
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

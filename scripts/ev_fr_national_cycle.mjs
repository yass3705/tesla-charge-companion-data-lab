// Calendar and watch of the Electroverse France national collection. No supplier call, no secret, no journal write: it
// only asks the reviewed collector workflow for the next generation, or for the lot that an interrupted relay left behind.
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {next,closing,slotGeneration,COMPLEMENT} from './ev_fr_national_v2.mjs';
import {inventoryDecision} from './ev_fr_national_entry.mjs';
const repo='repos/yass3705/tesla-charge-companion-data-lab',workflow='ev-fr-national-v2-inactive.yml',branch='qualify/ev-fr-national-v2';
export function decide({renewal,generation,state,active,attempts=[],now}){
  if(active)return {kind:'busy'};
  const slot=slotGeneration(renewal,now),closed=closing(state,now);
  if(slot&&slot>generation&&closed&&now>=state.due){
    const inventory=inventoryDecision(attempts,now);
    return inventory.kind==='collect'?{kind:'start',generation:slot,prior:generation,closed}:{...inventory,generation:slot};
  }
  const action=next(state,now,COMPLEMENT);
  if(['collect','recover'].includes(action.kind))return {kind:'collect',generation,work:action.complement?'complement':action.kind};
  return {kind:action.kind,generation,...(action.reason?{reason:action.reason}:{}),...(action.until?{until:action.until}:{}),...(slot&&slot>generation?{waiting:slot}:{})};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const gh=(path,...more)=>execFileSync('gh',['api',path,...more],{encoding:'utf8',maxBuffer:60000000,stdio:['ignore','pipe','inherit']});
  const file=(path,ref)=>JSON.parse(gh(`${repo}/contents/${path}?ref=${ref}`,'-H','Accept: application/vnd.github.raw'));
  const refs=prefix=>JSON.parse(gh(`${repo}/git/matching-refs/heads/${prefix}`)).map(x=>[x.ref.slice('refs/heads/'.length+prefix.length),x.object.sha]);
  const {renewal,profileId}=JSON.parse(readFileSync('config/ev-fr-national-v2-admission.json'));
  const [generation,parent]=refs('ev-fr-national-v2/').filter(([g])=>/^fr-live-national-\d{8}-\d\d$/.test(g)).sort().at(-1);
  const active=['in_progress','queued','waiting','pending','requested'].some(status=>JSON.parse(gh(`${repo}/actions/workflows/${workflow}/runs?per_page=1&status=${status}`)).total_count>0);
  const now=Date.now(),state=active?null:file('state.json',parent),slot=slotGeneration(renewal,now);
  const attempts=slot&&refs('ev-fr-national-v2-inventory/').some(([g])=>g===slot)?file('attempts.json','ev-fr-national-v2-inventory/'+slot):[];
  const action=decide({renewal,generation,state,active,attempts,now});
  console.log(JSON.stringify({latest:generation,parent,...action}));
  if(action.kind==='hold')console.log(`::warning::Electroverse France needs a review: ${action.reason}`);
  if(['start','collect'].includes(action.kind)&&process.argv[2]==='dispatch'){
    const inputs={mode:action.kind,generation:action.generation,parent,profile:profileId,...(action.prior?{prior:action.prior}:{})};
    execFileSync('gh',['api','--method','POST',`${repo}/actions/workflows/${workflow}/dispatches`,'--input','-'],{input:JSON.stringify({ref:branch,inputs}),stdio:['pipe','ignore','inherit']});
  }
}

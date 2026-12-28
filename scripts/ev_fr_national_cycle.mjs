// Line and watch of the Electroverse France national collection. No supplier call, no secret, no journal write: it only asks
// the reviewed collector workflow for the next generation, when France is the country read longest ago, or for the lot that
// an interrupted relay left behind. Owner instruction, 28 December 2026: countries follow each other, no fixed day for France.
// The collector names a generation after the last Monday or Thursday; it accepts it on any later day.
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {next,closing,slotGeneration,COMPLEMENT} from './ev_fr_national_v2.mjs';
import {inventoryDecision} from './ev_fr_national_entry.mjs';
import {choose,franceIsNext,besideFrance,readings} from './ev_abroad.mjs';
const repo='repos/yass3705/tesla-charge-companion-data-lab',workflow='ev-fr-national-v2-inactive.yml',branch='qualify/ev-fr-national-v2';
// `other`: what the line of the other countries would do now. `startedAt`: start of the last French generation.
export function decide({renewal,generation,state,active,attempts=[],other,startedAt,now}){
  if(active)return {kind:'busy'};
  const slot=slotGeneration(renewal,now),closed=closing(state,now);
  if(slot&&slot>generation&&closed&&now>=state.due){
    if(!franceIsNext(other,startedAt))return {kind:'queued',generation:slot,behind:other};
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
  const inventories=refs('ev-fr-national-v2-inventory/').map(([g])=>g),tried=g=>inventories.includes(g)?file('attempts.json','ev-fr-national-v2-inventory/'+g):[];
  const attempts=slot?tried(slot):[],[,y,m,d]=/^fr-live-national-(\d{4})(\d\d)(\d\d)/.exec(generation),startedAt=tried(generation)[0]?.startedAt??Date.UTC(y,m-1,d);
  const other=choose(readings(gh),JSON.parse(readFileSync('config/ev-abroad.json')),now);
  const action=decide({renewal,generation,state,active,attempts,other,startedAt,now});
  console.log(JSON.stringify({latest:generation,parent,...action}));
  if(action.kind==='hold')console.log(`::warning::Electroverse France needs a review: ${action.reason}`);
  if(['start','collect'].includes(action.kind)&&process.argv[2]==='dispatch'){
    const inputs={mode:action.kind,generation:action.generation,parent,profile:profileId,...(action.prior?{prior:action.prior}:{})};
    execFileSync('gh',['api','--method','POST',`${repo}/actions/workflows/${workflow}/dispatches`,'--input','-'],{input:JSON.stringify({ref:branch,inputs}),stdio:['pipe','ignore','inherit']});
  }
  // Nothing to do in France: the next country starts at once. Never after a run of these countries, so that a failure is not asked in a loop.
  const abroad='ev-abroad.yml';
  if(process.argv[2]==='dispatch'&&['start','continue'].includes(besideFrance(action,other).kind)&&process.env.AFTER!=='Electroverse outside France'&&
    !['in_progress','queued','waiting','pending','requested'].some(status=>JSON.parse(gh(`${repo}/actions/workflows/${abroad}/runs?per_page=1&status=${status}`)).total_count>0))
    execFileSync('gh',['api','--method','POST',`${repo}/actions/workflows/${abroad}/dispatches`,'-f','ref=main'],{stdio:['ignore','ignore','inherit']});
}

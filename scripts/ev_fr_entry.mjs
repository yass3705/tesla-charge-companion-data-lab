import {execFileSync} from 'node:child_process';
import {mkdtemp,writeFile,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {collectProfile,supplierGate} from './ev_fr_fresh.mjs';

const repo='yass3705/tesla-charge-companion-data-lab';
const remote='https://github.com/'+repo+'.git';
const check=ok=>{if(!ok)throw Error('DISPATCH_REFUSED')};
const git=(dir,...args)=>execFileSync('git',['-C',dir,...args],{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
const temp=async fn=>{
  const dir=await mkdtemp(join(tmpdir(),'fr-generation-'));
  try{return await fn(dir)}finally{await rm(dir,{recursive:true,force:true})}
};

// Cross-run guard. A crash between request reservation and independent readback
// leaves a durable hold. Never consume an unverified result or clear that hold on retry.
export async function reserve(url,event){
  return temp(async dir=>{
    const ref='refs/heads/ev-fr-control/'+event.generation;
    git(dir,'init','-q');
    const tip=()=>git(dir,'ls-remote','--refs',url,ref).split(/\s+/)[0];
    const base=tip();
    if(event.expected!==undefined)check(base===event.expected);
    const versions=event.versions??{};
    if(base){
      git(dir,'fetch','-q','--depth=1',url,ref);
      check(git(dir,'rev-parse','FETCH_HEAD')===base&&/^100644 blob [a-f0-9]{40}\tcontrol\.json$/.test(git(dir,'ls-tree','-r',base)));
      git(dir,'checkout','--detach','-q',base);
      const old=JSON.parse(await readFile(join(dir,'control.json')));
      check(old.generation===event.generation);
      if(event.stage==='in-flight'){
        Object.assign(versions,old.versions??{});
        const boundedResume=(old.number>=9&&old.generation==='fr-live-20261221-01'&&old.retryable===true&&
          old.stop==='provider_transport_budget'&&old.run!==event.run&&event.expected===base)||old.stop==='provider_transport_budget'&&old.number===1&&
          old.base==='efd605009de487554069470cf073e9d76c1ab073'&&
          old.review?.pin==='a2fde4c84dd714a46af5f70981f559bd56223a191adc83cc3272b3a3e52c8866'&&
          old.generation==='fr-live-20261221-01'&&old.run!==event.run;
        check(old.stage==='verified'&&(!old.stop||boundedResume)&&old.due<=Date.now()&&event.number===old.number+1);
        check(git(dir,'ls-remote','--refs',url,'refs/heads/ev-fr-journal/'+event.generation).split(/\s+/)[0]===old.base);
      }else check(old.stage==='in-flight'&&old.number===event.number&&old.run===event.run&&old.attempt===event.attempt);
    }else check(event.number===0&&event.stage==='in-flight');
    await writeFile(join(dir,'control.json'),JSON.stringify({...event,versions,at:new Date().toISOString()})+'\n');
    git(dir,'add','control.json');
    git(dir,'-c','user.name=Data Lab','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com',
      'commit','-qm','FR control '+event.stage);
    git(dir,'push','-q','--atomic','--force-with-lease='+ref+':'+base,url,'HEAD:'+ref);
    check(tip()===git(dir,'rev-parse','HEAD'));
    return new Map(Object.entries(versions));
  });
}

export async function dispatch({kind,id,source,run,attempt,url=remote,revision,parent}){
  supplierGate(kind,id);
  let first=true;
  const reservation=event=>{
    const expected=first?parent:undefined;
    first=false;
    return reserve(url,{...event,run,attempt,revision,expected});
  };
  const summary=await temp(root=>collectProfile({kind,id,source,root,remote:url,run,reservation}));
  if(kind==='fixture')check(summary.verified===201&&!summary.remaining&&!summary.stop&&summary.reviews===2);
  console.log(kind==='fixture'?'SYNTHETIC ONLY':'FR provider journal',JSON.stringify(summary));
  return summary;
}

async function main(){
  const e=process.env;
  check(e.GITHUB_REPOSITORY===repo&&e.GITHUB_REF==='refs/heads/main'&&e.GITHUB_EVENT_NAME==='workflow_dispatch'&&
    e.GITHUB_ACTOR==='yass3705'&&e.GITHUB_TRIGGERING_ACTOR==='yass3705'&&e.MODE==='collect'&&
    git('.','rev-parse','HEAD')===e.GITHUB_SHA);
  const kind=e.TRANSPORT,id=kind==='fixture'?'fixture':e.ACCESS_PROFILE;
  supplierGate(kind,id);
  if(process.argv[2]==='check'){console.log('Validated profile type',kind);return}
  check(process.argv[2]==='run'&&git('.','ls-remote',remote,'refs/heads/main').split(/\s+/)[0]===e.GITHUB_SHA);
  await dispatch({kind,id,source:resolve('historical'),run:e.GITHUB_RUN_ID,attempt:e.GITHUB_RUN_ATTEMPT,revision:e.GITHUB_SHA});
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  main().catch(error=>{
    const reason=['MISSING_HISTORICAL_CONFIGURATION','NO_VERIFIED_ACCESS','UNREVIEWED_PROFILE','EXPIRED_PROFILE','PROFILE_CALL_LIMIT',
      'QUOTA_NOT_CONFIRMED','GUARD_MISMATCH'].includes(error.message)?error.message:'DISPATCH_REFUSED';
    console.error('::error::'+reason);
    process.exitCode=1;
  });
}

import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {gunzipSync} from 'node:zlib';
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {reviewJournal} from './ev_fr_review.mjs';

const remote='https://github.com/yass3705/tesla-charge-companion-production.git';
const data='runtime/data/v9/france-static/all.json.gz',receipt='snapshot-inputs/FR/irve-renewal.json';
const sha=b=>createHash('sha256').update(b).digest('hex');
const check=value=>{if(!value)throw Error('IRVE_UNVERIFIED')};

export function decode(read,tip,parent){
  const current=JSON.parse(read('current.json')),bytes=read('data-manifest.json');
  check(current.revision===parent&&current.manifestSha256===sha(bytes));
  const {files}=JSON.parse(bytes),r=read(receipt),all=read(data);
  check(files[receipt]===sha(r)&&files[data]===sha(all));
  const {state,source,runId,sourceRetrievedAt,allSha256}=JSON.parse(r);
  check(state==='accepted'&&source==='FR:irve_national'&&runId&&Number.isFinite(Date.parse(sourceRetrievedAt))&&allSha256===files[data]);
  const points=[];
  for(const [site,,address,lat,lon,operator,,,groups] of JSON.parse(gunzipSync(all))){
    for(const [,label,current,power,,,ids] of groups){
      const standard=/^IRVE · (CCS|Type 2|CHAdeMO) [\d.,]+ kW$/.exec(label)?.[1]??null;
      for(const id of ids)points.push({id,site,address,lat,lon,operator,current,power,standard,country:'FR'});
    }
  }
  check(points.length);
  return {points,version:allSha256,origin:{tip,runId,sourceRetrievedAt,receiptSha256:files[receipt]}};
}

export function latest(){
  const dir=mkdtempSync(join(tmpdir(),'fr-reference-'));
  const git=(...args)=>execFileSync('git',['-C',dir,...args],{encoding:'utf8',stdio:['ignore','pipe','pipe'],
    env:{...process.env,GIT_CONFIG_COUNT:'0',GIT_TERMINAL_PROMPT:'0'}}).trim();
  try{
    git('clone','-q','--depth=2','--single-branch','--no-tags','--filter=blob:none','--no-checkout','-b','v9-public-data',remote,'.');
    git('checkout','HEAD','--','current.json','data-manifest.json',data,receipt);
    const tip=git('rev-parse','HEAD');
    const result=decode(path=>readFileSync(join(dir,path)),tip,git('rev-parse','HEAD^'));
    check(git('ls-remote',remote,'refs/heads/v9-public-data').split(/\s/)[0]===tip);
    return result;
  }finally{rmSync(dir,{recursive:true,force:true})}
}

export async function inspectLot(context,reference){
  const {origin,points,version}=reference;
  const {versions,pin}=context;
  for(let n=1;n<context.count;n++){
    const key=sha(readFileSync(join(context.root,"lot-"+String(n).padStart(6,"0"),"receipt.json")));
    if(!versions.has(key))versions.set(key,version);
  }
  // No offer input or write capability. Reconcile all receipts at the latest version.
  const result=await reviewJournal({...context,points,version,baseline:[]});
  return {pin,origin,version,points:points.length,lots:result.lots,totals:result.totals,
    decisionsSha256:sha(JSON.stringify(result.decisions)),imported:false};
}

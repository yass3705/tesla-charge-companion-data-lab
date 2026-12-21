// Append-only, separate history in Data Lab. Never run code from the data branch.
import {execFileSync} from 'node:child_process';
import {mkdtemp,rm,readFile,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {SOURCE,append,plan,read,pendingReviews} from './ev_fr_after.mjs';

const repo='yass3705/tesla-charge-companion-data-lab';
const url='https://github.com/'+repo+'.git';
const check=x=>{if(!x)throw Error('journal integrity or origin check failed')};
const git=(dir,...args)=>execFileSync('git',['-C',dir,...args],{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
const load=async path=>JSON.parse(await readFile(path));
const sha=x=>/^[a-f0-9]{40}$/.test(x);
const scratch=async fn=>{
  const dir=await mkdtemp(join(tmpdir(),'ev-fr-'));
  try{return await fn(dir)}finally{await rm(dir,{recursive:true,force:true})}
};

export async function runJournal({remote,generation,expected,produce,clock=Date.now,limit=3,onRead=async()=>{}}){
  check(/^fr-[a-z0-9-]{8,60}$/.test(generation)&&Number.isInteger(limit)&&limit>0&&limit<=200);
  check(remote===url||remote.startsWith('file:///'));
  const ref='refs/heads/ev-fr-journal/'+generation;
  const tip=dir=>{
    const raw=git(dir,'ls-remote','--refs',remote,ref);
    if(!raw)return null;
    const [id,name]=raw.split(/\s+/);
    check(sha(id)&&name===ref);
    return id;
  };
  async function checkout(dir,base){
    git(dir,'init','-q');
    if(!base)return {state:null,count:0,parent:null};
    git(dir,'fetch','-q','--depth=1',remote,ref);
    check(git(dir,'rev-parse','FETCH_HEAD')===base);
    const paths=git(dir,'ls-tree','-r',base).split('\n');
    check(paths.every(x=>/^100644 blob [0-9a-f]{40}\t(lot-\d{6}\/(receipt|raw)|head)\.json$/.test(x)));
    git(dir,'checkout','-q','--detach',base);
    const head=await load(join(dir,'head.json'));
    check(head.generation===generation&&head.source===SOURCE);
    const restored=await read(dir,generation,expected,head.pin);
    check(paths.length===1+2*restored.count&&restored.count===head.count);
    return restored;
  }
  let base=await scratch(d=>tip(d)),writes=0,recoveryOnly=false;
  for(;writes<limit;writes++){
    const next=await scratch(async dir=>{
      const {state,parent,count}=await checkout(dir,base);
      // A new dispatch starting on outstanding pages drains only those pages.
      if(!writes)recoveryOnly=!!state?.retry.length;
      if((writes&&state?.stop)||(recoveryOnly&&!state.retry.length))return null;
      const request=state?plan(state,clock()):{inventory:true};
      if(!request)return null;
      check(tip(dir)===base);
      const data=await produce(request,count);
      const pin=await append(dir,generation,expected,parent,data);
      const folder='lot-'+String(count).padStart(6,'0');
      await writeFile(join(dir,'head.json'),JSON.stringify({source:SOURCE,generation,count:count+1,pin})+'\n');
      git(dir,'add','--','head.json',folder+'/raw.json',folder+'/receipt.json');
      git(dir,'-c','user.name=Data Lab','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com',
        'commit','-qm','FR journal '+count+' '+pin);
      const commit=git(dir,'rev-parse','HEAD');
      if(base)check(git(dir,'rev-parse','HEAD^')===base);
      git(dir,'push','--quiet','--atomic','--force-with-lease='+ref+':'+(base||''),remote,'HEAD:'+ref);
      return {commit,pin};
    });
    if(!next)break;
    base=next.commit;
    await scratch(async d=>{
      const restored=await checkout(d,base);
      check(restored.parent===next.pin&&tip(d)===base);
      await onRead({...restored,base,root:d});
      console.log('READBACK',restored.count-1,base,next.pin);
    });
  }
  return scratch(async d=>{
    const {state,parent}=await checkout(d,base);
    const reviews=await pendingReviews(d,generation,expected,parent,new Set());
    check(tip(d)===base);
    return {base,writes,verified:state.done.length,remaining:state.queue.length,deferred:state.deferred.length,
            stop:state.stop,reviews:reviews.length};
  });
}

export async function storageCheck(remote,source,generation){
  check(git(source,'rev-parse','HEAD')===SOURCE&&/^fr-synthetic-[0-9]+$/.test(generation));
  globalThis.fetch=()=>{throw Error('no network transport')};
  const {tiles,collect}=await import(join(source,'scripts/ev_provider_inventory.mjs'));
  const {collectMixed}=await import(join(source,'scripts/ev_provider_mixed_segment.mjs'));
  const expected=tiles.map(t=>[t.z,t.x,t.y].join('/'));
  const ids=Array.from({length:201},(_,i)=>String(i+100));
  const wait=async()=>{};
  const edges=node=>({pageInfo:{hasNextPage:false},edges:[{node}]});
  const produce=async request=>{
    if(request.inventory)return scratch(async d=>{
      const proof=await collect(d,tiles,async t=>{
        const list=t===tiles[0]?ids:[];
        return {status:200,tile:{...t,ids:list,pointFeatures:list.map(k=>[k,48,2]),positionConflictCount:0}};
      },wait);
      return {synthetic:true,inventory:await load(join(d,'inventory-v2.json')),proof};
    });
    check(!request.paged.length&&request.group.every(id=>ids.includes(id)));
    let offset=0;
    const startedAt=new Date().toISOString();
    const result=await collectMixed([],request.group,async()=>{
      const data={};
      for(const [i,id] of request.group.slice(offset,offset+5).entries()){
        const connector={pk:'plug'+id,kilowatts:22,standard:{name:'IEC_62196_T2'},
          priceComponents:[{__typename:'ConsumptionRate',formattedValue:'1 EUR'}]};
        data['s'+i]={chargingLocationPk:id,evses:edges({pk:'unit'+id,physicalReference:'FRTEST'+id,
          status:'AVAILABLE',connectors:edges(connector)})};
      }
      offset+=5;
      return {status:200,ms:1,json:{data}};
    },wait);
    return {synthetic:true,request,result,startedAt,endedAt:new Date().toISOString()};
  };
  const args={remote,generation,expected,produce};
  const first=await runJournal({...args,limit:2});
  check(first.verified===200||first.verified===201);
  const last=await runJournal(args);
  check(last.verified===201&&!last.remaining&&!last.deferred&&!last.stop&&last.reviews===2);
  const replay=await runJournal({...args,produce:()=>{throw Error('unexpected call')}});
  check(replay.base===last.base&&replay.writes===0);
  console.log('SYNTHETIC ONLY',JSON.stringify({first,last,replay}));
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  try{
    const env=process.env;
    check(env.GITHUB_REPOSITORY===repo&&env.GITHUB_REF==='refs/heads/main'&&
          env.GITHUB_EVENT_NAME==='workflow_dispatch'&&env.GITHUB_ACTOR==='yass3705'&&
          env.GITHUB_TRIGGERING_ACTOR==='yass3705'&&env.MODE==='verify-storage'&&
          git('.','rev-parse','HEAD')===env.GITHUB_SHA&&git('.','ls-remote',url,'refs/heads/main').split(/\s+/)[0]===env.GITHUB_SHA);
    await storageCheck(url,resolve('historical'),'fr-synthetic-'+env.GITHUB_RUN_ID);
  }catch{console.error('Storage check stopped. No supplier request.');process.exitCode=1}
}

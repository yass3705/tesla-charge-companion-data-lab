// Data Lab only. No network, supplier transport, publication or IRVE import.
import {createHash} from 'node:crypto';
import {mkdir, readFile, writeFile, rename, readdir, mkdtemp, rmdir, lstat} from 'node:fs/promises';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';

export const SOURCE='b9a620d2510b77088d507e34518e44027da2397a';
const encode=x=>Buffer.from(JSON.stringify(x)+'\n');
const sha=b=>createHash('sha256').update(b).digest('hex');
const check=x=>{if(!x)throw Error('unverified FR checkpoint')};
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const time=x=>{check(typeof x==='string'&&/(Z|[+-]\d\d:\d\d)$/.test(x)&&Number.isFinite(Date.parse(x)));return Date.parse(x)};
const unique=ids=>new Set(ids).size===ids.length;
const digit=x=>typeof x==='string'&&/^\d{1,20}$/.test(x);
const name=i=>'lot-'+String(i).padStart(6,'0');
// First interior segments only. Preserve every other inventory observation
// for the national geometry pass, never request a cross-border detail by guess.
export function interior(v){
  const pos=new Map(),bad=new Set();
  for(const tile of Object.values(v.tiles)){
    const seen=new Set();
    for(const [id,lat,lon] of tile.pointFeatures){
      const xy=JSON.stringify([lat,lon]);
      if(!Number.isFinite(lat)||!Number.isFinite(lon)||lat<48.4||lat>49.3||lon<1.5||lon>3.1||
        (pos.has(id)&&pos.get(id)!==xy))bad.add(id);
      seen.add(id);
      pos.set(id,xy);
    }
    for(const id of tile.ids)if(!seen.has(id))bad.add(id);
  }
  return v.allIds.filter(id=>pos.has(id)&&!bad.has(id));
}
function inventory(data,expected){
  const {inventory:v,proof:p}=data;
  check(p.phase==='provider_inventory'&&p.status==='tiles_verified'&&!p.halt&&!p.failed.length&&
        p.publication===false&&p.detailsVerified===0&&p.nationalCoverageValidated===false&&
        v.scope==='provider_inventory_before_irve'&&v.version===2&&v.generatedAt===p.endedAt&&
        time(p.startedAt)<=time(p.endedAt)&&v.tileCount===expected.length&&
        p.expectedTiles===expected.length&&p.verifiedTiles===expected.length&&expected.length===568&&
        unique(expected)&&same(Object.keys(v.tiles).sort(),[...expected].sort()));
  const ids=new Set();
  for(const key of expected){
    const t=v.tiles[key];
    check([t.z,t.x,t.y].join('/')===key&&t.ids.every(digit));
    for(const id of t.ids)ids.add(id);
  }
  check(ids.size&&ids.size===p.rawCandidateIds&&same([...ids].sort(),v.allIds));
  const queue=data.selection==='interior-v1'?interior(v):v.allIds;
  return {queue,...(data.selection?{outsidePilot:v.allIds.length-queue.length}:{}),done:[],attempts:{},deferred:[],retry:[],stop:null,due:0,at:time(p.endedAt)};
}

export function plan(s,now){
  if((s.stop&&!(s.stop==="provider_transport_budget"&&s.retry.length))||now<s.due||now<s.at||!s.queue.length)return null;
  if(s.retry.length)return {paged:s.retry.slice(0,5),group:[]};
  return {paged:[],group:s.queue.slice(0,200)};
}

function nodes(c){
  check(c.pageInfo.hasNextPage===false&&Array.isArray(c.edges));
  const rows=c.edges.map(e=>e.node);
  check(rows.every(r=>r.pk!=null&&String(r.pk))&&unique(rows.map(r=>String(r.pk))));
  return rows;
}

function apply(s,data){
  const {startedAt,endedAt,request,result,quotaUntil,retryAfterUntil}=data;
  const begin=time(startedAt), end=time(endedAt);
  const wanted=plan(s,begin);
  check(wanted&&same(wanted,request)&&end>=begin);
  const ids=[...wanted.paged,...wanted.group];
  const {proof:p,checkpoint:c}=result;
  const ok=c.verified.map(r=>r.id),missing=c.pending.map(r=>r.id);
  check(c.scope==='provider_details_before_irve'&&p.publication===false&&p.requested===ids.length&&
        p.verified===ok.length&&p.pending===missing.length&&p.halt===c.halt&&
        p.resumeNotBeforeUtc===c.resumeNotBeforeUtc&&same([...ok,...missing].sort(),[...ids].sort())&&
        p.realCalls<=60&&Array.isArray(p.attempts));
  for(const row of c.verified){
    check(String(row.detail.chargingLocationPk)===row.id&&time(row.observedAt)>=begin&&time(row.observedAt)<=end);
    for(const e of nodes(row.detail.evses))nodes(e.connectors);
  }
  const codes=p.attempts.map(a=>a.status);
  check(codes.length>0&&codes.every(Number.isInteger));
  const forbidden=codes.findIndex(code=>[401,403,429].includes(code));
  check(forbidden<0||forbidden===codes.length-1);
  if(s.stop==='provider_transport_budget'){
    check(!request.group.length&&request.paged.length>0&&request.paged.every(id=>s.retry.includes(id)));
    s.stop=null;
  }
  s.at=end;
  s.due=Math.max(0,...[quotaUntil,retryAfterUntil,c.resumeNotBeforeUtc].filter(x=>x!=null).map(time));
  if(codes.some(x=>x===401||x===403))s.stop='access';
  else if(codes.includes(429)||c.halt==='provider_wait')s.due=Math.max(s.due,end+900000);
  else if(c.halt)s.stop=c.halt;
  s.done.push(...ok);
  const rejected=new Set(ok);
  for(const {id,reason} of c.pending){
    if(reason==='not_attempted')continue;
    const tries=s.attempts[id]=(s.attempts[id]??0)+1;
    if(tries>=3||!['evse_pages_remaining','local_deadline','provider_wait','provider_transport_unverified'].includes(reason)){
      s.deferred.push(id);rejected.add(id);
    }
  }
  s.queue=s.queue.filter(x=>!rejected.has(x));
  s.retry=s.queue.filter(x=>s.attempts[x]>0);
  check(unique([...s.done,...s.queue,...s.deferred]));
}

function receipt(generation,i,previous,raw,s,diagnostics){
  const event=JSON.parse(raw);
  const audit=diagnostics?{diagnostics,startedAt:event.startedAt??event.proof.startedAt,
    endedAt:event.endedAt??event.proof.endedAt,pause:s.stop??(s.due>s.at?'wait':'none')}: {};
  return {...audit,schema:'fr-history/v1',generation,number:i,source:SOURCE,previous,
          rawSha256:sha(raw),stateSha256:sha(encode(s)),verified:s.done.length,
          remaining:s.queue.length,deferred:s.deferred.length,stop:s.stop,due:s.due,
          publication:false,imported:false};
}

export async function read(root,generation,expected,pin){
  check(/^fr-[a-z0-9-]{8,60}$/.test(generation)&&!(await lstat(root)).isSymbolicLink());
  const dirs=(await readdir(root)).filter(x=>x.startsWith('lot-')).sort();
  let state=null,parent=null;
  for(const [i,d] of dirs.entries()){
    const dir=join(root,d);
    check(d===name(i)&&!(await lstat(dir)).isSymbolicLink());
    for(const f of ['raw.json','receipt.json'])check((await lstat(join(dir,f))).isFile());
    const raw=await readFile(join(dir,'raw.json')),data=JSON.parse(raw);
    if(i===0)state=inventory(data,expected);else apply(state,data);
    const b=await readFile(join(dir,'receipt.json'));
    check(b.equals(encode(receipt(generation,i,parent,raw,state,JSON.parse(b).diagnostics))));
    parent=sha(b);
  }
  check(parent===pin);
  return {state,parent,count:dirs.length};
}

// Call only from private scratch or with synthetic inputs. Previous digest is external.
export async function append(root,generation,expected,pin,data){
  const lock=join(root,'.writer');
  check((await lstat(root)).isDirectory());
  await mkdir(lock,{mode:0o700});
  try{
    const {state,count}=await read(root,generation,expected,pin);
    const {diagnostics,...payload}=data;
    const raw=encode(payload);
    if(count)apply(state,data);
    const next=count?state:inventory(data,expected);
    const b=encode(receipt(generation,count,pin,raw,next,diagnostics));
    const tmp=await mkdtemp(join(root,'.draft-'));
    for(const [file,bytes] of [['raw.json',raw],['receipt.json',b]]){
      await writeFile(join(tmp,file),bytes,{flag:'wx',mode:0o600,flush:true});
    }
    await rename(tmp,join(root,name(count)));
    return sha(b);
  }finally{await rmdir(lock)}
}

// Only references for a separate review. No inferred tariff or deletion operation.
export async function pendingReviews(root,generation,expected,pin,consumed){
  const {count}=await read(root,generation,expected,pin);
  const events=[];
  for(let i=1;i<count;i++){
    const b=await readFile(join(root,name(i),'receipt.json'));
    const id=sha(b);
    if(consumed.has(id))continue;
    const raw=await readFile(join(root,name(i),'raw.json'));
    check(sha(raw)===JSON.parse(b).rawSha256);
    const result=JSON.parse(raw).result;
    if(!result.checkpoint.pending.length&&!result.proof.halt&&result.proof.verified)
      events.push({id,generation,number:i,rawSha256:JSON.parse(b).rawSha256,action:'review-only'});
  }
  if(events.length)await read(root,generation,expected,pin);
  return events;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  try{
    const [root,generation,expected,pin]=process.argv.slice(2);
    const {state:s,count}=await read(root,generation,JSON.parse(await readFile(expected)),pin);
    console.log(JSON.stringify({lots:count-1,verified:s.done.length,pending:s.queue.length,deferred:s.deferred.length,stop:s.stop}));
  }catch{process.exitCode=1}
}

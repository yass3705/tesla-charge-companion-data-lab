import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile,writeFile,mkdtemp,mkdir,rm} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {execFileSync} from 'node:child_process';
import {SOURCE,read,append,plan,pendingReviews} from '../scripts/ev_fr_after.mjs';

const src=resolve(process.env.HISTORY_DIR);
assert.equal(execFileSync('git',['-C',src,'rev-parse','HEAD'],{encoding:'utf8'}).trim(),SOURCE);
globalThis.fetch=()=>{throw Error('network forbidden')};
const {tiles,collect}=await import(join(src,'scripts/ev_provider_inventory.mjs'));
const {collectMixed}=await import(join(src,'scripts/ev_provider_mixed_segment.mjs'));
const noWait=async()=>{};
const gen='fr-synthetic-20261221';
const expected=tiles.map(t=>[t.z,t.x,t.y].join('/'));
const tmp=await mkdtemp(join(tmpdir(),'fr-replay-'));
test.after(()=>rm(tmp,{recursive:true,force:true}));
const ids=Array.from({length:201},(_,i)=>String(i+100));
const proof=await collect(tmp,tiles,async t=>{
  const list=t===tiles[0]?ids:[];
  return {status:200,tile:{...t,ids:list,pointFeatures:list.map(id=>[id,48,2]),positionConflictCount:0}};
},noWait);
const load=async f=>JSON.parse(await readFile(f));
const inventory=await load(join(tmp,'inventory-v2.json'));
const now=Date.parse(proof.endedAt);
const iso=ms=>new Date(ms).toISOString();
const edges=(nodes,more=false)=>({pageInfo:{hasNextPage:more,endCursor:more?'next':null},edges:nodes.map(node=>({node}))});
function site(id,more=false,page=1){
  const port={pk:'c'+id,standard:{name:'IEC_62196_T2'},kilowatts:22,
    priceComponents:[{__typename:'ConsumptionRate',formattedValue:'1 EUR'}],complexPricingDetail:{currency:'EUR',restrictions:[]}};
  return {chargingLocationPk:id,evses:edges([{pk:'e'+id+'_'+page,status:'AVAILABLE',
      physicalReference:'FRTEST'+id,connectors:edges([port])}],more)};
}
async function start(){
  const root=await mkdtemp(join(tmp,'journal-'));
  const pin=await append(root,gen,expected,null,{inventory,proof});
  return {root,pin};
}
async function detail(root,pin,ms,send){
  const {state}=await read(root,gen,expected,pin);
  const request=plan(state,ms);
  let i=0;
  const result=await collectMixed(request.paged,request.group,async (_,vars)=>{
    const keys=request.group.slice(i,i+5);
    i+=5;
    return send?send(keys,vars):{status:200,ms:1,json:{data:Object.fromEntries(keys.map((k,j)=>['s'+j,site(k)]))}};
  },noWait,()=>ms);
  return {request,result,startedAt:iso(ms),endedAt:iso(ms)};
}
function independent(root,pin){
  return JSON.parse(execFileSync(process.execPath,['scripts/ev_fr_after.mjs',root,gen,join(tmp,'expected-tiles.json'),pin]));
}
test('fresh inventory and 200+1, second process, replay, unchanged input, progressive review',async()=>{
  const {root,pin}=await start();
  const one=await detail(root,pin,now);
  const first=await append(root,gen,expected,pin,one);
  assert.equal(independent(root,first).verified,200);
  const [event]=await pendingReviews(root,gen,expected,first,new Set());
  assert.equal(event.action,'review-only');
  await assert.rejects(append(root,gen,expected,pin,one));
  const two=await detail(root,first,now);
  const last=await append(root,gen,expected,first,two);
  assert.deepEqual(independent(root,last),{lots:2,verified:201,pending:0,deferred:0,stop:null});
  assert.deepEqual((await pendingReviews(root,gen,expected,last,new Set([event.id]))).map(x=>x.number),[2]);
  const path=join(root,'lot-000001/raw.json');
  assert.deepEqual(await load(path),one);
  await writeFile(path,'{}');
  await assert.rejects(read(root,gen,expected,last));
});
test('real historical pagination invoked on pending identity only',async()=>{
  const {root,pin}=await start();
  const a=await detail(root,pin,now,keys=>({status:200,ms:1,json:{data:Object.fromEntries(keys.map((k,i)=>['s'+i,site(k,k==='100')]))}}));
  const first=await append(root,gen,expected,pin,a);
  const b=await detail(root,first,now,(_,v)=>({status:200,ms:1,json:{data:{chargingLocation:site(v.pk,!v.after,v.after?2:1)}}}));
  assert.deepEqual(b.request,{paged:['100'],group:[]});
  assert.equal(b.result.checkpoint.pageEvidence[0].pages.length,2);
  const second=await append(root,gen,expected,first,b);
  assert.equal(independent(root,second).verified,200);
});
for(const status of [401,403,429])test('historical stop '+status,async()=>{
  const {root,pin}=await start();
  const a=await detail(root,pin,now,()=>({status,ms:1,responseHeaders:{retryAfter:'1200'}}));
  assert.equal(a.result.proof.realCalls,1);
  if(status===429)a.quotaUntil=iso(now+1800000);
  const tip=await append(root,gen,expected,pin,a);
  const {state}=await read(root,gen,expected,tip);
  assert.equal(plan(state,now+1799999),null);
  if(status===429)assert.ok(plan(state,now+1800000));
  else assert.equal(state.stop,'access');
});
test('partial inventory, concurrent lane, inconsistent identity',async()=>{
  const {root,pin}=await start();
  const other=await mkdtemp(join(tmp,'partial-'));
  await assert.rejects(append(other,gen,expected,null,{inventory,proof:{...proof,status:'incomplete'}}));
  const a=await detail(root,pin,now);
  a.result.checkpoint.verified[0].detail.chargingLocationPk='999';
  await assert.rejects(append(root,gen,expected,pin,a));
  await mkdir(join(root,'.writer'));
  await assert.rejects(append(root,gen,expected,pin,a),{code:'EEXIST'});
});

test('durable Git partitions, independent reader, resume and no-op replay',async()=>{
  const {storageCheck}=await import('../scripts/ev_fr_store.mjs');
  const bare=await mkdtemp(join(tmp,'bare-'));
  execFileSync('git',['init','--bare','-q',bare]);
  await storageCheck('file://'+bare,src,'fr-synthetic-12345678');
});

test('fresh inventory bridge, first batch, process restart, no second inventory',async()=>{
  const {exerciseFresh,supplierGate}=await import('../scripts/ev_fr_fresh.mjs');
  assert.throws(supplierGate,/NO_VERIFIED_ACCESS/);
  const root=await mkdtemp(join(tmp,'fresh-'));
  const bare=join(root,'git');
  execFileSync('git',['init','--bare','-q',bare]);
  let n=0,i=0;
  const config={source:src,root,remote:'file://'+bare,generation:'fr-synthetic-20261221',
    tileReply:t=>{
      const list=n++===0?ids:[];
      return {status:200,tile:{...t,ids:list,pointFeatures:list.map(k=>[k,48,2]),positionConflictCount:0}};
    },
    detailReply:()=>{
      const keys=ids.slice(i,i+5);
      i+=keys.length;
      return {status:200,ms:1,json:{data:Object.fromEntries(keys.map((k,j)=>['s'+j,site(k)]))}};
    }};
  const first=await exerciseFresh({...config,limit:2});
  assert.equal(first.verified,200);
  assert.equal(first.reviews,1);
  const last=await exerciseFresh(config);
  assert.equal(last.verified,201);
  assert.equal(last.reviews,2);
  assert.equal((await exerciseFresh(config)).writes,0);
  assert.deepEqual([n,i],[568,201]);
});

for(const status of [401,403,429])test('fresh inventory stop retained '+status,async()=>{
  const {exerciseFresh}=await import('../scripts/ev_fr_fresh.mjs');
  const root=await mkdtemp(join(tmp,'halt-')),bare=join(root,'git');
  execFileSync('git',['init','--bare','-q',bare]);
  let calls=0;
  const config={source:src,root,remote:'file://'+bare,generation:'fr-synthetic-20261221',
    tileReply:()=>{calls++;return {status,retryAfter:'1200',quotaUntil:now+2400000}},
    detailReply:()=>assert.fail('details forbidden')};
  await assert.rejects(exerciseFresh(config),/inventory stopped/);
  const state=await exerciseFresh(config);
  assert.equal(calls,1);
  assert.equal(state.stop,status===429?'provider_wait':'access');
  if(status===429)assert.ok(state.due>=now+2400000);
});

test('interrupted detail lot: exact impact, sanitized evidence, pause and targeted resume',async()=>{
  const {exerciseFresh}=await import('../scripts/ev_fr_fresh.mjs');
  const root=await mkdtemp(join(tmp,'interrupt-')),bare=join(root,'git');
  execFileSync('git',['init','--bare','-q',bare]);
  const run='fr-synthetic-20261222';
  let tilesSeen=0,calls=0,ms=Date.now()+5000;
  const targets=ids.slice(0,10);
  const config={source:src,root,remote:'file://'+bare,generation:run,clock:()=>ms,
    tileReply:t=>{
      const list=tilesSeen++===0?targets:[];
      return {status:200,tile:{...t,ids:list,pointFeatures:list.map(k=>[k,48,2]),positionConflictCount:0}};
    },
    detailReply:(_,vars)=>{
      calls++;
      if(calls===2)return {status:429,ms:1,responseHeaders:{retryAfter:'1200'},quotaUntil:ms+2400000};
      if(vars.pk){
        assert.ok(targets.slice(5).includes(vars.pk));
        return {status:200,ms:1,json:{data:{chargingLocation:site(vars.pk)}}};
      }
      const data=Object.fromEntries(targets.slice(0,5).map((k,i)=>['s'+i,{...site(k),contact:'excluded-marker'}]));
      return {status:200,ms:1,json:{data},headers:{cookie:'excluded-marker'}};
    }};
  const partial=await exerciseFresh(config);
  assert.equal(partial.verified,5);
  assert.equal(partial.remaining,5);
  const show=file=>execFileSync('git',['-C',bare,'show',partial.base+':lot-000001/'+file+'.json'],{encoding:'utf8'});
  const info=JSON.parse(show('receipt'));
  assert.equal(info.pause,'wait');
  assert.equal(info.diagnostics.http[429],1);
  assert.equal(info.diagnostics.plugs.length,5);
  assert.deepEqual(info.diagnostics.unknownConnectors,targets.slice(5));
  assert.equal(info.due,ms+2400000);
  assert.ok(!show('raw').includes('excluded-marker'));
  ms+=2399999;
  await exerciseFresh(config);
  assert.equal(calls,2);
  ms++;
  const recovered=await exerciseFresh(config);
  assert.equal(recovered.verified,10);
  assert.equal(recovered.remaining,0);
  assert.equal(calls,7);
  assert.equal(tilesSeen,568);
});

test('isolated IRVE decisions preserve earlier offers and never invent a TCC receipt',async()=>{
  const {joinReview}=await import('../scripts/ev_fr_diagnostics.mjs');
  const base={station:'s',evse:'e',connector:'p',operator:'op',site:'site',power:22,standard:'T2',observedAt:iso(now)};
  const p={...base,id:'FR1',country:'FR',identityVerified:true,verifiedAliases:['FR2','FR3']};
  const result=joinReview({version:'synthetic',receipt:'synthetic',baseline:[{id:'keep',price:1}],
    points:[p,{...p,id:'FR3',verifiedAliases:[]},{...p,id:'FR4',standard:'CCS',verifiedAliases:[]}],
    evidence:['FR1','FR2','FR3','FR4','FR5'].map(reference=>({...base,reference}))});
  assert.deepEqual(result.totals,{confirmed:2,ambiguous:1,incompatible:1,absent:1});
  assert.equal(result.decisions[1].alias,'FR2');
  assert.equal(result.after,result.baseline);
  assert.equal(result.tccReceipt,null);
});

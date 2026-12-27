// Electroverse outside France: scope, pacing, refusals and journal, with an invented supplier.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';import os from 'node:os';import path from 'node:path';
import {execFileSync} from 'node:child_process';import {pathToFileURL} from 'node:url';import {gunzipSync} from 'node:zlib';
import * as ev from '../scripts/ev_abroad.mjs';
const config=JSON.parse(fs.readFileSync('config/ev-abroad.json')),transport=fs.readFileSync('scripts/ev_fr_profiles/historical.mjs');
const T0=Date.parse('2026-12-29T10:00:00Z');
const historical=(()=>{
  if(fs.existsSync('historical/scripts'))return path.resolve('historical');
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'historical-')),show=()=>execFileSync('git',['archive',config.source,'scripts'],{maxBuffer:1e9,stdio:['ignore','pipe','ignore']});
  let tar;try{tar=show();}catch{execFileSync('git',['fetch','-q','--depth=1','origin',config.source]);tar=show();}
  execFileSync('tar',['-xf','-','-C',dir],{input:tar});return dir;
})();
const {collectMixed}=await import(pathToFileURL(path.join(historical,'scripts/ev_provider_mixed_segment.mjs')).href);
const small={...config,minSites:1};
// 23 stations around Brussels, one site each; the supplier answers through the collector's own queries.
const stations=Array.from({length:23},(_,i)=>[50.8+i*.01,4.35]);
function supplier(over={}){
  const s={time:T0,tiles:0,details:0,answered:[]};
  s.clock=()=>s.time;s.sleep=async ms=>{s.time+=ms;};
  s.client={reserve:()=>true,
    tileReply:async t=>{s.tiles++;s.time+=400;return over.tile?.(s)??{status:200,tile:{...t,ids:[],pointFeatures:stations.map(([lat,lon],i)=>[String(100+i),lat+.0005,lon]).filter(([,lat,lon])=>{const o=ev.tileOf(lat,lon);return o.x===t.x&&o.y===t.y;}),positionConflictCount:0}};},
    detailReply:async query=>{
      s.details++;s.time+=900;const special=over.detail?.(s);if(special)return special;
      const data=Object.fromEntries([...query.matchAll(/(s\d):\s*chargingLocation\(pk:\s*"(\d+)"/g)].map(([,k,id])=>{s.answered.push(id);return[k,{chargingLocationPk:id,name:'Site '+id,coordinates:{latitude:1,longitude:1},operator:{name:'Op'},
        evses:{pageInfo:{hasNextPage:false,endCursor:'x'},edges:[{cursor:'x',node:{pk:Number(id),physicalReference:'BE*X*'+id,status:'AVAILABLE',connectors:{pageInfo:{hasNextPage:false,endCursor:'x'},edges:[{node:{pk:Number(id)+5000,kilowatts:22,isChargingFree:false,standard:{name:'IEC_62196_T2',humanName:'Type 2'},priceComponents:[],complexPricingDetail:{currency:'EUR',restrictions:[]}}}]}}}]}}];}));
      return{status:200,ms:900,json:{data}};
    }};
  return s;
}
const bare=()=>{process.env.GIT_ALLOW_PROTOCOL='file';const dir=fs.mkdtempSync(path.join(os.tmpdir(),'bare-'));execFileSync('git',['init','--bare','-q',dir]);return pathToFileURL(dir).href;};
async function session(url,s,extra={}){
  const reading='BE-20261229',book=ev.journal(url,reading),state=ev.resumed(book.read()??ev.begin('BE',T0));
  const ask=ev.guarded(s.client,config,s.clock,s.sleep);
  try{return{...await ev.work({state,book,stations,ask,collectMixed,config:small,run:'1',until:s.time+27e5,clock:s.clock,sleep:s.sleep,wait:()=>s.sleep(800),...extra}),calls:ask.state().calls};}finally{book.close();}
}
test('only the reviewed transport, in the countries the owner named',()=>{
  ev.admit(config,transport,T0);
  assert.throws(()=>ev.admit(config,transport+' ',T0),/UNREVIEWED_TRANSPORT/);
  assert.throws(()=>ev.admit({...config,countries:['MA']},transport,T0),/COUNTRY_SCOPE/);
  assert.throws(()=>ev.admit({...config,minIntervalMs:100},transport,T0),/LIMITS/);
  assert.throws(()=>ev.admit(config,transport,Date.parse('2028-02-01')),/EXPIRED/);
});
test('sites near a station of TCC, each once, none with two positions',()=>{
  const tiles=[{pointFeatures:[['1',50,4],['2',50.001,4],['3',50.01,4],['4',50,4],['5',null,null]]},{pointFeatures:[['1',50,4],['4',51,4]]}];
  assert.deepEqual(ev.selectSites(tiles,[[50,4]],150),['1','2']);
});
test('a whole reading: inventory, lots, journal, end',async()=>{
  const url=bare(),s=supplier(),end=await session(url,s);
  assert.equal(end.kind,'finished');assert.equal(end.state.done,23);assert.equal(end.state.selected,23);assert.equal(s.details,5);assert.equal(end.calls,s.tiles+5);
  const book=ev.journal(url,'BE-20261229');
  const raw=JSON.parse(gunzipSync(fs.readFileSync(path.join(book.dir,'lots/00001.json.gz'))));
  assert.equal(raw.verified.length,23);assert.equal(raw.verified[0].detail.operator.name,'Op');assert.equal(Object.keys(book.read().files).length,2);book.close();
});
test('a refusal stops at once and asks for a review; no other country starts',async()=>{
  for(const over of [{tile:()=>({status:403})},{detail:s=>s.details===2?{status:401,ms:1}:null}]){
    const url=bare(),s=supplier(over),end=await session(url,s);
    assert.equal(end.state.stop,'access');assert.ok(s.details<=2);
    const calls=s.tiles+s.details,again=await session(url,s);
    assert.equal(again.kind,'review');assert.equal(s.tiles+s.details,calls);
    assert.equal(ev.choose([end.state],config,s.time).kind,'hold');
  }
});
test('a pause asked by the supplier is respected, then the same sites are asked',async()=>{
  const url=bare(),s=supplier({detail:x=>x.details===2?{status:429,ms:1,responseHeaders:{retryAfter:'3600'},retryAfter:'3600'}:null});
  const end=await session(url,s);assert.equal(end.kind,'wait');assert.ok(end.until>=s.time+3599e3);
  s.time=end.until+1;const after=await session(url,s);assert.equal(after.kind,'finished');assert.equal(after.state.done,23);assert.deepEqual(after.state.reports,[]);
});
test('lost connections: longer and longer pauses, then a review',async()=>{
  const url=bare(),s=supplier({detail:()=>({status:0,ms:45000,transportKind:'network_unverified'})}),pauses=[];
  for(let i=0;i<3;i++){const end=await session(url,s);assert.equal(end.kind,'wait');pauses.push(Math.round((end.until-s.time)/6e4));s.time=end.until+1;}
  assert.deepEqual(pauses,[15,60,240]);
  const last=await session(url,s);assert.ok(last.state.stop||last.state.reports.length);
});
test('France first: the run leaves before its next lot',async()=>{
  const url=bare(),s=supplier(),end=await session(url,s,{yields:()=>s.tiles>0});
  assert.equal(end.kind,'france');assert.equal(s.details,0);assert.equal((await session(url,s)).kind,'finished');
});
test('two runs never write the same reading',async()=>{
  const url=bare(),a=ev.journal(url,'BE-20261229'),b=ev.journal(url,'BE-20261229');
  a.write(ev.begin('BE',T0),'a');assert.throws(()=>b.write(ev.begin('BE',T0),'b'));a.close();b.close();
});
test('unfinished country first, then new ones, then those of last week',()=>{
  const at=(country,startedAt,finishedAt)=>({...ev.begin(country,startedAt),finishedAt});
  assert.deepEqual(ev.choose([],config,T0),{kind:'start',country:'CH'});
  assert.equal(ev.choose([at('CH',T0,T0),at('BE',T0,null)],config,T0).reading,'BE-20261229');
  const all=config.countries.map((c,i)=>at(c,T0+i,T0+i));
  assert.equal(ev.choose(all,config,T0+1e6).kind,'rest');assert.deepEqual(ev.choose(all,config,T0+7*864e5),{kind:'start',country:'CH'});
});
test('a run that vanishes keeps its sites; three times asks for a review',()=>{
  let s={...ev.begin('BE',T0),tiles:1,queue:['1'],claim:{run:'1',at:T0}};
  s=ev.resumed(s);assert.equal(s.stop,null);assert.deepEqual(s.queue,['1']);
  s=ev.resumed({...s,claim:{}});s=ev.resumed({...s,claim:{}});assert.equal(s.stop,'lost_lots');
});

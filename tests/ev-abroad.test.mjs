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
test('unfinished country first, then new ones, then the one read longest ago, without any rest',()=>{
  const at=(country,startedAt,finishedAt)=>({...ev.begin(country,startedAt),finishedAt});
  assert.deepEqual(ev.choose([],config,T0),{kind:'start',country:'CH',since:0});
  assert.equal(ev.choose([at('CH',T0,T0),at('BE',T0,null)],config,T0).reading,'BE-20261229');
  const all=config.countries.map((c,i)=>at(c,T0+i,T0+i));
  assert.deepEqual(ev.choose(all,config,T0+1e6),{kind:'start',country:'CH',since:T0});
  assert.equal(ev.choose([...all,at('CH',T0+99,T0+100)],config,T0+1e6).country,'BE');
});
test('a stopped reading is set aside and never blocks the line; a refusal of the access holds everyone',()=>{
  const at=(country,startedAt,more)=>({...ev.begin(country,startedAt),...more}),all=stop=>config.countries.map((c,i)=>at(c,T0+i,c==='CH'?{stop}:{finishedAt:T0+i}));
  assert.deepEqual(ev.choose([at('CH',T0,{stop:'lost_lots'})],config,T0),{kind:'start',country:'BE',since:0});
  assert.equal(ev.choose(all('too_few_sites'),config,T0+99).country,'CH');
  assert.equal(ev.choose([...all('access'),at('BE',T0+50,{})],config,T0+99).reason,'access');
  assert.equal(ev.choose([at('CH',T0,{due:T0+99})],config,T0).kind,'hold');
});
test('France takes its own turn; its work, its pause or a refusal of its access holds the others',()=>{
  // Three rounds of the line, one day per country: each one comes back in the same order, France included.
  const all=[],order=[];let now=T0,france=T0-1;
  for(let i=0;i<30;i++,now+=864e5){
    const other=ev.choose(all,config,now);
    if(ev.franceIsNext(other,france)){order.push('FR');france=now;}else{order.push(other.country);all.push({...ev.begin(other.country,now),finishedAt:now+1});}
  }
  const round=['CH','BE','IT','ES','GB','DE','NL','LU','PT'];
  assert.deepEqual(order,[...round,'FR',...round,'FR',...round,'FR']);
  const next={kind:'start',country:'BE',since:0};
  for(const kind of ['busy','start','collect'])assert.equal(ev.besideFrance({kind},next).kind,'france');
  assert.equal(ev.besideFrance({kind:'hold',reason:'access'},next).kind,'hold');assert.equal(ev.besideFrance({kind:'wait',until:9},next).kind,'hold');
  for(const kind of ['review','terminal','queued','hold'])assert.equal(ev.besideFrance({kind},next),next);
});
test('too few sites: written, set aside, and nothing more is asked',async()=>{
  const url=bare(),s=supplier(),end=await session(url,s,{config:{...config,minSites:99}});
  assert.equal(end.kind,'stopped');assert.equal(end.state.stop,'too_few_sites');assert.equal(s.details,0);assert.equal((await session(url,s)).kind,'review');
});
test('a run that vanishes keeps its sites; three times asks for a review',()=>{
  let s={...ev.begin('BE',T0),tiles:1,queue:['1'],claim:{run:'1',at:T0}};
  s=ev.resumed(s);assert.equal(s.stop,null);assert.deepEqual(s.queue,['1']);
  s=ev.resumed({...s,claim:{}});s=ev.resumed({...s,claim:{}});assert.equal(s.stop,'lost_lots');
});
test('after a lost connection the chain comes back when the pause ends, never earlier',()=>{
  assert.deepEqual(ev.handover({kind:'relay'},T0),{next:true,wait:120});
  assert.deepEqual(ev.handover({kind:'finished'},T0),{next:true,wait:120});
  assert.deepEqual(ev.handover({kind:'wait',until:T0+9e5},T0),{next:true,wait:930});
  assert.deepEqual(ev.handover({kind:'wait',until:T0+36e5},T0),{next:true,wait:3630});
  for(const end of [{kind:'wait',until:T0+144e5},{kind:'review',reason:'access'},{kind:'stopped'},{kind:'france'}])assert.equal(ev.handover(end,T0).next,false);
});
// Sites of a given number of charging points, answered twelve at a time as the supplier does.
function large(sizes){
  const s={time:T0,calls:0,asked:[]};
  const unit=(id,i)=>({cursor:'c'+i,node:{pk:Number(id)*1000+i,physicalReference:`BE*X*${id}*${i}`,status:'AVAILABLE',connectors:{pageInfo:{hasNextPage:false,endCursor:'x'},
    edges:[{node:{pk:Number(id)*1000+i,kilowatts:22,isChargingFree:false,standard:{name:'IEC_62196_T2',humanName:'Type 2'},priceComponents:[],complexPricingDetail:{currency:'EUR',restrictions:[]}}}]}}});
  const page=(id,from)=>{const to=Math.min(from+12,sizes[id]);return{chargingLocationPk:id,name:'Site '+id,coordinates:{latitude:1,longitude:1},operator:{name:'Op'},
    evses:{pageInfo:{hasNextPage:to<sizes[id],endCursor:'c'+(to-1)},edges:Array.from({length:to-from},(_,k)=>unit(id,from+k))}};};
  s.ask={detail:async(query,vars)=>{
    s.calls++;s.time+=900;s.asked.push(vars?.pk??'group');
    return{status:200,ms:900,json:{data:vars?.pk?{chargingLocation:page(vars.pk,vars.after?Number(vars.after.slice(1))+1:0)}:
      Object.fromEntries([...query.matchAll(/(s\d):\s*chargingLocation\(pk:\s*"(\d+)"/g)].map(([,k,id])=>[k,page(id,0)]))}};
  },state:()=>({refused:false,until:0,calls:s.calls})};
  s.lot=asked=>ev.lot(collectMixed,s.ask,asked,()=>s.time,async()=>{});return s;
}
test('large sites are read to their last charging point, several in one lot of sixty calls',async()=>{
  const sizes={1:5,2:30,3:150,4:800};for(let i=10;i<24;i++)sizes[i]=20;
  const ids=Object.keys(sizes),s=large(sizes),sizeOf={};
  let state=ev.listed(ev.begin('BE',T0),[],ids),lots=0;
  for(;;){
    const next=ev.plan(state,s.time,small);if(next.kind==='finish')break;
    assert.equal(next.kind,'collect');assert(++lots<12);
    const before=s.calls,done=await s.lot(next);assert(s.calls-before<=60);assert.equal(done.result.proof.realCalls,s.calls-before);
    for(const row of done.result.checkpoint.verified){
      const pks=row.detail.evses.edges.map(e=>e.node.pk);assert.equal(new Set(pks).size,pks.length);assert.equal(row.detail.operator.name,'Op');sizeOf[row.id]=pks.length;
    }
    state=ev.settle(state,next,done,s.time);
  }
  // 800 charging points need 67 answers, more than the sixty of one lot: reported, never half read.
  assert.deepEqual(state.reports.map(r=>[r.id,r.reason]),[['4','page_budget']]);
  delete sizes[4];assert.deepEqual(sizeOf,sizes);
  assert.deepEqual([state.queue,state.paged,state.long,lots<=5],[[],[],[],true]);
});
test('a site with more pages is not counted as a failure, a lost page is',()=>{
  const c=(pending,verified=[])=>({result:{checkpoint:{verified,pending,halt:null},proof:{realCalls:1,publication:false,attempts:[{status:200}]}}});
  let s={...ev.listed(ev.begin('BE',T0),[],['1','2']),attempts:{1:2}};
  s=ev.settle(s,{paged:[],group:['1','2']},c([{id:'1',reason:'evse_pages_remaining'},{id:'2',reason:'provider_site_graphql_error'}]),T0);
  assert.deepEqual([s.paged,s.attempts,s.reports],[['1'],{2:1},[]]);
  s=ev.settle(s,{paged:['1'],group:['2']},c([{id:'1',reason:'page_budget'},{id:'2',reason:'provider_site_graphql_error'}]),T0);
  assert.deepEqual([s.paged,s.long,s.reports],[['1'],['1'],[]]);
  const next=ev.plan(s,T0,small);assert.deepEqual([next.paged,next.group],[[],['2']]);
});
test('a reading already begun takes back the large sites it had given up',()=>{
  const old={...ev.listed(ev.begin('BE',T0),[],['1','2','3','4']),queue:['4'],paged:['4'],reports:[{id:'1',reason:'page_budget',attempts:1},{id:'2',reason:'evse_pages_remaining',attempts:3},{id:'3',reason:'provider_site_graphql_error',attempts:3}],attempts:{1:1,2:3,3:3}};
  delete old.long;const s=ev.reopened(old);
  assert.deepEqual([s.queue,s.paged,s.long,s.reports.map(r=>r.id),s.attempts],[['4','1','2'],['4','1','2'],['1'],['3'],{3:3}]);
  assert.equal(ev.reopened(s),s);const closed={...old,finishedAt:T0};assert.equal(ev.reopened(closed),closed);
});
// A supplier that gives 10,000 sites per tile at most, as the real one does.
const crowd=n=>Array.from({length:n},(_,i)=>[String(1000+i),51.2+(i%160)*.0025,-.69+Math.floor(i/160)*.0045]);
function capped(all,limit=10000){
  const at=(lat,lon,z)=>{const r=lat*Math.PI/180,n=2**z;return[Math.floor((lon+180)/360*n),Math.floor((1-Math.asinh(Math.tan(r))/Math.PI)/2*n)];},asked=[];
  return{asked,tile:async t=>{asked.push(t);const list=all.filter(([,a,b])=>{const[x,y]=at(a,b,t.z);return x===t.x&&y===t.y;}).slice(0,limit);
    return{status:200,tile:{...t,ids:list.map(x=>x[0]),pointFeatures:list}};},state:()=>({refused:false,until:0})};
}
test('a full tile is asked again in four, until no site is missing',async()=>{
  const all=crowd(24000),tiles=ev.tilesFor(all.map(x=>[x[1],x[2]])),s=capped(all),found=await ev.inventory(s,tiles);
  assert.equal(found.ok,true);assert.equal(new Set(found.tiles.flatMap(t=>t.pointFeatures.map(x=>x[0]))).size,24000);
  assert.ok(s.asked.some(t=>t.z>9)&&s.asked.every(t=>t.z<=14&&!('parent' in t)));
  const calm=capped(crowd(9000));await ev.inventory(calm,tiles);assert.equal(calm.asked.length,tiles.length);
});
test('quarters that lose the sites of their tile stop the list',async()=>{
  const all=crowd(12000),s=capped(all),tile=s.tile,found=await ev.inventory({...s,tile:async t=>{const r=await tile(t);if(t.z>9)r.tile.pointFeatures=r.tile.pointFeatures.slice(0,50);return r;}},ev.tilesFor([[51.3,-.4]]));
  assert.equal(found.ok,false);assert.match(found.status,/^quarters /);
});
test('one site read at two scales keeps its position',()=>{
  assert.deepEqual(ev.selectSites([{pointFeatures:[['1',50,4]]},{pointFeatures:[['1',50.0001,4.0001]]}],[[50,4]],150),['1']);
});
test('a finished reading with a cut list asks only its missing sites, before the other countries',async()=>{
  const url=bare(),s=supplier();let limit=20;
  const reply=s.client.tileReply;s.client.tileReply=async t=>{const r=await reply(t);r.tile.pointFeatures=r.tile.pointFeatures.filter(x=>Number(x[0])<100+limit);return r;};
  const first=await session(url,s);assert.equal(first.state.done,20);
  const asked=s.answered.length,again={...config,widen:['BE-20261229']};limit=99;
  assert.deepEqual(ev.choose([first.state,{...ev.begin('DE',T0+9),tiles:1,queue:['1']}],again,s.time),{kind:'continue',reading:'BE-20261229',country:'BE'});
  assert.equal(ev.choose([first.state,{...ev.begin('DE',T0+9),tiles:1,queue:['1'],due:s.time+9e5}],again,s.time).kind,'hold');
  const open=ev.widen(first.state,again,s.time);assert.equal(open.finishedAt,null);
  const end=await session(url,s,{state:open});
  assert.equal(end.kind,'finished');assert.deepEqual([end.state.done,end.state.selected],[23,23]);
  assert.deepEqual(s.answered.slice(asked).sort(),['120','121','122']);assert.equal(ev.widen(end.state,again,s.time),end.state);
});

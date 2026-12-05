import test from 'node:test';
import assert from 'node:assert/strict';
import {decodeInventoryTile} from '../scripts/lib/electroverse_inventory_tile.mjs';
import {collectPrejoin,newState} from '../scripts/electroverse_prejoin_details.mjs';

const v=(x)=>{const a=[];do{a.push(x%128+(x>=128?128:0));x=Math.floor(x/128)}while(x);return Buffer.from(a);};
const f=(i,w,b)=>Buffer.concat([v(i*8+w),...(w===2?[v(b.length),b]:[v(b)])]);
const text=(i,s)=>f(i,2,Buffer.from(s));
const p=(...a)=>Buffer.concat(a.map(v));
const layer=(fs,vals=['2937266','9'])=>f(3,2,Buffer.concat([text(1,'hits'),...fs.map(x=>f(2,2,x)),text(3,'_id'),...vals.map(x=>f(4,2,text(1,x))),f(5,0,4096)]));
const point=(i,x,y)=>Buffer.concat([f(2,2,p(0,i)),f(3,0,1),f(4,2,p(9,x,y))]);
const withoutGeometry=(i)=>Buffer.concat([f(2,2,p(0,i)),f(3,0,1)]);
const tile={z:9,x:262,y:182};

test('tile retains provider identity and position before any IRVE data is loaded',()=>{
 const r=decodeInventoryTile(layer([point(0,100,200),withoutGeometry(1)]),tile);
 assert.deepEqual(r.ids,['2937266','9']);
 assert.equal(r.pointFeatures[0][0],'2937266');assert.ok(Number.isFinite(r.pointFeatures[0][1]));
 assert.deepEqual(r.pointFeatures[1],['9',null,null]);
 assert.throws(()=>decodeInventoryTile(Buffer.from([26,99]),tile),/size/);
});
test('conflicting point positions do not fabricate an average or remove a provider ID',()=>{
 const r=decodeInventoryTile(layer([point(0,100,200),point(0,102,200)]),tile);
 assert.deepEqual(r.pointFeatures,[['2937266',null,null]]);
 assert.equal(r.positionConflictCount,1);
});
const pk='2937266';const inv={scope:'provider_inventory_before_irve',allIds:['19',pk]};
const evse=(id,ref)=>({node:{pk:id,physicalReference:ref,connectors:{edges:[{node:{pk:100+id,kilowatts:22}}]}}});
function response(pk,hasNextPage,endCursor,edges){
 return {status:200,json:{data:{chargingLocation:{chargingLocationPk:pk,evses:{edges,pageInfo:{hasNextPage,endCursor}}}}}};
}
test('not-yet-mapped ALDI is selected, and only complete pages establish a last-good detail',async()=>{
 const state=newState(), calls=[],pages=[response(pk,true,'opaque01',[evse(1,'FR*ALN*E25012012*1*1')]),
    response(pk,false,null,[evse(2,'FR*ALN*E25012012*1*2')])];
 const run=()=>collectPrejoin({inventory:inv,state,cap:1,priority:[pk],request:async(q,p)=>{calls.push(p);return pages.shift();}});
 assert.equal((await run()).completed,0);
 assert.equal(state.locations[pk].lastGood,null);
 assert.equal((await run()).completed,1);
 assert.deepEqual(calls.map(x=>[x.pk,x.after]),[[pk,null],[pk,'opaque01']]);
 assert.equal(state.locations[pk].lastGood.points.length,2);
 assert.equal(state.publication,false);
});
test('429 obeys Retry-After even when longer than the coded default',async()=>{
 const state=newState(), now=Date.parse('2026-12-05T17:00:00Z');let calls=0;
 const opt={inventory:inv,state,cap:2,now,request:async()=>{calls++;return{status:429,responseHeaders:{retryAfter:'7200'}};}};
 assert.equal((await collectPrejoin(opt)).attempts,1);
 assert.equal((await collectPrejoin({...opt,now:now+60_000})).attempts,0);
 assert.equal(calls,1);assert.equal(state.providerCooldownUntil,'2026-12-05T19:00:00.000Z');
});
test('repeating a cursor or substituting a station cannot qualify incomplete details',async()=>{
 const state=newState(), calls=[response(pk,true,'dupe',[evse(1,'X')]),response(pk,true,'dupe',[evse(2,'Y')]),
   response('999',false,null,[evse(1,'X')])];
 const opts={inventory:inv,state,cap:1,priority:[pk],request:async()=>calls.shift()};
 await collectPrejoin(opts);await collectPrejoin(opts);
 assert.equal(state.locations[pk].lastAttempt,'pagination_conflict');assert.equal(state.locations[pk].lastGood,null);
 await collectPrejoin({...opts,now:Date.now()+86_400_010});
 assert.equal(state.locations[pk].lastAttempt,'detail_not_verified');assert.equal(state.locations[pk].lastGood,null);
});

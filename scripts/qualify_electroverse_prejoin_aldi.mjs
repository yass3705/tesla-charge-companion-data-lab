import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {decodeInventoryTile} from './lib/electroverse_inventory_tile.mjs';
import {DirectElectroverseClient} from './lib/electroverse_direct_client.mjs';
import {collectPrejoin,newState} from './electroverse_prejoin_details.mjs';
const tile={z:9,x:262,y:182},pk='2937266';
const client=new DirectElectroverseClient({timeoutMs:15000});
const r=await fetch(`https://api.electroverse.com/rest/locations/tiles/elastic/${tile.z}/${tile.x}/${tile.y}`,
  {headers:client.headers(),signal:AbortSignal.timeout(20000)});
assert.equal(r.status,200,'provider tile call blocked, no retry');
const tileBytes=Buffer.from(await r.arrayBuffer());
assert.ok(tileBytes.length<15_000_000);
const source=decodeInventoryTile(tileBytes,tile);
const match=source.pointFeatures.find(r=>r[0]===pk);
assert.ok(match&&match[1]!==null&&match[2]!==null,'the raw inventory must include identifiable ALDI before lookup');
const state=newState();let calls=0,persisted;
const result=await collectPrejoin({inventory:{scope:'provider_inventory_before_irve',allIds:source.ids},state,
  cap:1,priority:[pk],request:async(q,p)=>{calls++;assert.equal(p.pk,pk);return client.request(q,p,{attempts:1});},
  checkpoint:async doc=>{persisted=structuredClone(doc);}});
assert.equal(calls,1);assert.equal(result.completed,1,'provider detail did not produce a complete page');
assert.equal(persisted.publication,false);
const points=persisted.locations[pk].lastGood.points;
assert.deepEqual(points.map(e=>e.physicalReference).sort(),['FR*ALN*E25012012*1*1','FR*ALN*E25012012*1*2']);
assert.equal(points.flatMap(e=>e.connectors).filter(c=>c.kilowatts===22).length,2);
const receipt={qualified:true,scope:persisted.scope,observationAt:persisted.locations[pk].lastGood.observedAt,tile,
  tileSha256:createHash('sha256').update(tileBytes).digest('hex'),pointCount:source.ids.length,pk,detailCalls:calls,
  latitude:match[1],longitude:match[2],publication:false,
  points:points.map(e=>({physicalReference:e.physicalReference,connectors:e.connectors.map(c=>({id:c.pk,kilowatts:c.kilowatts}))}))};
await fs.mkdir('diagnostic',{recursive:true});await fs.writeFile('diagnostic/electroverse-prejoin-receipt.json',JSON.stringify(receipt,null,2)+'\n');
console.log(JSON.stringify({qualified:receipt.qualified,scope:receipt.scope,points:receipt.points.length}));

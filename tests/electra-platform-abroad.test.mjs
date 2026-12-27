// The weekly Electra reading also keeps the other countries, without one more request and without changing France.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';import os from 'node:os';import path from 'node:path';import zlib from 'node:zlib';
import {execFileSync,spawnSync} from 'node:child_process';
import {widen} from '../scripts/electra_platform_abroad.mjs';
const REF=/"source":"FR:electra_platform"[^}]*"ref":"([0-9a-f]{40})"/.exec(fs.readFileSync('.github/workflows/v9-scheduled.yml','utf8'))[1];
const show=file=>{try{return execFileSync('git',['show',REF+':'+file],{encoding:'utf8',maxBuffer:1e8,stdio:['ignore','pipe','ignore']});}
  catch{execFileSync('git',['fetch','-q','--depth=1','origin',REF]);return execFileSync('git',['show',REF+':'+file],{encoding:'utf8',maxBuffer:1e8});}};
const collector=show('scripts/electra_france_platform_snapshot.mjs');
const FETCH=`let calls=0;process.on('exit',()=>require('fs').writeFileSync(process.env.CALLS,String(calls)));
global.fetch=async(_u,o)=>{calls++;const offset=JSON.parse(o.body).variables.offset,total=250;
 const countries=['FR','DE','UK','NL','MA'];
 const items=Array.from({length:Math.min(100,total-offset)},(_,i)=>{const n=offset+i;return{id:process.env.TWICE&&n===249?'loc-1':'loc-'+n,name:'L'+n,country:countries[n%5],
  coordinates:{latitude:48.8,longitude:2.3},connectorTypes:['CCS'],maxPower:50000,cpo:{name:'Fixture'},operator:{name:'Fixture'},evses:[{id:'e'+n,evseId:'FR*FIX*E'+n,status:'AVAILABLE'}],
  chargeTariffs:[{chargeTariffId:'t',currency:'EUR',elements:[{restrictions:{},priceComponents:[{type:'ENERGY',price:0.4}]}]}]}});
 return{status:200,text:async()=>JSON.stringify({data:{locations:{totalCount:total,items}}})};};`;
function run(source,env={}){
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'electra-')),at=n=>path.join(dir,n);
  fs.writeFileSync(at('c.mjs'),source);fs.writeFileSync(at('f.cjs'),FETCH);fs.mkdirSync(at('batches'));
  const row=Array(9).fill(null);row[8]=[[null,'IRVE · CCS','DC',50,null,null,Array.from({length:50},(_,i)=>'FR*FIX*E'+i*5)]];
  fs.writeFileSync(at('n.gz'),zlib.gzipSync(JSON.stringify([row])));
  fs.writeFileSync(at('a.json'),JSON.stringify({schemaVersion:1,status:'curated_location_associations',batch:'base',associations:[]}));
  fs.writeFileSync(at('v.json'),JSON.stringify({schemaVersion:1,verifiedLinks:[]}));
  const done=spawnSync(process.execPath,['--require',at('f.cjs'),at('c.mjs'),at('out'),at('n.gz'),at('a.json'),at('batches'),at('v.json')],{cwd:dir,encoding:'utf8',env:{...process.env,TCC_ELECTRA_ABROAD:at('abroad'),CALLS:at('calls'),...env}});
  const lines=n=>fs.existsSync(at('abroad/'+n))?zlib.gunzipSync(fs.readFileSync(at('abroad/'+n))).toString().trim().split('\n').map(x=>JSON.parse(x)):null;
  const france=fs.existsSync(at('out/source-locations.json.gz'))?JSON.parse(zlib.gunzipSync(fs.readFileSync(at('out/source-locations.json.gz')))).locations:null;
  const manifest=fs.existsSync(at('abroad/manifest.json'))?JSON.parse(fs.readFileSync(at('abroad/manifest.json'))):null;
  return{done,lines,france,manifest,calls:Number(fs.readFileSync(at('calls'),'utf8')),names:fs.existsSync(at('abroad'))?fs.readdirSync(at('abroad')).sort():[]};
}
test('same requests and same French places; the other countries are kept apart',()=>{
  const before=run(collector),after=run(widen(collector));
  assert.equal(after.calls,before.calls);assert.deepEqual(after.france,before.france);assert.equal(after.france.length,50);
  assert.deepEqual(after.names,['DE.ndjson.gz','GB.ndjson.gz','NL.ndjson.gz','manifest.json']);
  assert.equal(after.lines('DE.ndjson.gz').length,50);assert.ok(after.lines('GB.ndjson.gz').every(x=>x.country==='UK'));
  assert.deepEqual(after.manifest.counts,{DE:50,GB:50,NL:50,MA:50});
  assert.equal(after.manifest.coverage.pagesRead,3);assert.equal(after.manifest.coverage.uniqueLocations,250);assert.deepEqual(after.manifest.duplicatedIds,[]);
});
test('a list that moves during the reading is described, for the reader to judge',()=>{
  const {done,manifest}=run(widen(collector),{TWICE:'1'});
  assert.notEqual(done.status,0);assert.equal(manifest.coverage.duplicates,1);assert.deepEqual(manifest.duplicatedIds,['loc-1']);
});
test('a collector that changed is left alone',()=>assert.throws(()=>widen(collector.replace('let duplicateIds=0;','')),/collector changed/));

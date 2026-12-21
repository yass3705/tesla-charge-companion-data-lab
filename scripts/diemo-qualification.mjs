import fs from 'node:fs';
import zlib from 'node:zlib';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url);
const bytes=fs.readFileSync('identity.json');
assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),'efdfc17752684b16243689f9c828596ff4c89dac09aa3a4265f78f77a9dfe334');
const patch=JSON.parse(bytes);
const dir='runtime/data/v9/switzerland-static/';
const hashes=JSON.parse(fs.readFileSync('data-manifest.json')).files;
function read(file){
 const b=fs.readFileSync(file);
 assert.equal(crypto.createHash('sha256').update(b).digest('hex'),hashes[file]);
 return b;
}
assert.equal(crypto.createHash('sha256').update(read('runtime/data/v9/switzerland-offers.json')).digest('hex'),patch.offersSha);
const source=fs.readFileSync('runtime-owned/assets/v9/adapters/national-compact.js','utf8');
const token='evses.push({id:cfgId,';
const target='evses.push({...(isCh&&c[7]?.source==="DIEMO"&&c[7].id===cfgId?{identityObservation:c[7]}:{}),id:cfgId,';
assert(source.includes(token));
fs.writeFileSync('before.cjs',source);
fs.writeFileSync('after.cjs',source.replace(token,target));
const before=require('./before.cjs'),after=require('./after.cjs');
const options={countryCode:'CH',sourceId:'switzerland'};
const found=new Set();
const map=new Map(Object.values(patch.identityObservations).map(x=>[x.station+'|'+x.rawId,x]));
const norm=s=>s.toUpperCase().replace(/[^A-Z0-9]/g,'');
const lookup=new Map();
for(const x of map.values()){
 const k=x.station+'|'+norm(x.rawId);
 assert(!lookup.has(k));lookup.set(k,x);
}
fs.mkdirSync('tiles');
const manifest=JSON.parse(read(dir+'manifest.json'));
let stations=0;
for(const file of [...manifest.tiles.map(t=>t.file),manifest.allFile].filter(Boolean)){
 const base=read(dir+file);
 const rows=JSON.parse(zlib.gunzipSync(base));
 let seen=0;
 for(const row of rows){
   const prior=before.normalizeRow(row,options);
   for(const c of row[8]){
     const key=row[0]+'|'+norm(c[0]),x=lookup.get(key);
     if(!x)continue;
     assert.equal(c[2],x.current);assert.equal(c[3],x.power);assert.equal(c.length,7);
     c.push({source:'DIEMO',id:c[0],rawId:x.rawId,observedAt:patch.receipt.sourceRetrievedAt,artifactId:17095146676});
     if(file!==manifest.allFile){assert(!found.has(key));found.add(key)}
     seen++;
   }
   const next=after.normalizeRow(row,options);
   for(const e of next.evses)if(e.identityObservation){
     assert.equal(e.id,e.identityObservation.id);delete e.identityObservation;
   }
   assert.deepEqual(next,prior);
   stations++;
 }
 if(seen)fs.writeFileSync('tiles/'+file,zlib.gzipSync(JSON.stringify(rows)));
 if(file===manifest.allFile)assert.equal(seen,11258);
}
console.log('APPLIED',found.size,stations);
assert.equal(found.size,11258);

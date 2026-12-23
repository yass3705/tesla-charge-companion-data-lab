// Narrow admission of a verified price when EV source availability is UNKNOWN.
// Independent signed national public/administrative activity, never live availability.
import assert from 'node:assert/strict';
import {readFileSync as read} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {gunzipSync} from 'node:zlib';
export const UNKNOWN_POLICY='tcc/ev-fr-unknown-national-active-exact/v1';
export const NATIONAL_FILES={
  all:'runtime/data/v9/france-static/all.json.gz',
  access:'runtime/data/v9/france-static/manifest.json',
  dynamic:'runtime/data/v9/france-irve-dynamic-status.json.gz',
  receipt:'snapshot-inputs/FR/irve-renewal.json'
};
const hash=x=>createHash('sha256').update(x).digest('hex');
const norm=x=>String(x??'').toUpperCase().replace(/[^A-Z0-9]/g,'');
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
export function createUnknownNationalProof({receipt,manifest,dynamic,stations,hashes}){
  assert(receipt?.state==='accepted'&&receipt.source==='FR:irve_national'&&receipt.publication===false);
  assert(manifest?.dataset==='france-irve-static-v9'&&manifest.allSha256===receipt.allSha256&&hashes.all===receipt.allSha256&&hex(manifest.sourceSha256));
  assert(manifest.sourceRetrievedAt===receipt.sourceRetrievedAt&&dynamic?.generatedAt===receipt.sourceRetrievedAt&&dynamic.country==='FR');
  assert(hashsesValid(hashes)&&hashes.dynamic===receipt.dynamicSha256);
  assert(Array.isArray(dynamic.enServicePdcIds)&&Array.isArray(dynamic.records)&&dynamic.states?.en_service===dynamic.enServicePdcIds.length&&dynamic.matchedPdc===receipt.dynamicMatchedPdc&&dynamic.enServicePdcIds.length+dynamic.records.length===dynamic.matchedPdc);
  assert(manifest.siteAccess&&typeof manifest.siteAccess==='object'&&!Array.isArray(manifest.siteAccess));
  const owners=new Map(),active=new Map(),rejected=new Set();
  for(const row of stations){
    assert(Array.isArray(row)&&Array.isArray(row[8]));
    const station=String(row[0]);
    for(const group of row[8])for(const id of group[6]??[]){
      const k=norm(id),o=owners.get(k)??{sites:new Set(),ids:new Set()};
      o.sites.add(station);o.ids.add(String(id));owners.set(k,o);
    }
  }
  for(const p of dynamic.enServicePdcIds){const k=norm(p);active.set(k,(active.get(k)??0)+1);}
  for(const r of dynamic.records)rejected.add(norm(r.id_pdc_itinerance));
  return function(pdc,site,sourceStatus){
    if(sourceStatus!=='UNKNOWN')return null;
    const k=norm(pdc),owner=owners.get(k),id=String(site??'');
    if(!/^FR[A-Z0-9]+$/.test(k)||owner?.sites.size!==1||owner.ids.size!==1||!owner.sites.has(id)||
       manifest.siteAccess[id]!=='open'||active.get(k)!==1||rejected.has(k))return null;
    return {schema:UNKNOWN_POLICY,pdc:k,stationId:id,sourceStatus:'UNKNOWN',
      nationalState:'en_service',siteAccess:'open',availabilityInferred:false,
      nationalRun:receipt.runId,nationalRetrievedAt:receipt.sourceRetrievedAt,
      rawStaticSha256:manifest.sourceSha256,allSha256:hashes.all,staticManifestSha256:hashes.access,
      dynamicSha256:hashes.dynamic,receiptSha256:hashes.receipt};
  };
}
function hashsesValid(hashes){return Object.values(NATIONAL_FILES).length===4&&['all','access','dynamic','receipt'].every(k=>hex(hashes[k]));}
export function loadUnknownNationalProof(base){
  const m=read(join(base,'data-manifest.json')),pointer=JSON.parse(read(join(base,'current.json')));
  assert.equal(hash(m),pointer.manifestSha256);
  const files=JSON.parse(m).files,hashes={},data={};
  for(const [k,path] of Object.entries(NATIONAL_FILES)){
    const b=read(join(base,path)); hashes[k]=hash(b);assert.equal(hashes[k],files[path],path);
    data[k]=JSON.parse(k==='all'||k==='dynamic'?gunzipSync(b):b);
  }
  return createUnknownNationalProof({receipt:data.receipt,manifest:data.access,dynamic:data.dynamic,stations:data.all,hashes});
}

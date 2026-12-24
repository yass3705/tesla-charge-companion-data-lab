import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import gzip from 'node:zlib';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'zew-rehearse-'));
try{
 const preload=path.join(dir,'mock.mjs');
 fs.writeFileSync(preload,`import fs from 'node:fs';
globalThis.fetch=async (url)=>{
 const u=String(url); fs.appendFileSync(process.env.TEST_JOURNAL,u+'\\n');
 if(u.includes('tabular-api.data.gouv.fr')){
  const rows=u.includes('1189bf16')?[1,2,3].map(i=>({id_station_local:'ZW'+i,id_station_itinerance:'FRZW'+i,id_pdc_itinerance:'FRZWE'+i,nom_station:'Example '+i})):[];
  return new Response(JSON.stringify({data:rows,meta:{total:rows.length}}),{status:200});
 }
 if(u.includes('ZW1/company'))return new Response(JSON.stringify({name:'Example',visitor_stripe:true,json_ttc_price_for_legal_compliance:{per_kwh_price:0.4}}),{status:200});
 if(u.includes('ZW2/company'))return new Response('rate limit',{status:429,headers:{'Retry-After':'3600'}});
 throw new Error('Unexpected request');
};`.replaceAll('\\\\\\\\n','\\\\n'));
 const cp=spawnSync(process.execPath,['--import',preload,'scripts/zewatt/extract_zewatt_france.mjs','--concurrency','1','--out',path.join(dir,'out.gz'),'--summary',path.join(dir,'summary.json')],{encoding:'utf8',env:{...process.env,TEST_JOURNAL:path.join(dir,'journal')}});
 assert.equal(cp.status,0,cp.stderr);
 const result=JSON.parse(gzip.gunzipSync(fs.readFileSync(path.join(dir,'out.gz'))));
 assert.equal(result.summary.companyOk,1);
 assert.equal(result.summary.companyErrors,1);
 assert.equal(result.summary.companyNotAttempted,1);
 assert.deepEqual(result.summary.providerStop,{status:429,retryAfterSeconds:3600});
 const calls=fs.readFileSync(path.join(dir,'journal'),'utf8').trim().split('\n');
 assert.equal(calls.filter(x=>x.includes('ZW2/company')).length,1);
 assert.equal(calls.filter(x=>x.includes('ZW3/company')).length,0);
 console.log('429 stops subsequent requests, valid completed observations remain: PASS');
}finally{fs.rmSync(dir,{recursive:true,force:true});}

import fs from 'node:fs/promises';
import { DirectElectroverseClient } from './lib/electroverse_direct_client.mjs';
import { rateLimitPlan } from './lib/electroverse_rate_limit_guard.mjs';
import { query,reconcile } from './ev_provider_batch.mjs';
const [, , shard,out]=process.argv;
const row=JSON.parse(await fs.readFile(shard,'utf8'));
if(!Array.isArray(row)||row.length!==100||!row.includes('2937266'))throw Error('wrong shard');
const ids=row.slice(-5);
if(ids.includes('2937266'))throw Error('pilot duplicate');
const client=new DirectElectroverseClient({timeoutMs:15000});
const r=await client.request(query(ids),{}, {attempts:1});
const p=reconcile(ids,r);
const observed=Date.now();
let resumeNotBeforeUtc=null;
if(p.halt==='provider_wait'){
  const header=r.responseHeaders?.retryAfter;
  const server=typeof header==='string'&&/^\d{1,8}$/.test(header)?observed+Number(header)*1000:Date.parse(header);
  const local=Date.parse(rateLimitPlan(r,'provider_batch',observed).resumeNotBeforeUtc);
  resumeNotBeforeUtc=new Date(Math.max(local,Number.isFinite(server)?server:0)).toISOString();
}
const verifiedConnectors=p.verified.flatMap(x=>x.detail.evses.edges.flatMap(e=>e.node.connectors.edges.map(c=>c.node)));
const proof={httpStatus:r.status,elapsedMs:r.ms,requests:1,attempted:ids.length,verified:p.verified.length,
  explicitPrices:verifiedConnectors.filter(x=>x.isChargingFree===true||x.priceComponents?.length||x.complexPricingDetail?.restrictions?.length).length,
  pendingReasons:p.pending.map(x=>x.reason),halt:p.halt,resumeNotBeforeUtc,publication:false};
await fs.writeFile(out,JSON.stringify(proof)+'\n');
console.log(JSON.stringify(proof));
if(p.halt||!p.verified.length)process.exitCode=2;

/** Run one verified provider queue shard, preserving unverified sites for retry. */
import fs from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { setTimeout as sleep } from 'node:timers/promises';
import { newState,collectPrejoin } from './electroverse_prejoin_details.mjs';
import { DirectElectroverseClient } from './lib/electroverse_direct_client.mjs';

const read=async p=>JSON.parse(await fs.readFile(p,'utf8'));
const sha=b=>createHash('sha256').update(b).digest('hex');
const ok=(v,m)=>{if(!v)throw Error(m)};
const atomic=async(p,v)=>{await fs.writeFile(p+'.partial',JSON.stringify(v)+'\n',{mode:0o600});await fs.rename(p+'.partial',p+'');};
export async function run({queue,out,part,cap,priority=[],request,now=Date.now(),pause=()=>sleep(750),resumeNotBeforeUtc=null}) {
 const manifest=await read(join(queue,'manifest.json'));
 ok(manifest.scope==='provider_candidates_before_irve' && manifest.publication===false,'queue_scope');
 ok(Number.isInteger(part)&&part>=0&&Number.isInteger(cap)&&cap>=1&&cap<=6,'pilot_budget');
 const row=manifest.batches.find(x=>x.index===part);
 ok(row,'unknown_shard');
 const raw=await fs.readFile(join(queue,'part-'+String(part).padStart(6,'0')+'.json'));
 const ids=JSON.parse(raw);
 ok(sha(raw)===row.sha256 && row.count===ids.length && ids.every(id=>typeof id==='string' && /^\d{1,20}$/.test(id)) && new Set(ids).size===ids.length,
    'shard_integrity');
 await fs.mkdir(out,{recursive:true,mode:0o700});
 const path=join(out,'checkpoint.json');
 const ref={inventorySha256:manifest.inventorySha256,partSha256:row.sha256,part};
 let state=newState();
 try {
  const prior=await read(path);
  ok(JSON.stringify(prior.ref)===JSON.stringify(ref) && Object.keys(prior.state.locations).every(i=>ids.includes(i)),'checkpoint_origin');
  state=prior.state;
 } catch(e) { if(e.code!=='ENOENT')throw e; }
 const upstream=Date.parse(resumeNotBeforeUtc);
 if(Number.isFinite(upstream)&&(Date.parse(state.providerCooldownUntil)||0)<upstream)state.providerCooldownUntil=new Date(upstream).toISOString();
 const save=(doc)=>atomic(path,{ref,state:doc});
 const stats=await collectPrejoin({inventory:{scope:'provider_inventory_before_irve',allIds:ids},state,
   request,cap,priority,now,pause,checkpoint:save});
 await save(state);
 const rows=Object.values(state.locations);
 const proof={...ref,requestsThisRun:stats.attempts,cooldown:stats.cooldown,resumeNotBeforeUtc:state.providerCooldownUntil,
   sitesInShard:ids.length,verifiedNonempty:rows.filter(r=>r.lastGood?.points?.length>0).length,
   verifiedEmpty:rows.filter(r=>r.lastGood?.points?.length===0).length,
   awaitingDetail:ids.length-rows.filter(r=>r.lastGood).length,publication:false};
 await atomic(join(out,'proof.json'),proof);
 return proof;
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [, ,queue,out,part,cap]=process.argv;
 const client=new DirectElectroverseClient({timeoutMs:15000});
 console.log(JSON.stringify(await run({queue,out,part:Number(part),cap:Number(cap),
  resumeNotBeforeUtc:process.env.ELECTROVERSE_RESUME_NOT_BEFORE,
  priority:(process.env.ELECTROVERSE_PRIORITY_IDS||"").split(",").filter(x=>/^\d{1,20}$/.test(x)),
  request:(...args)=>client.request(...args,{attempts:1})})));
}

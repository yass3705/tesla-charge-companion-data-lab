import fs from 'node:fs/promises';
import {DirectElectroverseClient} from './lib/electroverse_direct_client.mjs';
import {collectPrejoin,newState} from './electroverse_prejoin_details.mjs';
const first='2937266', second='2289342';
const ids=[first,second];
const state=newState();
const client=new DirectElectroverseClient({timeoutMs:15000});
const observedAt=new Date().toISOString();
const result=await collectPrejoin({inventory:{scope:'provider_inventory_before_irve',allIds:ids},state,
 cap:2,priority:ids,request:(q,p)=>client.request(q,p,{attempts:1}),pause:()=>new Promise(r=>setTimeout(r,750))});
const report={scope:'two_provider_sites_tariff_inputs_only',observedAt,publication:false,result,
  locations:ids.map(pk=>{
    const row=state.locations[pk];
    return {pk,disposition:row?.lastAttempt??'not_requested',points:row?.lastGood?.points??null};
  })};
await fs.mkdir('diagnostic',{recursive:true});await fs.writeFile('diagnostic/aldi-exact-fee-inputs.json',JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({scope:report.scope,attempts:result.attempts,completed:result.completed,pointCounts:report.locations.map(r=>r.points?.length??null)}));

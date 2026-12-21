import {latest,inspectLot} from './ev_fr_irve.mjs';
// Inject a reviewed transport into the pinned historical collector.
import {openProfile} from './ev_fr_access.mjs';
export {supplierGate} from './ev_fr_access.mjs';
import {execFileSync} from 'node:child_process';
import {mkdir,readFile,rename,rmdir,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {SOURCE} from './ev_fr_after.mjs';
import {business,summarize} from './ev_fr_diagnostics.mjs';
import {runJournal} from './ev_fr_store.mjs';

const check=value=>{if(!value)throw Error('unverified fresh generation')};
const load=async file=>JSON.parse(await readFile(file));
const iso=t=>new Date(t).toISOString();
const put=async (file,value)=>{
  await writeFile(file+'.new',JSON.stringify(value),{mode:0o600,flag:'wx',flush:true});
  await rename(file+'.new',file);
};

export function exerciseFresh(options){
  check(process.env.GIT_ALLOW_PROTOCOL==='file'&&options.remote.startsWith('file:///')&&
    /^fr-synthetic-[0-9]+$/.test(options.generation));
  return bridge({...options,synthetic:true,reservation:async()=>{}});
}

export async function collectProfile({kind,id,source,root,remote,run,reservation}){
  const {profile,tileReply,detailReply}=await openProfile(kind,id);
  const synthetic=kind==='fixture';
  check(/^\d+$/.test(run)&&typeof reservation==='function');
  check(remote==='https://github.com/yass3705/tesla-charge-companion-data-lab.git'||
        (synthetic&&process.env.GIT_ALLOW_PROTOCOL==='file'&&remote.startsWith('file:///')));
  const generation=synthetic?'fr-synthetic-'+run:profile.generation;
  return bridge({source,root,remote,generation,tileReply,detailReply,synthetic,reservation,limit:3});
}

async function bridge({source,remote,root,generation,tileReply,detailReply,synthetic,reservation,
                       clock=Date.now,limit=3,quotaUntil=0}){
  check(execFileSync('git',['-C',source,'rev-parse','HEAD'],{encoding:'utf8'}).trim()===SOURCE);
  const {tiles,collect}=await import(join(source,'scripts/ev_provider_inventory.mjs'));
  const {collectMixed}=await import(join(source,'scripts/ev_provider_mixed_segment.mjs'));
  const expected=tiles.map(t=>[t.z,t.x,t.y].join('/'));
  check(expected.length===568&&Number.isFinite(quotaUntil));
  const lane=join(root,'.fr-lane'),control=join(root,'control.json');
  await mkdir(lane,{mode:0o700});
  try{
    const previous=await load(control).catch(e=>{if(e.code!=='ENOENT')throw e});
    if(previous){
      check(previous.generation===generation&&previous.remote===remote);
      if(previous.stop||clock()<previous.due)return previous;
    }
    if(clock()<quotaUntil)return {stop:null,due:quotaUntil};
    let due=0,stop=null,trace=[],versions;
    const diagnostic=join(root,'attempts.json');
    const persist=async()=>put(diagnostic,{generation,trace,due,stop});
    const record=async()=>put(control,{generation,remote,due,stop});
    // An interrupted request must never cause an automatic duplicate.
    const produce=async (request,number)=>{
      versions=await reservation({generation,number,stage:'in-flight'});
      stop='uncertain';
      trace=[];
      await record();
      let waitUntil=0;
      const observe=response=>{
        const t=clock();
        const raw=response.retryAfter??response.responseHeaders?.retryAfter;
        if(raw!=null){
          const until=/^\d+$/.test(String(raw))?t+Number(raw)*1000:Date.parse(raw);
          check(Number.isFinite(until));
          waitUntil=Math.max(waitUntil,until);
        }
        if(response.status===429)waitUntil=Math.max(waitUntil,t+900000);
        if(response.quotaUntil!=null){
          check(Number.isFinite(response.quotaUntil));
          waitUntil=Math.max(waitUntil,response.quotaUntil);
        }
        if([401,403].includes(response.status))stop='access';
        return response;
      };
      const pace=synthetic?async()=>{}:undefined; // preserve historical pacing
      if(request.inventory){
        check(number===0&&!previous);
        const out=join(root,'new-inventory');
        await mkdir(out,{mode:0o700});
        const proof=await collect(out,tiles,async t=>{
          check(clock()>=waitUntil&&stop!=='access');
          const start=iso(clock());
          const reply=observe(await tileReply(t));
          trace.push({tile:[t.z,t.x,t.y],start,end:iso(clock()),http:reply.status,
                      received:reply.tile?.ids??[],waitUntil});
          return {...reply,tile:business(reply.tile)};
        },pace);
        due=Math.max(waitUntil,proof.resumeNotBeforeUtc?Date.parse(proof.resumeNotBeforeUtc):0);
        check(Number.isFinite(due));
        if(proof.status!=='tiles_verified'){
          if(stop!=='access')stop=proof.halt||'incomplete';
          await record();
          await persist();
          await reservation({generation,number,stage:'blocked',stop,due,inventory:{attempts:proof.attempts,verified:proof.verifiedTiles,failed:proof.failed,halt:proof.halt,startedAt:proof.startedAt,endedAt:proof.endedAt}});
          throw Error('inventory stopped');
        }
        check(!due||clock()>=due);
        return {synthetic,...(synthetic?{}:{selection:'interior-v1'}),diagnostics:summarize(trace),inventory:await load(join(out,'inventory-v2.json')),proof};
      }
      const startedAt=iso(clock());
      let offset=0;
      const fragments=[];
      const result=await collectMixed(request.paged,request.group,async (...args)=>{
        check(clock()>=waitUntil&&stop!=='access');
        const vars=args[1];
        const targets=vars.pk?[vars.pk]:request.group.slice(offset,offset+5);
        if(!vars.pk)offset+=5;
        const attempt={targets,page:trace.filter(t=>t.targets[0]===targets[0]).length+1,start:iso(clock()),http:null};
        trace.push(attempt);
        await persist();
        const reply=observe(await detailReply(...args,targets));
        const data=business(reply.json?.data??{});
        fragments.push({sequence:trace.length,sites:Object.values(data).filter(Boolean)});
        Object.assign(attempt,{end:iso(clock()),http:reply.status,waitUntil,
          received:Object.values(data).flatMap(x=>x?.chargingLocationPk!=null?[String(x.chargingLocationPk)]:[]),
          category:reply.status===429?'rate-limit':[401,403].includes(reply.status)?'access':
          reply.status!==200?'transport':reply.json?.errors?.length?'partial':'response'});
        await persist();
        return {...reply,json:{data,errors:reply.json?.errors?.map(e=>({path:e.path?.slice(0,1)}))}};
      },pace,clock);
      due=Math.max(waitUntil,result.proof.resumeNotBeforeUtc?Date.parse(result.proof.resumeNotBeforeUtc):0);
      check(Number.isFinite(due));
      const retained=new Set(result.checkpoint.verified.map(x=>x.id));
      for(const row of result.checkpoint.verified){
        if(!request.paged.includes(row.id))continue;
        const site=fragments.flatMap(f=>f.sites).find(x=>String(x.chargingLocationPk)===row.id);
        if(site)row.detail={...site,...row.detail};
      }
      const incomplete=fragments.map(x=>({...x,sites:x.sites.filter(site=>
        !retained.has(String(site.chargingLocationPk)))})).filter(x=>x.sites.length);
      return {synthetic,request,result,incomplete,diagnostics:summarize(trace,result.checkpoint),startedAt,endedAt:iso(clock()),quotaUntil:iso(due)};
    };
    const summary=await runJournal({remote,generation,expected,produce,clock,limit,
      onRead:async ({count,state,base,root:journal,parent:pin})=>{
        let review;
        if(count>1&&versions){
          try{
            const reference=remote.startsWith('file:')?
              {points:[],version:'synthetic',origin:null}:latest();
            review=await inspectLot({root:journal,generation,expected,pin,versions,count},reference);
          }catch{
            review={pin,pending:true,imported:false};
            console.log('::warning::IRVE review pending');
          }
          console.log('IRVE_REVIEW',JSON.stringify(review));
        }
        await reservation({generation,number:count-1,stage:'verified',review,retryable:state.stop==='provider_transport_budget'&&state.retry.length>0,versions:Object.fromEntries(versions??[]),stop:state.stop,due:Math.max(state.due,due),base});
      }});
    stop=summary.stop;
    await record();
    return {...summary,due};
  }finally{await rmdir(lane)}
}

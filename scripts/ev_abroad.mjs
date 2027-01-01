// Electroverse outside France. Same access, transport and pacing as the French collection: serial calls, at most sixty per
// lot, two minutes between lots, an immediate stop on a refusal. Only sites close to a station that TCC shows are asked.
// One journal branch per country and reading: ev-abroad-v1/<CC>-<YYYYMMDD> = state.json + lots/<n>.json.gz.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {gzipSync,gunzipSync} from 'node:zlib';
import {pathToFileURL} from 'node:url';
import {business} from './ev_fr_diagnostics.mjs';
export const SCHEMA='ev-abroad/v1',PREFIX='ev-abroad-v1/';
const REPO='yass3705/tesla-charge-companion-data-lab',REMOTE='https://github.com/'+REPO+'.git',LIMIT=3;
const PAUSES=[9e5,36e5,144e5],Z=9,FULL=9500,DEEP=14,TAIL=30,PAGES=5,WINDOW=72e4;
const sha=x=>createHash('sha256').update(x).digest('hex');
const day=now=>new Date(now).toISOString().slice(0,10).replaceAll('-','');

export function admit(config,transport,now){
  assert(config.schema==='ev-abroad-admission/v1'&&config.approved===true&&config.owner.length>=2,'NO_ADMISSION');
  assert(now<Date.parse(config.expires),'EXPIRED_ADMISSION');
  assert(!config.countries.some(c=>!/^[A-Z]{2}$/.test(c)||['FR','MA'].includes(c)),'COUNTRY_SCOPE');
  assert(sha(transport)===config.transport,'UNREVIEWED_TRANSPORT');
  assert(config.minIntervalMs>=750&&config.maxCallsPerRun<=688&&config.maxCallsPerLot===60&&config.lotGapMs>=120000,'LIMITS');
  return config;
}
export const tileOf=(lat,lon)=>{const r=lat*Math.PI/180,n=2**Z;return{z:Z,x:Math.floor((lon+180)/360*n),y:Math.floor((1-Math.asinh(Math.tan(r))/Math.PI)/2*n)};};
export function tilesFor(stations){
  const out=new Map();
  for(const [lat,lon] of stations){const t=tileOf(lat,lon);out.set(`${t.x}/${t.y}`,t);}
  return [...out.entries()].sort(([a],[b])=>a<b?-1:1).map(([,t])=>t);
}
// Sites within the radius of a station shown by TCC. A site without one certain position is left out.
export function selectSites(tiles,stations,radius){
  const cells=new Map(),step=200,cell=(a,b)=>a+'/'+b,known=new Map(),unsure=new Set();
  for(const s of stations){const k=cell(Math.floor(s[0]*step),Math.floor(s[1]*step));if(!cells.has(k))cells.set(k,[]);cells.get(k).push(s);}
  for(const tile of tiles)for(const [id,lat,lon] of tile.pointFeatures){
    // The same site read at two scales moves by a few metres: still one position.
    const at=known.get(id);
    if(!Number.isFinite(lat)||!Number.isFinite(lon)||at&&Math.max(Math.abs(at[0]-lat),Math.abs(at[1]-lon))>5e-4){unsure.add(id);continue;}
    if(!at)known.set(id,[lat,lon]);
  }
  const near=([lat,lon])=>{
    const a=Math.floor(lat*step),b=Math.floor(lon*step),c=Math.cos(lat*Math.PI/180);
    for(let x=a-1;x<=a+1;x++)for(let y=b-1;y<=b+1;y++)for(const s of cells.get(cell(x,y))??[])
      if(111320*Math.hypot(lat-s[0],(lon-s[1])*c)<=radius)return true;
    return false;
  };
  return [...known].filter(([id,p])=>!unsure.has(id)&&/^\d{1,20}$/.test(id)&&near(p)).map(([id])=>id).sort();
}
export const begin=(country,now)=>({schema:SCHEMA,country,reading:country+'-'+day(now),startedAt:now,finishedAt:null,tiles:null,selected:0,done:0,lots:0,queue:[],paged:[],long:[],attempts:{},reports:[],due:0,stop:null,stops:0,claim:null,broken:0,files:{}});
export const listed=(s,found,selected)=>({...s,tiles:found.length,selected:(s.widened?s.selected:0)+selected.length,queue:[...selected],stops:0,due:0});
// A finished reading whose list of sites was cut by the supplier's limit: the list is made again and only its missing sites are
// asked. What was read stays, and the reading still counts as whole for the publication.
export const toWiden=(s,config)=>Boolean(s.finishedAt&&!s.widened&&config.widen?.includes(s.reading));
export const widen=(s,config,now)=>toWiden(s,config)?{...s,widened:now,finishedAt:null,tiles:null}:s;
export function plan(s,now,config){
  if(s.finishedAt)return{kind:'finished'};
  if(s.stop)return{kind:'review',reason:s.stop};
  if(now<s.due)return{kind:'wait',until:s.due};
  if(s.tiles===null)return{kind:'inventory'};
  // A lot whose result was never written: its sites were not removed from the queue, they are simply asked again.
  // Large sites are read page by page: five beside the others, then together once nothing else is left, the largest last.
  const held=new Set(s.paged),long=new Set(s.long??[]),usual=s.paged.filter(id=>!long.has(id));
  const beside=usual.slice(0,5),group=s.queue.filter(id=>!held.has(id)).slice(0,Math.min(200,5*(config.maxCallsPerLot-5*beside.length)));
  const paged=group.length?beside:[...usual,...s.paged.filter(id=>long.has(id))].slice(0,TAIL);
  return paged.length||group.length?{kind:'collect',paged,group}:{kind:'finish'};
}
// Lost connection or unavailable service: 15 minutes, one hour, four hours, then a review. A refusal: review at once.
function paused(s,cause,until,now){
  if(cause==='access')return{...s,stop:cause};
  return{...s,stops:s.stops+1,...(s.stops>=PAUSES.length?{stop:cause}:{due:Math.max(until,now+PAUSES[s.stops])})};
}
// A run that vanished during a lot: the same sites are asked again, three times at most.
export const resumed=s=>s.claim?{...s,claim:null,broken:s.broken+1,...(s.broken>=2?{stop:'lost_lots'}:{})}:s;
// A reading begun before the long sites were read to their end takes back those it had given up.
export function reopened(s){
  if(s.long||s.finishedAt)return s;
  const back=s.reports.filter(r=>['page_budget','evse_pages_remaining'].includes(r.reason)).map(r=>r.id),ids=new Set(back);
  return{...s,long:s.reports.filter(r=>r.reason==='page_budget').map(r=>r.id),reports:s.reports.filter(r=>!ids.has(r.id)),
    queue:[...s.queue,...back],paged:[...s.paged,...back],attempts:Object.fromEntries(Object.entries(s.attempts).filter(([id])=>!ids.has(id)))};
}
export function settle(s,asked,{result,refused,until},now){
  const {checkpoint:c,proof:p}=result,wanted=[...asked.paged,...asked.group],seen=[...c.verified,...c.pending].map(x=>x.id);
  assert(new Set(seen).size===seen.length&&seen.length===wanted.length&&seen.every(id=>wanted.includes(id)),'LOT_SCOPE');
  assert(p.realCalls>0&&p.realCalls<=60&&p.publication===false,'LOT_CALLS');
  const after={...s,attempts:{...s.attempts},reports:[...s.reports],claim:null,lots:s.lots+1,done:s.done+c.verified.length};
  const gone=new Set(c.verified.map(x=>x.id)),again=[],paged=new Set(s.paged),long=new Set(s.long??[]);
  for(const {id,reason} of c.pending){
    if(reason==='not_attempted')continue;
    // More charging points than one answer holds: not a failure, the site is read page by page.
    if(reason==='evse_pages_remaining'){paged.add(id);delete after.attempts[id];continue;}
    if(reason==='page_budget'&&asked.group.length){long.add(id);continue;}
    const n=(after.attempts[id]??0)+1;after.attempts[id]=n;
    if(n>=LIMIT||reason==='page_budget'){gone.add(id);after.reports.push({id,reason,attempts:n});}
    else again.push(id);
  }
  const last=new Set(again);
  after.queue=[...s.queue.filter(id=>!gone.has(id)&&!last.has(id)),...again];
  after.paged=[...paged].filter(id=>!gone.has(id));after.long=[...long].filter(id=>!gone.has(id));
  for(const id of c.verified.map(x=>x.id))delete after.attempts[id];
  const codes=p.attempts.map(a=>a.status),resume=c.resumeNotBeforeUtc?Date.parse(c.resumeNotBeforeUtc):0;
  after.due=Math.max(until??0,resume);
  if(refused||codes.some(x=>x===401||x===403))after.stop='access';
  else if(codes.includes(429)||c.halt==='provider_wait')after.due=Math.max(after.due,now+9e5);
  else if(c.halt&&c.halt!=='window_budget')return paused(after,c.halt,after.due,now);
  else Object.assign(after,{stops:0,broken:0});
  return after;
}
// The country to work on: an unfinished reading first, then a country never read, then the one read longest ago.
// A reading stopped for another reason than the access is set aside: its country takes its next turn, the chain goes on.
export function choose(readings,config,now){
  const last=new Map();for(const s of readings)if((last.get(s.country)?.startedAt??0)<=s.startedAt)last.set(s.country,s);
  const refused=config.countries.map(c=>last.get(c)).find(s=>s?.stop==='access');
  if(refused)return{kind:'hold',reason:'access',reading:refused.reading};
  const cut=config.countries.map(c=>last.get(c)).find(s=>s&&toWiden(s,config));
  const open=config.countries.map(c=>last.get(c)).filter(s=>s&&!s.finishedAt&&!s.stop);
  // A pause asked by the supplier still holds everything.
  if(cut&&!open.some(s=>plan(s,now,config).kind==='wait'))return{kind:'continue',reading:cut.reading,country:cut.country};
  const ready=open.find(s=>['inventory','collect','finish'].includes(plan(s,now,config).kind));
  if(ready)return{kind:'continue',reading:ready.reading,country:ready.country};
  // A pause asked by the supplier holds every country.
  if(open.length)return{...plan(open[0],now,config),kind:'hold',reading:open[0].reading};
  const age=c=>last.get(c)?.startedAt??0,country=[...config.countries].sort((a,b)=>age(a)-age(b))[0];
  return{kind:'start',country,since:age(country)};
}
// What the workflow does after a run: hand over at once, or at the end of a pause of an hour at most. A longer pause, a review
// or France's turn is left to the hourly wake-up. The pause itself is never shortened.
export const handover=(end,now)=>['relay','finished'].includes(end.kind)?{next:true,wait:120}:
  end.kind==='wait'&&end.until-now<=36e5?{next:true,wait:Math.max(120,Math.ceil((end.until-now)/1e3)+30)}:{next:false,wait:0};
// France takes its place in the same line: its turn comes when no reading is open and none is older than its own.
// What France does decides first: its work, a refusal of its access or a pause asked during it holds the others.
export const besideFrance=(france,other)=>['busy','start','collect'].includes(france.kind)?{kind:'france',france:france.kind}:
  france.kind==='wait'||france.kind==='hold'&&france.reason==='access'?{...france,kind:'hold',reading:france.generation}:other;
export const franceIsNext=(other,startedAt)=>other.kind==='start'&&other.since>=startedAt;
export const readings=gh=>execFileSync('git',['ls-remote','--refs',REMOTE,'refs/heads/'+PREFIX+'*'],{encoding:'utf8'}).trim().split('\n').filter(Boolean).map(x=>x.split('/').at(-1))
  .map(r=>JSON.parse(gh(`repos/${REPO}/contents/state.json?ref=${PREFIX}${r}`,'-H','Accept: application/vnd.github.raw')));
// Calls through the reviewed transport, paced and counted here; nothing is asked after a refusal or during a pause.
export function guarded(client,config,clock=Date.now,sleep=ms=>new Promise(r=>setTimeout(r,ms))){
  let calls=0,last=-Infinity,until=0,refused=false;
  const ask=async send=>{
    assert(!refused&&clock()>=until,'PROVIDER_HOLD');assert(calls<config.maxCallsPerRun,'RUN_CALL_LIMIT');
    const delay=last+config.minIntervalMs-clock();if(delay>0)await sleep(delay);
    assert(client.reserve(),'QUOTA_NOT_CONFIRMED');calls++;last=clock();
    const r=await send(),now=clock(),h=r.retryAfter??r.responseHeaders?.retryAfter;
    if(h!=null){const u=/^\d+$/.test(String(h))?now+Number(h)*1000:Date.parse(h);until=Math.max(until,Number.isSafeInteger(u)?u:now+9e5);}
    if(r.quotaUntil!=null)until=Math.max(until,r.quotaUntil);
    if(r.status===429)until=Math.max(until,now+9e5);
    if([401,403].includes(r.status))refused=true;
    return r;
  };
  return{tile:t=>ask(()=>client.tileReply(t)),detail:(q,v)=>ask(()=>client.detailReply(q,v)),state:()=>({refused,until,calls})};
}
export async function inventory(ask,tiles){
  const out=[],left=[...tiles],full=[];
  while(left.length){
    const {parent:whole,...t}=left.shift();let r=await ask.tile(t);
    for(let i=0;i<2&&(r.status===0||r.status>=500)&&!ask.state().refused&&!ask.state().until;i++)r=await ask.tile(t);
    if(r.status!==200||!r.tile)return{ok:false,status:r.status,read:out.length};
    // The supplier gives 10,000 sites per tile at most and drops the others without a word: a full tile is asked again in four.
    const tile=business(r.tile),ids=tile.pointFeatures.map(x=>x[0]);
    if(whole)for(const id of ids)whole.delete(id);
    if(ids.length>=FULL&&t.z<DEEP){
      const parent=new Set(ids),x=2*t.x,y=2*t.y,z=t.z+1;
      left.unshift({z,x,y,parent},{z,x:x+1,y,parent},{z,x,y:y+1,parent},{z,x:x+1,y:y+1,parent});full.push({size:ids.length,parent});
    }else out.push(tile);
  }
  // Each site of a full tile must be found again in its quarters.
  for(const f of full)if(f.parent.size>f.size*.02)return{ok:false,status:'quarters '+f.parent.size+'/'+f.size,read:out.length};
  return{ok:true,tiles:out};
}
// Large sites alone, as many as the calls of one lot allow. The reviewed reader stops after five pages: it is called again from
// the last page, on the same pace, until the site is complete. A site cut by the end of the lot is asked first in the next one.
export async function tail(collectMixed,read,paged,limit,clock,wait){
  const begin=clock(),verified=[],pending=[],attempts=[];let halt=null,resumeNotBeforeUtc=null,lost=0,i=0;
  const room=()=>attempts.length+PAGES<=limit&&clock()-begin<WINDOW;
  for(;i<paged.length&&!halt&&room();i++){
    const id=paged[i],edges=[];let after=null;
    for(;;){
      const start=after,r=await collectMixed([id],[],(q,v,o)=>read(q,v.after===null?{...v,after:start}:v,o),wait,clock),c=r.checkpoint;
      attempts.push(...r.proof.attempts);halt=c.halt;resumeNotBeforeUtc=c.resumeNotBeforeUtc;
      if(!halt&&r.proof.attempts.some(a=>a.status===0)&&++lost>=2)halt='provider_transport_budget';
      const pages=c.pageEvidence[0]?.pages??[];edges.push(...pages.flatMap(p=>p.detail.evses.edges));
      const twice=new Set(edges.map(e=>String(e.node.pk))).size!==edges.length,row=c.verified[0],reason=c.pending[0]?.reason;
      if(row&&!twice){verified.push({...row,detail:{...row.detail,evses:{...row.detail.evses,edges}}});break;}
      after=pages.at(-1)?.detail.evses.pageInfo.endCursor;
      const more=!twice&&!halt&&reason==='page_budget'&&after&&after!==start;
      if(more&&room())continue;
      pending.push({id,reason:twice?'provider_page_overlap_unverified':more&&i?'not_attempted':reason});break;
    }
  }
  pending.push(...paged.slice(i).map(id=>({id,reason:'not_attempted'})));
  return{checkpoint:{verified,pending,halt,resumeNotBeforeUtc},proof:{attempts,realCalls:attempts.length,publication:false}};
}
export async function lot(collectMixed,ask,asked,clock=Date.now,wait){
  const seen=[];
  const read=async(query,vars)=>{
    const r=await ask.detail(query,vars),data=business(r.json?.data??{});
    seen.push(...Object.values(data).filter(Boolean));
    return{...r,json:{data,errors:r.json?.errors?.map(e=>({path:e.path?.slice(0,1)}))}};
  };
  const result=asked.group.length?await collectMixed(asked.paged,asked.group,read,wait,clock):await tail(collectMixed,read,asked.paged,60,clock,wait);
  for(const row of result.checkpoint.verified)if(asked.paged.includes(row.id)){
    const site=seen.find(x=>String(x.chargingLocationPk)===row.id&&x.coordinates);if(site)row.detail={...site,...row.detail};
  }
  return{result,...ask.state()};
}

// Journal: each step is pushed on the exact commit it read, so two runs can never write the same reading.
export function journal(url,reading){
  const dir=fs.mkdtempSync(join(tmpdir(),'ev-abroad-')),ref='refs/heads/'+PREFIX+reading;
  const git=(...a)=>execFileSync('git',['-C',dir,...a],{encoding:'utf8',stdio:['ignore','pipe','pipe'],maxBuffer:1e8}).trim();
  git('init','-q');let at=git('ls-remote','--refs',url,ref).split(/\s+/)[0]??'';
  if(at){git('fetch','-q','--depth=1',url,ref);assert(git('rev-parse','FETCH_HEAD')===at,'STALE');git('checkout','-q','--detach',at);}
  const lots=()=>fs.existsSync(join(dir,'lots'))?fs.readdirSync(join(dir,'lots')):[];
  return{dir,read:()=>at?JSON.parse(fs.readFileSync(join(dir,'state.json'))):null,
    sites:()=>lots().flatMap(f=>JSON.parse(gunzipSync(fs.readFileSync(join(dir,'lots',f)))).verified.map(x=>x.id)),close:()=>fs.rmSync(dir,{recursive:true,force:true}),
    write(state,message,files={}){
      for(const [name,bytes] of Object.entries(files)){fs.mkdirSync(join(dir,name,'..'),{recursive:true});fs.writeFileSync(join(dir,name),bytes);state.files[name]=sha(bytes);}
      fs.writeFileSync(join(dir,'state.json'),JSON.stringify(state)+'\n');git('add','-A');
      git('-c','user.name=Data Lab','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com','commit','-qm',message);
      const commit=git('rev-parse','HEAD');git('push','-q',`--force-with-lease=${ref}:${at}`,url,`HEAD:${ref}`);at=commit;return commit;
    }};
}
export async function work({state,book,stations,ask,collectMixed,config,run,until,yields=()=>false,clock=Date.now,sleep=ms=>new Promise(r=>setTimeout(r,ms)),wait}){
  for(;;){
    const next=plan(state,clock(),config);
    if(next.kind==='finish'){state={...state,finishedAt:clock()};book.write(state,`${state.reading} finished`);return{kind:'finished',state};}
    if(!['inventory','collect'].includes(next.kind))return{...next,state};
    if(clock()>until||next.kind==='collect'&&ask.state().calls+config.maxCallsPerLot>config.maxCallsPerRun)return{kind:'relay',state};
    if(yields())return{kind:'france',state};
    if(next.kind==='inventory'){
      const found=await inventory(ask,tilesFor(stations)),at=clock();
      if(!found.ok){
        state=paused(state,[401,403].includes(found.status)?'access':'inventory',ask.state().until,at);
        book.write(state,`${state.reading} inventory stopped: status ${found.status} after ${found.read} tiles`);return{kind:'stopped',state};
      }
      const had=new Set(state.widened?[...book.sites(),...state.reports.map(r=>r.id)]:[]);
      const selected=selectSites(found.tiles,stations,config.radiusMetres).filter(id=>!had.has(id));
      if(!state.widened&&selected.length<config.minSites){state={...state,stop:'too_few_sites'};book.write(state,`${state.reading} inventory refused: ${selected.length} sites`);return{kind:'stopped',state};}
      state=listed({...state,files:{...state.files}},found.tiles,selected);
      book.write(state,`${state.reading} inventory: ${selected.length} sites`,{'positions.json.gz':gzipSync(JSON.stringify(found.tiles.flatMap(t=>t.pointFeatures)))});
      continue;
    }
    state={...state,files:{...state.files},claim:{run,at:clock()}};book.write(state,`${state.reading} lot ${state.lots+1} reserved`);
    const done=await lot(collectMixed,ask,next,clock,wait),now=clock();
    state=settle(state,next,done,now);
    const name=`lots/${String(state.lots).padStart(5,'0')}.json.gz`;
    book.write(state,`${state.reading} lot ${state.lots} verified`,{[name]:gzipSync(JSON.stringify({run,finishedAt:now,verified:done.result.checkpoint.verified,
      pending:done.result.checkpoint.pending.filter(x=>x.reason!=='not_attempted'),halt:done.result.checkpoint.halt,attempts:done.result.proof.attempts}))});
    if(plan(state,clock(),config).kind==='collect')await sleep(config.lotGapMs);
  }
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const [mode,arg]=process.argv.slice(2),now=Date.now();
  const config=admit(JSON.parse(fs.readFileSync('config/ev-abroad.json')),fs.readFileSync('scripts/ev_fr_profiles/historical.mjs'),now);
  const gh=(...a)=>execFileSync('gh',['api',...a],{encoding:'utf8',maxBuffer:1e8,stdio:['ignore','pipe','pipe']});
  const FRENCH=`repos/${REPO}/actions/workflows/ev-fr-national-v2-inactive.yml/runs?per_page=1&status=`;
  const french=()=>['in_progress','queued','waiting','pending','requested'].some(x=>JSON.parse(gh(FRENCH+x)).total_count>0);
  if(mode==='decide'){
    // Its turn of the line, or one of its lots that remains: France keeps the access and nothing is started here.
    const action=JSON.parse(execFileSync(process.execPath,['scripts/ev_fr_national_cycle.mjs'],{encoding:'utf8',maxBuffer:1e8,stdio:['ignore','pipe','inherit']}).split('\n').find(x=>x.startsWith('{')));
    const all=readings(gh);
    const out=besideFrance(action,choose(all,config,now));
    for(const s of all)if(s.stop&&s.stop!=='access'&&!all.some(x=>x.country===s.country&&x.startedAt>s.startedAt))console.log(`::warning::Electroverse ${s.reading} is set aside until its next turn: ${s.stop}`);
    console.log(JSON.stringify(out));
    if(out.kind==='hold'&&out.reason)console.log(`::warning::Electroverse ${out.reading} needs a review: ${out.reason}`);
    if(process.env.GITHUB_OUTPUT)fs.appendFileSync(process.env.GITHUB_OUTPUT,`kind=${out.kind}\ncountry=${out.country??''}\nreading=${out.reading??''}\n`);
  }else{
    assert(mode==='collect'&&process.env.GITHUB_REPOSITORY===REPO&&process.env.GITHUB_REF==='refs/heads/main'&&process.env.GITHUB_RUN_ATTEMPT==='1','WORKFLOW_REFUSED');
    const country=process.env.COUNTRY,reading=process.env.READING||country+'-'+day(now),run=process.env.GITHUB_RUN_ID;
    assert(config.countries.includes(country)&&reading.startsWith(country+'-'),'COUNTRY_SCOPE');
    const historical=resolve('historical');assert(execFileSync('git',['-C',historical,'rev-parse','HEAD'],{encoding:'utf8'}).trim()===config.source,'HISTORICAL_SOURCE_CHANGED');
    const {collectMixed}=await import(pathToFileURL(join(historical,'scripts/ev_provider_mixed_segment.mjs')).href);
    const {open}=await import('./ev_fr_profiles/historical.mjs'),ask=guarded(await open(),config),book=journal(REMOTE,reading);
    try{
      const state=widen(reopened(resumed(book.read()??begin(country,now))),config,now);
      assert(state.schema===SCHEMA&&state.reading===reading,'JOURNAL');
      const stations=fs.existsSync(arg??'')?JSON.parse(fs.readFileSync(arg)):null;assert(state.tiles!==null||stations?.length>500,'NO_STATIONS');
      // Fifty minutes at most, and France never waits longer than one lot.
      const end=await work({state,book,stations,ask,collectMixed,config,run,until:now+45*6e4,yields:french}),s=end.state;
      console.log(JSON.stringify({kind:end.kind,reason:end.reason,until:end.until,reading,selected:s.selected,done:s.done,left:s.queue.length,reports:s.reports.length,lots:s.lots,calls:ask.state().calls}));
      const {next,wait}=handover(end,Date.now());
      if(process.env.GITHUB_OUTPUT)fs.appendFileSync(process.env.GITHUB_OUTPUT,`next=${next}\nwait=${wait}\n`);
    }finally{book.close();}
  }
}

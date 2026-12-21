// Read-only G5 review. A supplier identity is not evidence of price applicability.
import {createHash} from 'node:crypto';
import {compileG5CpoProofs,classifyG5MatchHierarchy} from './lib/electroverse_g5_matching_hierarchy.mjs';

const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const has=x=>typeof x==='string'&&!!x.trim();
const strict=x=>has(x)&&/^[a-zA-Z0-9*\s-]+$/.test(x)?x.toUpperCase().replace(/[\s*-]/g,''):'';
const full=x=>/^FR[A-Z0-9]{3}E[A-Z0-9]+$/.test(x);
const loose=x=>has(x)?x.toUpperCase().replace(/[^A-Z0-9]/g,''):'';
const addr=x=>has(x)?x.trim().replace(/\s+/g,' ').toUpperCase():'';
const geo=p=>Number.isFinite(p.lat)&&Number.isFinite(p.lon)&&Math.abs(p.lat)<=90&&Math.abs(p.lon)<=180;
const cell=(p,i=0,j=0)=>[Math.floor(p.lat*1000)+i,Math.floor(p.lon*1000)+j].join(',');
const meters=(a,b)=>geo(a)&&geo(b)?Math.hypot((a.lat-b.lat)*111320,(a.lon-b.lon)*111320*Math.cos(a.lat*Math.PI/180)):null;
function add(index,key,value){
  if(!key)return;
  if(!index.has(key))index.set(key,new Set());
  index.get(key).add(value);
}
const lookup=(map,key)=>[...(map.get(key)??[])];
const totals=rows=>rows.reduce((r,x)=>{r[x.reason]=(r[x.reason]??0)+1;return r},{});
const signature=e=>JSON.stringify([e.station,e.evse,e.connector]);
const missing=x=>!has(x)&&!Number.isSafeInteger(x);

export function reconcileLots({lots,version,points,baseline,registry={schemaVersion:1,approvedPairs:[]},aliases=[],groups=[]}){
  if(!has(version)||!Array.isArray(baseline)||!Array.isArray(points))throw Error('missing IRVE provenance');
  const pairs=compileG5CpoProofs(registry);
  const exact=new Map(),tails=new Map(),sites=new Map(),addresses=new Map(),cells=new Map(),bridges=new Map();
  const bySource=new Map(),byTarget=new Map(),seen=new Map(),decisions=[],inputs=[];
  for(const p of points){
    const key=strict(p.id);
    if(full(key)){add(exact,key,p);add(tails,key.slice(6),p)}
    add(sites,p.site,p);
    add(addresses,addr(p.address),p);
    if(geo(p))add(cells,cell(p),p);
  }
  for(const a of aliases){
    if(a.version!==version||a.level!=='pdc'||a.reviewed!==true||!has(a.proof)||!has(a.site))continue;
    const from=strict(a.from),to=strict(a.to);
    if(!full(from)||!full(to)||from===to)continue;
    add(bridges,from,a);
  }
  function nearby(e){
    const pool=new Set([...lookup(sites,e.site),...lookup(addresses,addr(e.address))]);
    if(geo(e))for(let i=-1;i<=1;i++)for(let j=-1;j<=1;j++)
      for(const p of lookup(cells,cell(e,i,j)))pool.add(p);
    return [...pool].filter(p=>p.country==='FR'&&(
      (has(p.site)&&p.site===e.site)||(addr(e.address)&&addr(e.address)===addr(p.address))||
      (meters(e,p)??Infinity)<=10));
  }
  function review(e,lot){
    const raw=e.reference,key=strict(raw),hint=loose(raw);
    const local=nearby(e);
    const direct=full(key)?lookup(exact,key):[];
    const links=lookup(bridges,key);
    const via=links.flatMap(a=>lookup(exact,strict(a.to)));
    const owners=[...new Set([...direct,...via])];
    const source=signature(e);
    const row={sourceReceipt:lot.receipt,observedVersion:lot.version,reviewVersion:version,
      station:e.station,evse:e.evse,connector:e.connector,reference:raw,observedAt:e.observedAt,
      priceEvidence:e.priceEvidence==='present'?'present':e.priceEvidence==='missing-in-response'?
        'missing-in-response':'unverified',assignable:false,matched:null,alias:null,candidates:[],
      reason:'insufficient-evidence'};
    decisions.push(row);inputs.push(e);
    if(owners.length===0){
      // No arbitrary length cutoff. Structured local tails are indexed nationally.
      // Substrings and unsupported punctuation are only hints within a candidate site.
      const candidates=new Set(lookup(tails,key));
      for(const p of local){
        const code=loose(p.id);
        if(hint&&code&&(code.includes(hint)||hint.includes(code)))candidates.add(p);
      }
      row.siteCandidates=[...new Set(local.map(p=>p.site).filter(Boolean))];
      row.candidates=[...candidates].map(p=>p.id);
      row.reason=links.length?'alias-unresolved':candidates.size>1?'ambiguous':
        candidates.size?'partial-or-special-hint':local.length?'site-only':hint?'no-candidate-in-version':'insufficient-evidence';
      return;
    }
    row.candidates=owners.map(p=>p.id);
    for(const p of owners){
      add(bySource,source,strict(p.id));
      add(byTarget,strict(p.id),source);
    }
    if(owners.length!==1||links.length>1||direct.length&&links.length){row.reason='ambiguous';return}
    const p=owners[0],link=links[0];
    if(link&&(p.site!==link.site||link.to!==p.id)){row.reason='alias-conflict';return}
    const distance=meters(e,p);
    const address=!!addr(e.address)&&addr(e.address)===addr(p.address);
    const station=has(e.site)&&e.site===p.site;
    row.criteria={station,address,meters:distance,sourcePower:e.power,targetPower:p.power,
      sourceCurrent:e.current,targetCurrent:p.current,sourceStandard:e.standard,targetStandard:p.standard};
    if([e.station,e.evse,e.connector].some(missing)||!has(e.observedAt)||
      !Number.isFinite(Date.parse(e.observedAt))||!/(Z|[+-]\d\d:\d\d)$/.test(e.observedAt)||
      !has(p.site)||!has(e.country)||!has(p.country)||!has(p.operator)||missing(e.operatorId)||
      ![e,p].every(x=>['AC','DC'].includes(x.current)&&has(x.standard)&&Number.isFinite(x.power)&&x.power>0))return;
    if(e.contradiction||p.contradiction||e.country!=='FR'||p.country!=='FR'||(has(e.site)&&!station)||
      (has(e.physicalReference)&&strict(e.physicalReference)!==key)||
      e.current!==p.current||e.standard!==p.standard||e.power!==p.power){
      row.reason='incompatible';return;
    }
    if(!station){
      if(!address&&(distance===null||distance>10))return;
      if(new Set(local.map(x=>x.site)).size!==1){row.reason='ambiguous';return}
    }
    // For a reviewed bridge, ask G5 about the original EVSE identity and use
    // the independently attested PDC link only after its scope has passed.
    const mapped={electroverseLocationPk:e.station,electroverse:{operatorId:e.operatorId},
      irveStationId:p.site,irve:{operator:p.operator}};
    const g5=classifyG5MatchHierarchy({evseIds:[link?link.from:p.id],
      metadata:{electroverseLocationPk:e.station,physicalReference:raw}},mapped,pairs,
      {sameCountry:true,stationIdentityConfirmed:true,targetOwnersUnique:true});
    row.g5=g5.reason??g5.classification;
    if(!g5.assignable)return;
    row.method=link?'attested-alias':raw===p.id?'exact':'normalized';
    if(link)row.alias={from:link.from,to:link.to,proof:link.proof};
    row.matched=p.id;
    row.reason='confirmed';
  }
  for(const lot of lots){
    if(!has(lot.version)||!has(lot.receipt)||!Array.isArray(lot.evidence))throw Error('missing lot provenance');
    const seal=hash(lot);
    if(seen.has(lot.receipt)){
      if(seen.get(lot.receipt)!==seal)throw Error('conflicting receipt');
      continue;
    }
    seen.set(lot.receipt,seal);
    for(const e of lot.evidence)review(e,lot);
  }
  for(const row of decisions){
    if(bySource.get(signature(row))?.size>1||row.candidates.some(id=>byTarget.get(strict(id))?.size>1)){
      row.reason='ownership-conflict';row.matched=null;row.alias=null;
    }
  }
  const equivalent=groupReview({groups,inputs,decisions,points,version,pairs,baseline,exact,byTarget});
  const before=hash(baseline);
  return {version,...equivalent,lots:seen.size,decisions,totals:totals(decisions),baseline:before,after:before,
    added:0,removed:0,priceChanges:0,imported:false,tccReceipt:null};
}

export function joinReview({receipt,evidence,...config}){
  return reconcileLots({...config,lots:[{version:config.version,receipt,evidence}]});
}

// Compare every field, including additional tariff restrictions. Preserve array order.
function canonical(value){
  if(Array.isArray(value))return value.map(canonical);
  if(value&&typeof value==='object')return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k])]));
  if(value!==null&&!['string','boolean','number'].includes(typeof value))throw Error('invalid tariff value');
  if(typeof value==='number'&&!Number.isFinite(value))throw Error('invalid tariff number');
  return value;
}
const seal=x=>hash(canonical(x));
const profile=x=>JSON.stringify([x.current,x.standard,x.power]);
const sameSet=(a,b)=>Array.isArray(b)&&a.length===b.length&&new Set(a).size===a.length&&
  JSON.stringify([...a].sort())===JSON.stringify([...b].sort());
function tariffProof(e){
  const t=e.tariff;
  return e.priceEvidence==='present'&&has(e.tariffProof)&&e.completeTariff===true&&
    t?.currency==='EUR'&&t.channel==='Electroverse'&&Array.isArray(t.energy)&&t.energy.length>0&&
    t.energy.every(x=>Number.isFinite(x.pricePerKwh)&&x.pricePerKwh>0)&&
    ['fees','hours','conditions'].every(k=>Array.isArray(t[k]))&&has(t.subscription)&&
    has(t.tax)&&has(t.validFrom)&&has(t.validUntil)&&
    Date.parse(t.validFrom)<=Date.parse(e.observedAt)&&Date.parse(e.observedAt)<Date.parse(t.validUntil);
}
function groupReview({groups,inputs,decisions,points,version,pairs,baseline,exact,byTarget}){
  const candidates=[],claims=new Map(),outcomes=[];
  for(const g of groups){
    const out={proof:g.proof,version,site:g.site,reason:'incomplete-group'};
    outcomes.push(out);
    if(!has(g.proof)||g.version!==version||!has(g.site)||missing(g.station)||g.stationConfirmed!==true||
      g.sourceComplete!==true||g.irveComplete!==true||g.contradiction!==false||
      !['AC','DC'].includes(g.current)||!has(g.standard)||!Number.isFinite(g.power)||g.power<=0)continue;
    const all=inputs.map((e,i)=>({e,d:decisions[i]})).filter(({e})=>e.station===g.station);
    const national=points.filter(p=>p.site===g.site);
    if(all.some(({e})=>e.site!==g.site||!has(e.standard)||!e.current||!(e.power>0))||
      national.some(p=>!has(p.standard)||!p.current||!(p.power>0)))continue;
    const source=all.filter(({e})=>profile(e)===profile(g));
    const target=national.filter(p=>profile(p)===profile(g));
    const srcKeys=source.map(({e})=>signature(e));
    const ids=target.map(p=>p.id);
    if(!source.length||source.length!==target.length||!sameSet(ids,g.targetIds)||
      !sameSet(srcKeys,g.sourceKeys)||!sameSet([...new Set(source.map(({d})=>d.sourceReceipt))],g.receipts))continue;
    out.reason='identity-conflict';
    if(target.some(p=>p.country!=='FR'||!full(strict(p.id))||lookup(exact,strict(p.id)).length!==1||
      p.operator!==target[0].operator||p.contradiction)||
      source.some(({e,d})=>e.country!=='FR'||missing(e.connector)||missing(e.evse)||e.operatorId!==source[0].e.operatorId||
        !has(e.observedAt)||!/(Z|[+-]\d\d:\d\d)$/.test(e.observedAt)||e.contradiction||
        (d.reason!=='confirmed'&&(e.reference!=null&&e.reference!==''||e.physicalReference!=null&&e.physicalReference!==''||
          !['site-only','insufficient-evidence'].includes(d.reason)))))continue;
    const consumed=source.filter(({d})=>d.reason==='confirmed').map(({d})=>d.matched);
    if(new Set(consumed).size!==consumed.length||consumed.some(id=>!ids.includes(id)))continue;
    const remaining=ids.filter(id=>!consumed.includes(id)).sort();
    if(!remaining.length){out.reason='already-associated';continue}
    if(remaining.some(id=>byTarget.has(strict(id))))continue;
    out.reason='scope-unproven';
    const proof=g.fallback;
    if(!sameSet(ids,proof?.targetPdcIds))continue;
    const mapping={electroverseLocationPk:g.station,irveStationId:g.site,
      electroverse:{operatorId:source[0].e.operatorId},irve:{operator:target[0].operator}};
    const checked=classifyG5MatchHierarchy({metadata:{electroverseLocationPk:g.station},evseIds:ids},mapping,pairs,
      {targetOwnersUnique:true,sameCountry:true,stationIdentityConfirmed:true,fallback:proof});
    if(!checked.assignable){out.reason=checked.reason;continue}
    out.reason='tariff-incomplete-or-different';
    if(!source.every(({e})=>tariffProof(e)))continue;
    const tariff=source[0].e.tariff,tariffHash=seal(tariff);
    if(source.some(({e})=>seal(e.tariff)!==tariffHash))continue;
    const existing=baseline.filter(b=>(b.channel??b.provider)==='Electroverse'&&
      [b.pdc,...(b.evseIds??[])].some(code=>ids.some(id=>strict(id)===strict(code))));
    if(existing.some(b=>!has(b.pdc))){out.reason='existing-scope-unverified';continue}
    if(existing.some(b=>!b.tariff||seal(b.tariff)!==tariffHash)){out.reason='existing-conflict';continue}
    const held=new Set(existing.map(b=>strict(b.pdc)));
    const available=remaining.filter(id=>!held.has(strict(id)));
    const group={mode:'group_equivalent',not_physical_match:true,version,site:g.site,
      proof:g.proof,technicalProfile:profile(g),tariffHash,tariff:structuredClone(tariff),
      receipts:[...g.receipts].sort(),tariffProofs:source.map(({e})=>e.tariffProof).sort(),
      targets:available,alreadyMatched:consumed.sort(),preserved:remaining.filter(id=>held.has(strict(id)))};
    const entry={out,group,keys:[...srcKeys.map(x=>'source:'+x),...ids.map(x=>'target:'+strict(x))]};
    candidates.push(entry);
    for(const k of entry.keys)add(claims,k,entry);
  }
  const groupOffers=[];
  for(const {out,group,keys} of candidates){
    if(keys.some(k=>claims.get(k).size!==1)){out.reason='overlapping-groups';continue}
    out.reason=group.targets.length?'group_equivalent':'already-priced';
    if(group.targets.length)groupOffers.push(group);
  }
  return {groupOutcomes:outcomes,groupOffers,proposedGroupPrices:groupOffers.reduce((n,g)=>n+g.targets.length,0)};
}

// Read verified fresh-generation partitions only. The optional reviewed evidence
// is keyed by the receipt AND the three original IDs. It cannot change source IDs.
export async function reviewJournal({root,generation,expected,pin,versions,proofs=new Map(),...config}){
  const {read}=await import('./ev_fr_after.mjs');
  const {readFile}=await import('node:fs/promises');
  const {join}=await import('node:path');
  const {count}=await read(root,generation,expected,pin);
  const lots=[];
  let parent=null;
  for(let n=0;n<count;n++){
    const dir=join(root,'lot-'+String(n).padStart(6,'0'));
    const raw=await readFile(join(dir,'raw.json'));
    const bytes=await readFile(join(dir,'receipt.json'));
    const r=JSON.parse(bytes);
    if(r.previous!==parent||r.generation!==generation||r.number!==n||
      r.rawSha256!==createHash('sha256').update(raw).digest('hex'))throw Error('partition drift');
    parent=createHash('sha256').update(bytes).digest('hex');
    if(!n)continue;
    const version=versions.get(parent);
    if(!has(version))throw Error('unversioned IRVE review');
    const {checkpoint}=JSON.parse(raw).result;
    const evidence=[];
    for(const {id,detail,observedAt} of checkpoint.verified){
      for(const {node:unit} of detail.evses.edges){
        for(const {node:c} of unit.connectors.edges){
          const key=JSON.stringify([parent,id,unit.pk,c.pk]);
          const extra=proofs.get(key)??{};
          const prices=!!(c.priceComponents?.length||c.complexPricingDetail?.restrictions?.length||c.isChargingFree===true);
          const ref=unit.physicalReference??null;
          evidence.push({station:id,evse:unit.pk,connector:c.pk,reference:ref,physicalReference:ref,observedAt,
            country:detail.countryCode??extra.country,operatorId:detail.operatorId??extra.operatorId,
            site:extra.site,lat:detail.latitude??detail.coordinates?.latitude??extra.lat,lon:detail.longitude??detail.coordinates?.longitude??extra.lon,
            address:detail.address??extra.address,current:c.powerType??extra.current,
            standard:c.standard?.name,power:c.kilowatts,priceEvidence:prices?'present':'missing-in-response',
            tariff:extra.tariff,tariffProof:extra.tariffProof,completeTariff:extra.completeTariff,
            contradiction:extra.contradiction===true||checkpoint.pending.length>0||!!checkpoint.halt});
        }
      }
    }
    lots.push({version,receipt:parent,evidence});
  }
  if(parent!==pin)throw Error('journal changed');
  return reconcileLots({...config,lots});
}

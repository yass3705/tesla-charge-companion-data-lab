// Diagnostic contract for the synthetic transport. Never log response objects.
import {createHash} from 'node:crypto';
const digest=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const duplicates=values=>{
  const seen=new Set(),repeat=new Set();
  for(const v of values)if(seen.has(v))repeat.add(v);else seen.add(v);
  return [...repeat];
};
const count=values=>values.reduce((a,k)=>{a[k]=(a[k]??0)+1;return a},{});
const blocked=/authorization|cookie|token|password|api.?key|session|headers|email|phone|contact|driver|owner|customer|personal|secret|account|comment|description|message/i;
export function business(value){
  if(Array.isArray(value))return value.map(business);
  if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value)
    .filter(([k])=>!blocked.test(k)).map(([k,v])=>[k,business(v)]));
  if(typeof value==='string'&&(/@|Bearer\s|https?:|\beyJ[\w-]+\./i.test(value)))return null;
  return value;
}

export function summarize(trace,checkpoint){
  const missing=checkpoint?.pending??[];
  const stations=[],units=[],plugs=[];
  for(const {id,detail} of checkpoint?.verified??[]){
    stations.push(id);
    for(const {node:e} of detail.evses.edges){
      units.push([id,e.pk]);
      for(const {node:c} of e.connectors.edges)plugs.push([id,e.pk,c.pk]);
    }
  }
  return {run:process.env.GITHUB_RUN_ID??null,attempt:process.env.GITHUB_RUN_ATTEMPT??null,
    revision:process.env.GITHUB_SHA??null,trace,http:count(trace.map(t=>t.http)),
    missing,missingCount:missing.length,causes:count(missing.map(m=>m.reason)),
    stations,units,plugs,duplicates:duplicates(trace.flatMap(t=>t.received??[])),
    next:missing[0]?.id??null,unknownConnectors:missing.map(x=>x.id)};
}

// No matching by proximity. Only externally verified identity evidence can be reviewed.
// No admission of tariffs. Baseline prices remain unchanged, including on partial input.
export function joinReview({evidence,version,points,baseline,receipt}){
  if(!version||!receipt)throw Error('missing provenance');
  const decisions=evidence.map(e=>{
    const candidates=points.filter(p=>p.id===e.reference||p.verifiedAliases?.includes(e.reference));
    const target=candidates.length===1?candidates[0]:null;
    let reason=!candidates.length?'absent':!target?'ambiguous':'confirmed';
    if(!e.reference||!e.station||!e.evse||!e.connector||!e.observedAt)reason='insufficient-evidence';
    else if(target&&(!target.identityVerified||target.country!=='FR'||
      ['operator','site','standard','power'].some(k=>!e[k]||e[k]!==target[k])))reason='incompatible';
    return {station:e.station,evse:e.evse,connector:e.connector,observedAt:e.observedAt,
      reference:e.reference,reason,matched:reason==='confirmed'?target.id:null,
      alias:reason==='confirmed'&&target.id!==e.reference?e.reference:null,sourceReceipt:receipt};
  });
  return {version,decisions,totals:count(decisions.map(x=>x.reason)),baseline:digest(baseline),
    after:digest(baseline),added:0,removed:0,priceChanges:0,imported:false,tccReceipt:null};
}

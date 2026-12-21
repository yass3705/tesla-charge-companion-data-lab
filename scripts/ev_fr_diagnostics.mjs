// Diagnostic contract for the synthetic transport. Never log response objects.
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

export {joinReview,reconcileLots} from './ev_fr_review.mjs';

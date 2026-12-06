/** Provider-first batch contract. Limit to the existing five-site batch size. */
import {CONNECTOR_FIELDS} from './lib/electroverse_direct_client.mjs';
import {isRateLimited} from './lib/electroverse_rate_limit_guard.mjs';

const validId=x=>typeof x==='string'&&/^\d{1,20}$/.test(x);
const unique=x=>new Set(x).size===x.length;
export const textId=x=>typeof x==='string'?x:Number.isSafeInteger(x)&&x>=0?String(x):null;
const validKey=x=>textId(x)!==null&&/^[a-zA-Z0-9_-]{1,80}$/.test(textId(x));
const valid=x=>Array.isArray(x)&&x.length>0&&x.length<=5&&x.every(validId)&&unique(x);
const page='pageInfo{hasNextPage endCursor}';
const fields=`chargingLocationPk evses(first:12) { ${page} edges { node {
  pk physicalReference status connectors { ${page} edges { node { ${CONNECTOR_FIELDS} } } }
} } }`;

export function query(ids){
  if(!valid(ids))throw Error('provider_batch_ids');
  return `query ElectroverseProviderFirstBatch { ${ids.map((k,i)=>`s${i}: chargingLocation(pk:${JSON.stringify(k)}) { ${fields} }`).join(' ')} }`;
}

export function inspectConnection(c){
  if(!c||!Array.isArray(c.edges)||typeof c.pageInfo?.hasNextPage!=='boolean')return null;
  if(c.pageInfo.hasNextPage&&(typeof c.pageInfo.endCursor!=='string'||!c.pageInfo.endCursor||!c.edges.length))return null;
  const nodes=c.edges.map(e=>e?.node);
  if(!nodes.every(n=>validKey(n?.pk))||!unique(nodes.map(n=>textId(n.pk))))return null;
  return {nodes,more:c.pageInfo.hasNextPage};
}
export function reconcile(ids,r){
  if(!valid(ids))throw Error('provider_batch_ids');
  if(isRateLimited(r))return {halt:'provider_wait',verified:[],pending:ids.map(id=>({id,reason:'provider_wait'}))};
  if(r?.status!==200 || !r?.json?.data || r.json.errors?.some(e=>!/^s[0-4]$/.test(e?.path?.[0]??'')))
    return {halt:'provider_batch_unverified',verified:[],pending:ids.map(id=>({id,reason:'provider_batch_unverified'}))};
  const verified=[],pending=[];
  ids.forEach((id,i)=>{
    const alias='s'+i, loc=r.json.data[alias], evses=inspectConnection(loc?.evses);
    if(r.json.errors?.some(e=>e.path?.[0]===alias))
      return pending.push({id,reason:'provider_site_graphql_error'});
    if(textId(loc?.chargingLocationPk)!==id)
      return pending.push({id,reason:'provider_site_identity_unverified'});
    if(!evses)
      return pending.push({id,reason:'evse_detail_or_pagination_unverified'});
    if(evses.more)return pending.push({id,reason:'evse_pages_remaining'});
    for(const evse of evses.nodes){
      const connectors=inspectConnection(evse.connectors);
      if(!connectors)return pending.push({id,reason:'connector_detail_unverified'});
      if(connectors.more)return pending.push({id,reason:'connector_pages_remaining'});
    }
    verified.push({id,detail:loc});
  });
  return {halt:null,verified,pending};
}

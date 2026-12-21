import {resolve} from 'node:path';
import {business} from '../ev_fr_diagnostics.mjs';

// Historical wire formats. Identify this runner truthfully. No mobile-client headers.
export function transport(decode,send,clock=Date.now){
  let blocked=false,requests=0;
  async function request(path,body,tile){
    const started=clock();
    try{
      const response=await send('https://api.electroverse.com/'+path,body);
      const h=response.headers;
      const retryAfter=h.get('retry-after');
      const remaining=h.get('ratelimit-remaining')??h.get('x-ratelimit-remaining');
      const reset=h.get('ratelimit-reset')??h.get('x-ratelimit-reset');
      const status=response.status;
      const result={status,ms:clock()-started,retryAfter,responseHeaders:{retryAfter}};
      if([401,403,429].includes(status)||retryAfter)blocked=true;
      if(remaining!==null&&Number(remaining)<=0||status===429&&reset){
        blocked=true;
        const n=Number(reset);
        result.quotaUntil=reset&&Number.isFinite(n)&&n>0?
          (n>1e12?n:n>1e9?n*1000:clock()+n*1000):253402300799000;
      }
      if(status!==200)return result;
      const bytes=new Uint8Array(await response.arrayBuffer());
      if(bytes.length>20*1024*1024)return {...result,status:0};
      if(tile){
        if(/html|json/i.test(h.get('content-type')||''))return {...result,invalid:true};
        result.tile={...tile,...decode(bytes,tile)};
      }else{
        const {data,errors}=JSON.parse(new TextDecoder().decode(bytes));
        result.json={data:business(data),errors:errors?.map(e=>({path:/^s[0-4]$/.test(e.path?.[0])?[e.path[0]]:[]}))};
      }
      return result;
    }catch{return {status:0,ms:clock()-started}}
  }
  return {
    reserve:()=>!blocked&&++requests<=688,
    project:r=>r,
    tileReply:t=>request('rest/locations/tiles/elastic/'+[t.z,t.x,t.y].join('/'),null,t),
    detailReply:(query,variables)=>request('graphql/',JSON.stringify({
      query:query.replace(/chargingLocationPk\s+evses/g,'chargingLocationPk name address city coordinates operator{name} evses'),variables}))
  };
}

export async function open(){
  if(!process.env.ELECTROVERSE_API_KEY)throw Error('MISSING_HISTORICAL_CONFIGURATION');
  const {decodeInventoryTile}=await import(resolve('historical/scripts/lib/electroverse_inventory_tile.mjs'));
  return transport(decodeInventoryTile,(url,body)=>fetch(url,{
    redirect:'error',signal:AbortSignal.timeout(body?45000:20000),headers:{
      'Api-Key':process.env.ELECTROVERSE_API_KEY,'User-Agent':'TCC-Data-Lab/1.0',
      ...(body?{'Content-Type':'application/json'}:{})},
    ...(body?{method:'POST',body}:{})
  }));
}

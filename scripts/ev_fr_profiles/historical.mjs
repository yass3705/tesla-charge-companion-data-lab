import {resolve} from 'node:path';
import {business} from '../ev_fr_diagnostics.mjs';

const codes=new Set(['ECONNRESET','ECONNREFUSED','ETIMEDOUT','EPIPE','ENOTFOUND','EAI_AGAIN','EHOSTUNREACH','ENETUNREACH',
  'UND_ERR_CONNECT_TIMEOUT','UND_ERR_HEADERS_TIMEOUT','UND_ERR_BODY_TIMEOUT','UND_ERR_SOCKET','UND_ERR_RESPONSE_CONTENT_LENGTH_MISMATCH']);
// Diagnostic only; the request itself is unchanged. Our own deadline is claimed only when the raised error is that
// signal's reason. Everything else stays network_unverified, never a supplier refusal. No message is retained.
export function classify(error,signal,phase){
  const local=signal?.aborted===true&&error===signal.reason&&error?.name==='TimeoutError';
  const code=[error?.cause?.code,error?.code].find(x=>codes.has(x))??null;
  return {transportKind:local?'local_deadline':'network_unverified',transportPhase:phase,transportCode:code};
}
// Historical wire formats. Identify this runner truthfully. No mobile-client headers.
export function transport(decode,send,clock=Date.now){
  let blocked=false,requests=0;
  async function request(path,body,tile){
    const started=clock();
    let phase='await_response',signal,seen={};
    try{
      signal=AbortSignal.timeout(body?45000:20000);
      const response=await send('https://api.electroverse.com/'+path,body,signal);
      phase='response_headers';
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
      seen=result;phase='response_body';
      const bytes=new Uint8Array(await response.arrayBuffer());
      if(bytes.length>20*1024*1024)return {...result,status:0,transportKind:'network_unverified',transportPhase:'body_oversize',transportCode:null};
      phase='response_decode';
      if(tile){
        if(/html|json/i.test(h.get('content-type')||''))return {...result,invalid:true};
        result.tile={...tile,...decode(bytes,tile)};
      }else{
        const {data,errors}=JSON.parse(new TextDecoder().decode(bytes));
        result.json={data:business(data),errors:errors?.map(e=>({path:/^s[0-4]$/.test(e.path?.[0])?[e.path[0]]:[]}))};
      }
      return result;
    }catch(error){return {...seen,status:0,ms:clock()-started,...classify(error,signal,phase)}}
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
  return transport(decodeInventoryTile,(url,body,signal)=>fetch(url,{
    redirect:'error',signal,headers:{
      'Api-Key':process.env.ELECTROVERSE_API_KEY,'User-Agent':'TCC-Data-Lab/1.0',
      ...(body?{'Content-Type':'application/json'}:{})},
    ...(body?{method:'POST',body}:{})
  }));
}

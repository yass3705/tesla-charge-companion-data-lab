import {business} from '../ev_fr_diagnostics.mjs';

// Isolated candidate: deterministic transport diagnostics with injected sender only.
// This module is not registered, cannot initiate a provider request by itself,
// and does not change the admitted historical profile or journal.
export function transportWithDiagnostics(decode,send,clock=Date.now,timeoutSignal=AbortSignal.timeout){
  let blocked=false,requests=0;
  async function request(path,body,tile){
    const started=clock();
    let phase='await_response',result,signal;
    try{
      signal=timeoutSignal(body?45000:20000);
      const response=await send('https://api.electroverse.com/'+path,body,signal);
      phase='response_headers';
      const h=response.headers;
      const retryAfter=h.get('retry-after');
      const remaining=h.get('ratelimit-remaining')??h.get('x-ratelimit-remaining');
      const reset=h.get('ratelimit-reset')??h.get('x-ratelimit-reset');
      const status=response.status;
      result={status,ms:clock()-started,retryAfter,responseHeaders:{retryAfter}};
      if([401,403,429].includes(status)||retryAfter)blocked=true;
      if(remaining!==null&&Number(remaining)<=0||status===429&&reset){
        blocked=true;
        const n=Number(reset);
        result.quotaUntil=reset&&Number.isFinite(n)&&n>0?
          (n>1e12?n:n>1e9?n*1000:clock()+n*1000):253402300799000;
      }
      if(status!==200)return result;
      phase='response_body';
      const bytes=new Uint8Array(await response.arrayBuffer());
      if(bytes.length>20*1024*1024)return {...result,status:0,transportKind:'network_unverified',transportPhase:'body_oversize'};
      phase='response_decode';
      if(tile){
        if(/html|json/i.test(h.get('content-type')||''))return {...result,invalid:true};
        result.tile={...tile,...decode(bytes,tile)};
      }else{
        const {data,errors}=JSON.parse(new TextDecoder().decode(bytes));
        result.json={data:business(data),errors:errors?.map(e=>({path:/^s[0-4]$/.test(e.path?.[0])?[e.path[0]]:[]}))};
      }
      return result;
    }catch(error){
      // Only our own deadline reason before headers is classifiable. Even then
      // the checkpoint remains halted; diagnostics are not permission to retry.
      const local=phase==='await_response'&&signal?.aborted&&error===signal.reason&&error?.name==='TimeoutError';
      return {...result,status:0,ms:clock()-started,transportKind:local?'local_deadline':'network_unverified',transportPhase:phase};
    }
  }
  return {
    reserve:()=>!blocked&&++requests<=688,
    project:r=>r,
    tileReply:t=>request('rest/locations/tiles/elastic/'+[t.z,t.x,t.y].join('/'),null,t),
    detailReply:(query,variables)=>request('graphql/',JSON.stringify({
      query:query.replace(/chargingLocationPk\s+evses/g,'chargingLocationPk name address city coordinates operator{name} evses'),variables}))
  };
}


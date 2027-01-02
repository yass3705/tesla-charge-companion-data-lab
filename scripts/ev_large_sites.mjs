// Sites with more charging points than one answer holds, read to their last page. Shared by the collection outside France and by
// the French one. No transport, no pause and no limit of its own: every call goes through the reader given by the caller.
export const TAIL=30;
const PAGES=5,WINDOW=72e4;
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
// The supplier gives 10,000 sites per map tile at most and drops the others without a word. A tile close to that number is asked
// again in four, and so on; the answer is one tile of the same shape holding every site found. A lost quarter fails the tile.
export const FULL=9500;
const DEEP=14;
export async function wholeTile(read,t){
  const r=await read(t);
  if(r.status!==200||!r.tile||r.tile.ids.length<FULL||t.z>=DEEP)return r;
  const ids=new Set(r.tile.ids),points=new Map(r.tile.pointFeatures.map(p=>[p[0],p]));
  for(const [i,j] of [[0,0],[1,0],[0,1],[1,1]]){
    const q=await wholeTile(read,{...t,z:t.z+1,x:2*t.x+i,y:2*t.y+j});
    if(q.status!==200||!q.tile)return q;
    for(const id of q.tile.ids)ids.add(id);
    for(const p of q.tile.pointFeatures)if(!points.has(p[0]))points.set(p[0],p);
  }
  return {...r,tile:{...r.tile,ids:[...ids],pointFeatures:[...points.values()]}};
}

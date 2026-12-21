import assert from 'node:assert/strict';
const isHash=s=>/^[0-9a-f]{64}$/.test(s??'');
const scope='FR:Electroverse';
export function proposeWork({generation,journal,ledger,parent,maxLots=5}){
 assert(/^fr-live-\d{8}-\d{2}$/.test(generation)&&/^[0-9a-f]{40}$/.test(parent));
 assert(Number.isSafeInteger(maxLots)&&maxLots>0&&maxLots<=5);
 assert(ledger.scope===scope&&ledger.generation===generation);
 let previous=null;
 for(const [number,e] of journal.entries()){
   assert(e.number===number&&e.generation===generation&&e.parent===previous&&isHash(e.digest));
   previous=e.digest;
 }
 const accounted=new Map();
 for(const p of ledger.lots){
   assert(!accounted.has(p.number)&&journal[p.number]?.digest===p.receipt,'journal modified or duplicate consumption');
   assert(['published','replay_noop','held_incomplete'].includes(p.disposition));
   accounted.set(p.number,p);
 }
 const entries=journal.slice(1).filter( e=>!accounted.has(e.number));
 const qualify=entries.filter(e=>e.complete===true).slice(0,maxLots);
 return {scope,generation,expectedPublicTip:parent,knownChainTip:previous,qualify:qualify.map(({number,digest})=>({number,receipt:digest})),
   held:entries.filter(e=>e.complete!==true).map(({number,digest})=>({number,receipt:digest})),publication:false};
}
// A consumer must independently rebuild from the currently served tip before updating public data.
export function checkBeforeApply(plan,{verifiedNativeReceipts,currentPublicTip,currentJournal,rows}){
 assert.equal(plan.expectedPublicTip,currentPublicTip,'public tip moved; rebuild, never force');
 const receipts=new Set(verifiedNativeReceipts);
 for(const l of plan.qualify)assert(receipts.has(l.receipt)&&currentJournal[l.number]?.digest===l.receipt,'complete receipt was replaced');
 assert(rows.every(o=>o.scope===scope&&o.complete===true&&o.identity==='exact'&&receipts.has(o.receipt)));
 const identities=new Set(rows.map(o=>o.pdc));
 assert.equal(identities.size,rows.length,'duplicate ownership or competing offer');
 return rows.length===0?'leave-public-tip-unchanged':'require-protected-review';
}

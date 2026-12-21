import test from 'node:test';
import assert from 'node:assert/strict';
import {proposeWork,checkBeforeApply} from '../scripts/ev_fr_lot_checkpoint.mjs';
const gen='fr-live-20261221-02',scope='FR:Electroverse',tip='a'.repeat(40);
const journal=Array.from({length:9},(_,number)=>({number,generation:gen,parent:number===0?null:(number-1).toString().repeat(64),digest:number.toString().repeat(64),complete:![0,1,6].includes(number)}));
const make=(lots=[],j=journal)=>proposeWork({generation:gen,journal:j,parent:tip,ledger:{scope,generation:gen,lots}});
test('chooses 5 clean lots, quarantines partials, stored exact no-op is not replayed',()=>{
 const first=make();
 assert.deepEqual(first.qualify.map(x=>x.number),[2,3,4,5,7]);
 assert.deepEqual(first.held.map(x=>x.number),[1,6]);
 assert.deepEqual(make([{number:2,receipt:journal[2].digest,disposition:'replay_noop'}]).qualify.map(x=>x.number),[3,4,5,7,8]);
});
test('new append is safe, changed public tip, changed prior receipt or duplicate ownership are not',()=>{
 const p=make(), receipts=p.qualify.map(x=>x.receipt);
 const i={verifiedNativeReceipts:receipts,currentPublicTip:tip,currentJournal:[...journal,{digest:'9'.repeat(64)}],rows:[]};
 assert.equal(checkBeforeApply(p,i),'leave-public-tip-unchanged');
 assert.throws(()=>checkBeforeApply(p,{...i,currentPublicTip:'b'.repeat(40)}),/public tip moved/);
 assert.throws(()=>make([{number:2,receipt:'f'.repeat(64),disposition:'published'}]),/journal modified/);
 const o={scope,complete:true,identity:'exact',receipt:receipts[0],pdc:'FR-TEST'};
 assert.equal(checkBeforeApply(p,{...i,rows:[o]}),'require-protected-review');
 assert.throws(()=>checkBeforeApply(p,{...i,rows:[o,o]}),/duplicate/);
});

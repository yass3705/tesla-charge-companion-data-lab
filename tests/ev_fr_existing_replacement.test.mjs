import test from 'node:test';
import assert from 'node:assert/strict';
import {replaceOffer} from '../scripts/ev_fr_existing_replacement.mjs';
const date='2026-12-21T20:26:19.116Z', priorDate='2026-09-26T23:51:01.604Z', lotReceipt='a'.repeat(64),now=Date.parse('2026-12-21T21:00:00Z');
const pdc='FRBPEE3EA0400410';
function make(){
 const prior={id:'old',provider:'Electroverse',countries:['FR'],verifiedScope:'exact_evse',currency:'EUR',priority:80,evseIds:[pdc],
  pricing:{type:'rules',rules:[{currency:'EUR',billing:'kwh',pricePerKwh:0.79}]},
  metadata:{fetchedAt:priorDate,electroverseLocationPk:'123',electroverseEvsePk:'456',identityMode:'verified-catalog'}};
 const fresh={...structuredClone(prior),id:'isolated',pricing:{type:'rules',rules:[{currency:'EUR',billing:'kwh',pricePerKwh:0.58}]},metadata:{checkedAt:date,sourceStatus:'AVAILABLE'}};
 return {id:pdc,prior,fresh,lotReceipt,observedAt:date,sourceRawSha256:'b'.repeat(64),locationPk:'123',unitPk:'456'};
}
test('only tariff pricing and its explicit evidence change',()=>{
 const x=make(),after=replaceOffer(x.prior,x,{now,lotReceipt});
 assert.deepEqual(after.pricing,x.fresh.pricing);
 assert.deepEqual({...after,pricing:null,metadata:null},{...x.prior,pricing:null,metadata:null});
 assert.deepEqual({...after.metadata,checkedAt:null,tariffUpdateEvidence:null},{...x.prior.metadata,checkedAt:null,tariffUpdateEvidence:null});
});
test('rejects moved prior, wrong provider/link, nonmonotone tariff, subscription or down status',()=>{
 for(const patch of [x=>x.unitPk='000',x=>x.prior.metadata.checkedAt=date,x=>x.prior.subscriptionId='x',
   x=>x.fresh.metadata.sourceStatus='OUTOFORDER',x=>x.fresh.provider='Electra',x=>x.fresh.evseIds=['FRWRONG']]){
  const x=make();patch(x);assert.throws(()=>replaceOffer(x.prior,x,{now,lotReceipt}));
 }
 const x=make();assert.throws(()=>replaceOffer({...x.prior,priority:20},x,{now,lotReceipt}),/preimage/);
});

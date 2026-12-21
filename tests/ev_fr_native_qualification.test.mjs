import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { parseReviewedOwnership, prepareNativeEvidence, toTechnicalProfile } from '../scripts/ev_fr_native_qualification.mjs';
import { reconcileLots } from '../scripts/ev_fr_review.mjs';

const receipt='a'.repeat(64), version='fixture-irve';
const id='FR*ABC*E123';
const entry={id:'10',observedAt:'2026-12-21T15:11:00Z',detail:{
  coordinates:{latitude:48.6,longitude:2.1},address:'A location fixture',operator:{name:'Example operator'}}};
const unit={pk:20,physicalReference:id};
const connector={pk:30,kilowatts:22,standard:{name:'IEC_62196_T2'},priceComponents:[{formattedValue:'0.60 EUR'}]};
const point={id,site:'Fixture site',operator:'Fixture CPO',country:'FR',lat:48.6,lon:2.1,
  address:'A location fixture',power:22,standard:'Type 2',current:'AC'};
const binding={receipt,station:'10',evse:'20',connector:'30',supplierOperatorId:'123',
  reviewStatus:'INDEPENDENT_CONNECTOR_REVIEW_APPROVED',supplierRecord:'https://example.com/fixture-supplier',
  nationalRecord:'https://example.org/fixture-irve',sourceReference:id,targetPdcId:id,
  targetSite:point.site,targetOperator:point.operator};
const registry={schemaVersion:1,approvedPairs:[{supplierOperatorId:'123',nationalOperator:point.operator,country:'FR',
  reviewStatus:'INDEPENDENT_REVIEW_APPROVED',reviewedAt:'2026-12-21',
  evidence:{kind:'explicit_supplier_operator_to_cpo_link',supplierRecord:binding.supplierRecord,
    nationalRecord:binding.nationalRecord,sourceOperatorIdExplicit:true,nationalCpoIdentityExplicit:true}}]};
const doc={schemaVersion:1,registry,bindings:[binding]};
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
const bytes=x=>Buffer.from(JSON.stringify(x));
const ledger=x=>parseReviewedOwnership(bytes(x),hash(bytes(x)));
const base={receipt,entry,unit,connector,targets:new Map([['FRABCE123',[point]]])};

test('maps only exact standards and interior France; denies unknown or inconsistent profile',()=>{
  assert.deepEqual(toTechnicalProfile('IEC_62196_T2',null,null,48.6,2.1),{standard:'Type 2',current:'AC',country:'FR'});
  assert.deepEqual(toTechnicalProfile('IEC_62196_T2_COMBO','DC','FR',48.6,2.1),{standard:'CCS',current:'DC',country:'FR'});
  assert.equal(toTechnicalProfile('CHADEMO',null,null,48.6,2.1).current,'DC');
  assert.equal(toTechnicalProfile('DOMESTIC_F',null,null,48.6,2.1),null);
  assert.equal(toTechnicalProfile('IEC_62196_T2','DC',null,48.6,2.1),null);
  assert.equal(toTechnicalProfile('IEC_62196_T2','AC','BE',48.6,2.1),null);
  assert.equal(toTechnicalProfile('IEC_62196_T2',null,null,50.9,3.8),null);
});
test('refuses incorrect ledger digest, unreviewed and duplicate proofs',()=>{
  assert.throws(()=>parseReviewedOwnership(bytes(doc),'b'.repeat(64)),/digest/);
  assert.throws(()=>ledger({...doc,bindings:[{...binding,reviewStatus:'DRAFT'}]}),/unreviewed/);
  assert.throws(()=>ledger({...doc,bindings:[binding,binding]}),/duplicate/);
});
test('does not infer an operator from a raw name, exact PDC or exact position',()=>{
  const x=prepareNativeEvidence({...base,ownership:parseReviewedOwnership()});
  assert.equal(x.technical,true); assert.equal(x.ownership,false);
  assert.equal(x.input.operatorId,undefined);
});
test('proves exact synthetic fixture identity with reviewed independent registry, without tariff admission',()=>{
  const ownership=ledger(doc);
  const x=prepareNativeEvidence({...base,ownership});
  assert.equal(x.ownership,true); assert.equal(x.input.operatorId,'123');
  const result=reconcileLots({lots:[{evidence:[x.input],receipt,version}],points:[point],registry,
    version,baseline:[]});
  assert.equal(result.decisions[0].reason,'confirmed');
  assert.equal(result.added,0); assert.equal(result.removed,0);
  assert.equal(result.imported,false); assert.equal(result.tccReceipt,null);
});
test('fails closed for moved receipt, technical conflict, ownership ambiguity and incompatible supplier ID',()=>{
  const ownership=ledger(doc);
  assert.equal(prepareNativeEvidence({...base,ownership,receipt:'c'.repeat(64)}).ownership,false);
  assert.equal(prepareNativeEvidence({...base,ownership,connector:{...connector,kilowatts:20}}).ownership,false);
  assert.equal(prepareNativeEvidence({...base,ownership,targets:new Map([['FRABCE123',[point,point]]])}).ownership,false);
  assert.equal(prepareNativeEvidence({...base,ownership,entry:{...entry,detail:{...entry.detail,operatorId:456}}}).ownership,false);
});
test('binding alone never short-circuits the independent G5 operator gate',()=>{
  const ownership=ledger({...doc,registry:{schemaVersion:1,approvedPairs:[]}});
  const x=prepareNativeEvidence({...base,ownership});
  const result=reconcileLots({lots:[{evidence:[x.input],receipt,version}],points:[point],
    registry:ownership.registry,version,baseline:[]});
  assert.notEqual(result.decisions[0].reason,'confirmed');
});

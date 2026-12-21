import {test} from 'node:test';
import assert from 'node:assert/strict';
import {EVIDENCE_PATH,reviewHistoricalExactDraft} from '../scripts/ev_fr_historical_exact_g5_draft.mjs';

const config={path:EVIDENCE_PATH,mode:'draft_rehearsal',promotion:false,requireReview:true};
const now=Date.parse('2026-12-21T17:00:00Z');
const proof={journalVerified:true,irveVerified:true,journalCommit:'a'.repeat(40),
  journalPin:'b'.repeat(64),lotReceipt:'c'.repeat(64),sourceRawSha256:'d'.repeat(64),
  irveReceiptSha256:'e'.repeat(64),irveVersion:'f'.repeat(64),irveRun:12345,
  irveRetrievedAt:'2026-12-21T08:57:52Z'};
const compiler=()=>({ok:true,pricing:{type:'rules',rules:[{scope:'allDay',pricePerKwh:.56,billing:'kwh',currency:'EUR'}]}});
const opts={configuration:config,provenance:proof,compiler,now};
function fixture(){
  const priceComponents=[
    {__typename:'ConsumptionRate',formattedValue:'Consumption rate: €0.56 kWh'},
    {__typename:'TimeRate',formattedValue:'Time rate: €0.00/min'},
    {__typename:'ParkingTimeRate',formattedValue:'Time rate: €0.00/min'},
    {__typename:'ConnectionFee',formattedValue:'Connection fee: €0.00'},
    {__typename:'VAT',formattedValue:'VAT rate: 0%'},
  ];
  const connector={pk:30,kilowatts:22,standard:{name:'IEC_62196_T2'},isChargingFree:false,priceComponents,
    complexPricingDetail:{currency:'EUR',restrictions:[{restrictionTypes:[],priceComponents:[priceComponents[0]]}]}};
  return {id:'FRABCE123',connector,providerTariffGridCount:1,sourceConnectorCount:1,
    sourceOwners:1,nationalOwners:1,aliases:[],reviewedExpectedNumericIds:[],previousOffers:[],
    oldRoute:{site:'IRVE fixture site',distance:2,firstMargin:12,secondMargin:15},
    source:{reference:'FR*ABC*E123',operator:'Fixture Réseau',lat:48.6,lon:2.1,status:'AVAILABLE',
      observedAt:'2026-12-21T15:00:00Z',operatorNumericIds:[],connectors:[connector]},
    point:{id:'FR-ABC-E123',site:'IRVE fixture site',operator:'Fixture Reseau',lat:48.60001,lon:2.1,
      country:'FR',standard:'Type 2',current:'AC',power:22}};
}
const q=(f=fixture(),o=opts)=>reviewHistoricalExactDraft(f,o);
test('explicit exact French draft yields review evidence and never a publishable result or a numeric CPO code',()=>{
 const r=q();assert.equal(r.path,'historical-exact-verified');assert.equal(r.disposition,'ready_for_review');
 assert.equal(r.operatorNumericIdAdded,false);assert.equal(r.admitted,false);assert.equal(r.publishable,false);
 assert.equal(r.tariff.metadata.previewOnly,true);
});
test('default, publish toggles and missing independent receipts cannot grant the alternate path',()=>{
 assert.equal(q(fixture(),{...opts,configuration:null}).why,'not_explicit_draft');
 assert.equal(q(fixture(),{...opts,configuration:{...config,promotion:true}}).why,'not_explicit_draft');
 assert.equal(q(fixture(),{...opts,provenance:{...proof,irveVerified:false}}).why,'unverified_or_stale_inputs');
 assert.equal(q(fixture(),{...opts,provenance:{...proof,lotReceipt:'unverified'}}).why,'unverified_or_stale_inputs');
});
test('colliding owner and conflated nearby stations fail closed',()=>{
 const a=fixture();a.nationalOwners=2;assert.equal(q(a).why,'owner-not-unique');
 const b=fixture();b.sourceOwners=2;assert.equal(q(b).why,'owner-not-unique');
 const c=fixture();c.oldRoute.secondMargin=9.9;assert.equal(q(c).why,'mutual_geo_margin_unproved');
 const d=fixture();d.source.lat=48.601;assert.equal(q(d).why,'current-detail-gps-drift');
 const e=fixture();e.oldRoute.site='different physical site';assert.equal(q(e).why,'no-mutual-site');
});
test('cross-country and unsupported/external alias cannot qualify',()=>{
 const a=fixture();a.source.country='BE';assert.equal(q(a).why,'cross_country_or_outside_verified_pilot');
 const b=fixture();b.point.country='BE';assert.equal(q(b).why,'cross_country_or_outside_verified_pilot');
 const c=fixture();c.aliases=['FR*ABC*E124'];assert.equal(q(c).why,'alias_or_uncertain_reference');
 const d=fixture();d.source.reference='FR/ABC/E123';assert.equal(q(d).why,'unsupported-full-identifier');
});
test('numeric contradiction vetoes despite exact labels; a missing numeric is not invented',()=>{
 const a=fixture();a.source.operatorNumericIds=['7'];a.reviewedExpectedNumericIds=['8'];
 assert.equal(q(a).why,'numeric_operator_contradiction');
 a.reviewedExpectedNumericIds=['7'];assert.equal(q(a).disposition,'ready_for_review');
 a.source.operatorNumericIds=['7','9'];assert.equal(q(a).why,'numeric_operator_contradiction');
 const b=fixture();b.source.operator='Other CPO';assert.equal(q(b).why,'operator_label_not_independently_corroborated');
});
test('missing/stale and excluded statuses are distinguished from explicit unknown',()=>{
 const a=fixture();delete a.source.status;assert.equal(q(a).why,'missing_or_unrecognized_status');
 const b=fixture();b.source.observedAt='2026-12-13T15:00:00Z';assert.equal(q(b).why,'unverified_or_stale_inputs');
 const c=fixture();c.source.status='UNKNOWN';assert.equal(q(c).disposition,'review_unknown_status');assert.equal(q(c).publishable,false);
 const d=fixture();d.source.status='OUTOFORDER';assert.equal(q(d).why,'explicit_non_operational');
 assert.equal(q(fixture(),{...opts,provenance:{...proof,irveRetrievedAt:'2026-12-01T04:00:00Z'}}).why,'unverified_or_stale_inputs');
});
test('same power does not conflate AC/DC, multiple independent grids, or missing fee',()=>{
 const a=fixture();a.connector.standard={name:'IEC_62196_T2_COMBO'};assert.equal(q(a).why,'connector-profile-not-unique');
 const b=fixture();b.providerTariffGridCount=2;assert.equal(q(b).why,'multiple_or_uncertain_connector_tariff_grids');
 const c=fixture();c.connector.priceComponents.splice(3,1);assert.equal(q(c).why,'missing_or_ambiguous_grid_component');
});

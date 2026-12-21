import {test} from 'node:test';
import assert from 'node:assert/strict';
import {qualifyGrid} from '../scripts/ev_fr_pricing_qualification.mjs';
function fixture(){
  const priceComponents=[
    {__typename:'ConsumptionRate',formattedValue:'Consumption rate: €0.36 kWh'},
    {__typename:'TimeRate',formattedValue:'Time rate: €0.00/min'},
    {__typename:'ParkingTimeRate',formattedValue:'Time rate: €0.00/min'},
    {__typename:'ConnectionFee',formattedValue:'Connection fee: €0.00'},
    {__typename:'VAT',formattedValue:'VAT rate: 0%'},
  ];
  return {id:'FRABCE123',point:{id:'FR*ABC*E123'},source:{status:'AVAILABLE',observedAt:'2026-12-21T15:00:00Z'},
    previousOffers:[],connector:{isChargingFree:false,priceComponents,complexPricingDetail:{currency:'EUR',
      restrictions:[{restrictionTypes:[],timeRestrictions:null,durationRestrictions:null,dateRestrictions:null,weekdayRestrictions:null,
        priceComponents:[priceComponents[0]]}]}}};
}
const compiler=()=>({ok:true,pricing:{type:'rules',rules:[{scope:'allDay',pricePerKwh:.36,billing:'kwh',currency:'EUR'}]}});
const now=Date.parse('2026-12-21T17:00:00Z');
const qual=x=>qualifyGrid(x,{compiler,now});
test('complete exact preview never includes publication approval',()=>{
  const q=qual(fixture());assert(q.ok);assert.equal(q.offer.metadata.previewOnly,true);
  assert.equal(q.offer.metadata.publication,false);assert.equal(q.offer.pricing.rules[0].pricePerKwh,.36);
});
test('missing fee is not silently replaced by zero',()=>{
  const x=fixture();x.connector.priceComponents.splice(3,1);
  assert.equal(qual(x).reason,'missing_or_ambiguous_grid_component');
});
test('available and busy pass; explicit outage, incompletely timestamped or stale do not',()=>{
  const x=fixture();x.source.status='CHARGING';assert(qual(x).ok);
  x.source.status='UNKNOWN';assert(qual(x).ok);assert.equal(qual(x).activeStatus,false);
  x.source.status='OUTOFORDER';assert.equal(qual(x).reason,'explicit_non_operational');
  x.source.status='AVAILABLE';x.source.observedAt='2026-12-08T15:00:00Z';
  assert.equal(qual(x).reason,'freshness_unproved');
  x.source.observedAt='2026-12-21T15:00:00';assert.equal(qual(x).reason,'freshness_unproved');
});
test('holds subscription mismatch or group-only old tariff when comparing exact prior offer',()=>{
  const x=fixture();x.previousOffers=[{provider:'Electroverse',countries:['FR'],
    subscriptionId:'paid-plan',verifiedScope:'exact_evse',evseIds:['FR*ABC*E123']}];
  assert.equal(qual(x).reason,'existing_tariff_scope_or_subscription_ambiguous');
  delete x.previousOffers[0].subscriptionId;
  x.previousOffers[0].verifiedScope='exact_evse_group';
  assert.equal(qual(x).reason,'existing_tariff_scope_or_subscription_ambiguous');
});
test('cannot use foreign currency, implicit zero, duplicate components or unknown restrictions',()=>{
  const a=fixture();a.connector.complexPricingDetail.currency='GBP';assert(!qual(a).ok);
  const b=fixture();b.connector.priceComponents[0].formattedValue='Consumption rate: €0.00 kWh';assert(!qual(b).ok);
  const c=fixture();c.connector.priceComponents.push(c.connector.priceComponents[0]);assert(!qual(c).ok);
  const d=fixture();d.connector.complexPricingDetail.restrictions[0].restrictionTypes=['MEMBERSHIP'];assert(!qual(d).ok);
  const e=fixture();e.connector.complexPricingDetail.restrictions[0].dateRestrictions={endDate:'2026-12-22'};assert(!qual(e).ok);
});

test('accepts explicit historical provider time/duration markers and a past open date',()=>{
  const x=fixture();
  const r=x.connector.complexPricingDetail.restrictions[0];
  r.restrictionTypes=['TIME_BASED','DURATION_BASED','DATE_BASED'];
  r.timeRestrictions={startTime:'20:00:00',endTime:'08:00:00'};
  r.durationRestrictions={minDurationSeconds:7200,maxDurationSeconds:null};
  r.dateRestrictions={startDate:'2024-10-24',endDate:null};
  assert(qual(x).ok);
  r.durationRestrictions=null;assert(!qual(x).ok);
});

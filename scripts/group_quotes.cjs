const assert=require('node:assert/strict');
const pricing=require(process.cwd()+'/prod/runtime-overrides/assets/v9/pricing-engine.js');
const samples=require(process.cwd()+'/quotes.json');
let changed=0,equal=0,held=0;
for(const [a,b] of samples){
 assert.equal(a.id,b.id);assert.deepEqual(a.evseIds,b.evseIds);
 const quotes=[a,b].map(o=>pricing.evaluateOffer(o,{startAt:'2026-12-20T12:00:00Z',timeZone:'Europe/Paris',energyKwh:20,chargingMinutes:30,durationMinutes:30,postChargeMinutes:0,startSoc:20,targetSoc:80}));
 if(!quotes.every(q=>q.complete&&q.totalEur>0&&Number.isFinite(q.totalEur)))held++;
 else if(quotes[0].totalEur===quotes[1].totalEur)equal++;
 else changed++;
}
console.log('ENGINE',JSON.stringify({changed,equal,held}));

assert.equal(held,0);
const adapter=require(process.cwd()+'/prod/runtime-overrides/assets/v9/adapters/france-emsp-compact.js');
const bridge=require(process.cwd()+'/prod/v9-production-shell/bridge.js');
const actual=require(process.cwd()+'/actual.json');
let accepted=0,raw=0,qualified=0;
for(const [,b] of samples){
 const [rule]=adapter.offerRulesFromPlatformOffers([b]);
 assert(rule);
 const id=actual[b.id];
 if(bridge.offerAppliesToEvseGroup(rule,new Set([id]),new Set()))raw++;
 if(bridge.offerAppliesToEvseGroup(rule,new Set(b.evseIds),new Set()))accepted++;
 const scoped={...rule,evseIds:[id]};
 assert(!bridge.offerAppliesToEvseGroup(scoped,new Set(['UNRELATED']),new Set()));
 assert(bridge.offerAppliesToEvseGroup(scoped,new Set([id]),new Set()));
 qualified++;
}
console.log('ADAPTER',accepted,'raw IRVE',raw,'explicit crosswalk simulation',qualified);
assert.equal(accepted,samples.length);

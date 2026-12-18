const fs=require('fs'),z=require('zlib'),assert=require('assert/strict');
const base=process.cwd()+'/runtime-overrides/assets/v9/';
const adapter=require(base+'adapters/direct-offers.js'),national=require(base+'adapters/national-compact.js'),engine=require(base+'data-engine.js'),session=require(process.argv[4]+'/session-engine.js');
const rules=adapter.normalizePayload(JSON.parse(fs.readFileSync(process.argv[2]))).offerRules.filter(o=>o.id==='lidl-plus-ac').map(rule=>({rule,source:{id:'france-canonical-direct-offers'}}));
let count=0;
for(const row of JSON.parse(z.gunzipSync(fs.readFileSync(process.argv[3])))){
 if(!/lidl/i.test(row[5]))continue;
 const station=national.normalizeRow(row,{countryCode:'FR',sourceId:'france-national',queryDate:'2026-12-18'});
 const [merged]=engine.applyOfferRules([station],rules);
 if(!merged.offers.length)continue;
 for(const e of merged.evses){ if(e.connectors[0].kind!=="AC"||e.connectors[0].powerKw!==22)continue; const quote=session.evaluateStation({...merged,evses:[e]},{startAt:'2026-12-18T12:00:00Z',durationMinutes:60,chargingMinutes:60,energyKwh:5,targetCurrency:'EUR'});
 if(quote.best){
   assert.equal(quote.best.total,1.45);
   if(!count)console.log(row[0],quote.best.evseId,quote.best.total);
   count++;}
 }
}
console.log('Lidl AC22',count);
assert.ok(count>0);

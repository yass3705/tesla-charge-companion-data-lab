import { test } from 'node:test';
import assert from 'node:assert/strict';
import { classifyStrict, replay, spatialPairs } from '../scripts/ev_fr_historical_identity.mjs';

const s={id:'site',lat:48.6,lon:2.1};
const location={pk:'10',lat:48.6,lon:2.1};
const source={reference:'FR*ABC*E123',operator:'Fixture Réseau',lat:48.6,lon:2.1};
const point={id:'FR-ABC-E123',site:'site',operator:'Fixture Reseau',lat:48.6,lon:2.1,standard:'Type 2',current:'AC',power:22};
const ac={pk:30,kilowatts:22,standard:{name:'IEC_62196_T2'}};
const dc={pk:31,kilowatts:22,standard:{name:'IEC_62196_T2_COMBO'}};
const base={source,point,oldRoute:{site:'site'},nationalOwners:1,sourceOwners:1,sourceConnectors:[ac,dc]};
test('historic mutual-nearest accepts exact separated placement',()=>{
  assert.equal(spatialPairs([s],[location]).get('10').site,'site');
  assert.equal(spatialPairs([s],[{...location,lat:48.60025}]).size,0);
});
test('historic mutual-nearest rejects second candidate within 10 metres on either side',()=>{
  assert.equal(spatialPairs([s,{...s,id:'other',lat:48.60005}],[location]).size,0);
  assert.equal(spatialPairs([s],[location,{...location,pk:'11',lat:48.60005}]).size,0);
});
test('valid technical match uses only one connector, never equal AC/DC kW alone',()=>{
  assert.equal(classifyStrict(base).connector.pk,30);
  assert.equal(classifyStrict({...base,sourceConnectors:[dc]}).state,'connector-profile-not-unique');
  assert.equal(classifyStrict({...base,sourceConnectors:[ac,{...ac,pk:43}]}).state,'connector-profile-not-unique');
});
test('same GPS or partial/special identifiers do not admit an identity',()=>{
  assert.equal(classifyStrict({...base,source:{...source,reference:'E123'}}).state,'unsupported-full-identifier');
  assert.equal(classifyStrict({...base,source:{...source,reference:'FR/ABC/E123'}}).state,'unsupported-full-identifier');
  assert.equal(classifyStrict({...base,oldRoute:null}).state,'no-mutual-site');
});
test('independent source/IRVE disagreement and nonunique ownership fail closed',()=>{
  assert.equal(classifyStrict({...base,source:{...source,operator:'Another operator'}}).state,'operator-not-corroborated');
  assert.equal(classifyStrict({...base,sourceOwners:2}).state,'owner-not-unique');
  assert.equal(classifyStrict({...base,nationalOwners:2}).state,'owner-not-unique');
  assert.equal(classifyStrict({...base,source:{...source,lat:48.601}}).state,'current-detail-gps-drift');
});
test('known and genuinely new fixture PDCs remain distinct; no tariff/write output',()=>{
  const target2={...point,id:'FR-ABC-E124'};
  const site={...s,points:[point,target2]};
  const raw={id:'10',detail:{operator:{name:'Fixture Reseau'},coordinates:{latitude:s.lat,longitude:s.lon},
    evses:{edges:[{node:{pk:20,status:'AVAILABLE',physicalReference:'FR*ABC*E123',connectors:{edges:[{node:ac}]}}},
    {node:{pk:21,status:'AVAILABLE',physicalReference:'FR*ABC*E124',connectors:{edges:[{node:ac}]}}}]}}};
  const r=replay({stations:[site],locations:[location],verified:[raw],historic:new Map([['10',new Set(['FRABCE123'])]]),
    published:new Set(['FRABCE123'])});
  assert.equal(r.counts.alreadyPublishedElectroversePdc,1);
  assert.equal(r.counts.newVsPinnedElectroversePdc,1);
  assert.equal(r.uniqueStrictCandidates,2);assert.equal(r.publication,false);assert.equal(r.admittedTariffs,0);
});

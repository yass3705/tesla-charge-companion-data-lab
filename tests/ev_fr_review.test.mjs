import test from 'node:test';
import assert from 'node:assert/strict';
import {joinReview,reconcileLots} from '../scripts/ev_fr_diagnostics.mjs';

const registry={schemaVersion:1,approvedPairs:[{supplierOperatorId:'12',nationalOperator:'Réseau test',
  country:'FR',reviewStatus:'INDEPENDENT_REVIEW_APPROVED',reviewedAt:'2026-12-21',
  evidence:{kind:'explicit_supplier_operator_to_cpo_link',supplierRecord:'provider-fixture',
  nationalRecord:'cpo-fixture',sourceOperatorIdExplicit:true,nationalCpoIdentityExplicit:true}}]};
const profile={country:'FR',site:'site-A',current:'DC',standard:'CCS',power:150};
const p={...profile,operator:'Réseau test',id:'FR*ABC*E0012A',lat:48,lon:2,address:'1 rue test'};
const e={...profile,operatorId:12,station:'s',evse:'e',connector:'c',reference:p.id,
  observedAt:'2026-12-21T08:00:00Z',priceEvidence:'present'};
const baseline=[{id:'keep',price:1}];
const config={version:'v2',registry,points:[p],baseline};
const lot=(receipt,items,version='v2')=>({receipt,evidence:items,version});
const run=(change={},options={})=>joinReview({...config,receipt:'one',evidence:[{...e,...change}],...options}).decisions[0];
const alias={level:'pdc',from:'FR*OLD*E0012A',to:p.id,reviewed:true,proof:'review-1',version:'v2',site:p.site};

test('exact and documented separators retain raw values including zeroes and suffix',()=>{
  assert.equal(run().method,'exact');
  const raw=' fr-abc*e 0012a ';
  const r=run({reference:raw});
  assert.equal(r.reference,raw);
  assert.equal(r.matched,p.id);
  assert.equal(r.method,'normalized');
  for(const code of ['FRABCE12A','FRABCE0012B','FRABCE0012','FRXYZE0012A','FR/ABC/E0012A','FRABCE0012A9','FRABCE0012Ａ']){
    assert.equal(run({reference:code}).matched,null,code);
  }
});

test('truncation and local IDs only suggest, missing price is a separate dimension',()=>{
  for(const reference of ['0012A','12A','FRABCE00','FR/ABC/E0012A']){
    const r=run({reference});
    assert.equal(r.reason,'partial-or-special-hint');
    assert.deepEqual(r.candidates,[p.id]);
    assert.equal(r.assignable,false);
  }
  const r=run({priceEvidence:'missing-in-response'});
  assert.equal(r.reason,'confirmed');
  assert.equal(r.priceEvidence,'missing-in-response');
  assert.equal(run({site:null,reference:'Z99'}).reason,'no-candidate-in-version');
  assert.equal(run({site:null,reference:null}).reason,'insufficient-evidence');
});

test('attested single PDC alias only, no inference by prefix, stale and ambiguous links rejected',()=>{
  const old={reference:alias.from};
  assert.equal(run(old,{aliases:[alias]}).alias.proof,'review-1');
  assert.equal(run({reference:'FROLDE0012B'},{aliases:[alias]}).matched,null);
  for(const change of [{level:'station'},{version:'v1'},{reviewed:false},{proof:''},{site:'moved'}]){
    assert.equal(run(old,{aliases:[{...alias,...change}]}).matched,null);
  }
  assert.equal(run(old,{aliases:[alias,{...alias,to:'FRABCE999'}]}).matched,null);
  assert.equal(run(old,{aliases:[alias],points:[p,{...p,id:alias.from}]}).matched,null);
});

test('G5 CPO proof, country, physical and technical contradictions reserve the point',()=>{
  assert.equal(run({}, {registry:undefined}).g5,'independent_operator_equivalence_missing');
  for(const change of [{operatorId:99},{country:'ES'},{physicalReference:'FRABCE999'},{site:'moved'},
    {current:'AC'},{standard:'Type 2'},{power:145},{power:0},{observedAt:null},{connector:null}]){
    assert.equal(run(change).matched,null,JSON.stringify(change));
  }
});

test('operator with address or GPS can locate a site, never an EVSE on its own',()=>{
  const local={site:null,lat:48.00005,lon:2};
  assert.equal(run(local).matched,p.id);
  assert.equal(run({site:null,address:'  1 RUE   test '}).matched,p.id);
  assert.equal(run({...local,lat:48.001}).matched,null);
  assert.equal(run({...local,reference:'unknown'}).reason,'site-only');
  const parking={...p,id:'FRABCE0022A',site:'site-B'};
  assert.equal(run(local,{points:[p,parking]}).reason,'ambiguous');
  assert.equal(run({...local,reference:'2A'},{points:[p,parking]}).reason,'ambiguous');
  assert.equal(run({},{points:[p,{...p,id:'fr-abc-e0012a'}]}).reason,'ambiguous');
});

test('national recheck invalidates earlier claims in both directions; version and replay recorded',()=>{
  const a=lot('a',[e],'v1'),b=lot('b',[{...e,connector:'second'}]);
  const review=lots=>reconcileLots({...config,lots});
  assert.equal(review([a]).totals.confirmed,1);
  const national=review([a,b,a]);
  assert.equal(national.lots,2);
  assert.equal(national.totals['ownership-conflict'],2);
  assert.ok(national.decisions.every(d=>d.matched===null&&!d.assignable));
  assert.equal(national.decisions[0].observedVersion,'v1');
  assert.equal(national.decisions[0].reviewVersion,'v2');
  assert.equal(national.baseline,national.after);
  assert.deepEqual([national.added,national.removed,national.priceChanges,national.tccReceipt],[0,0,0,null]);
  assert.throws(()=>review([a,{...b,receipt:'a'}]),/conflicting receipt/);
  const q={...p,id:'FRABCE500'};
  const divergent=reconcileLots({...config,points:[p,q],lots:[a,lot('c',[{...e,reference:q.id}])]});
  assert.equal(divergent.totals['ownership-conflict'],2);
});

test('an open lot is recomputed on a newer IRVE version without rewriting original evidence',()=>{
  const a=lot('a',[e],'v1');
  assert.equal(joinReview({...config,...a,points:[]}).totals['no-candidate-in-version'],1);
  const second=reconcileLots({...config,lots:[a]});
  assert.equal(second.decisions[0].matched,p.id);
  assert.equal(a.version,'v1');
  assert.equal(second.imported,false);
});

const tariff={channel:'Electroverse',currency:'EUR',tax:'TTC',subscription:'public',
  energy:[{pricePerKwh:0.42}],fees:[{kind:'parking',rate:3,unit:'hour',afterMinutes:30}],
  hours:['all-day'],conditions:['plugged'],validFrom:'2026-12-01T00:00:00Z',validUntil:'2027-01-01T00:00:00Z'};
const both=[p,{...p,id:'FRABCE0012B'}];
const unnamed=['1','2'].map(k=>({...e,reference:null,evse:'unit'+k,connector:'plug'+k,
  tariff,completeTariff:true,tariffProof:'provider-'+k,status:'OUTOFORDER'}));
const g={...profile,station:'s',proof:'proof-2',version:'v2',stationConfirmed:true,
  sourceComplete:true,irveComplete:true,contradiction:false,receipts:['one'],
  targetIds:both.map(x=>x.id),sourceKeys:unnamed.map(x=>JSON.stringify([x.station,x.evse,x.connector])),
  fallback:{method:'address',exactAddressConfirmed:true,reviewStatus:'INDEPENDENT_SCOPE_REVIEW_APPROVED',
    reviewedAt:'2026-12-21',sourceRecord:'source',nationalRecord:'national',country:'FR',stationId:p.site,
    uniqueSiteCandidates:1,pdcScopeReviewed:true,connectorAndPowerReviewed:true,tariffHomogeneityReviewed:true,
    targetPdcIds:both.map(x=>x.id)}};
const grouped=(changes={},overrides={})=>joinReview({...config,receipt:'one',points:both,evidence:unnamed,
  groups:[{...g,...changes}],...overrides});
test('complete equivalent group covers both PDCs without alias, inherited status or arbitrary pairing',()=>{
  const r=grouped(),offer=r.groupOffers[0];
  assert.equal(r.proposedGroupPrices,2);
  assert.deepEqual(offer.targets,[...g.targetIds].sort());
  assert.equal(offer.mode,'group_equivalent');
  assert.equal(offer.not_physical_match,true);
  assert.ok(r.decisions.every(x=>!x.matched&&!x.alias&&!x.assignable));
  for(const key of ['status','alias','evse','connector','physicalReference'])assert.ok(!(key in offer));
  assert.deepEqual(offer.tariff,tariff);
  assert.deepEqual(grouped({},{points:[...both].reverse(),evidence:[...unnamed].reverse()}).groupOffers,r.groupOffers);
  assert.deepEqual(reconcileLots({...config,lots:[lot('one',unnamed),lot('one',unnamed)],groups:[g],points:both}).groupOffers,r.groupOffers);
});
test('exact and reviewed aliases removed before allocating group prices',()=>{
  for(const reference of [p.id,alias.from]){
    const r=grouped({},{evidence:[{...unnamed[0],reference},unnamed[1]],aliases:[alias]});
    assert.deepEqual(r.groupOffers[0].alreadyMatched,[p.id]);
    assert.deepEqual(r.groupOffers[0].targets,[both[1].id]);
  }
  const existing={channel:'Electroverse',pdc:p.id,tariff};
  assert.deepEqual(grouped({},{baseline:[existing]}).groupOffers[0].targets,[both[1].id]);
  assert.equal(grouped({},{baseline:[{...existing,tariff:{...tariff,fees:[]}}]}).proposedGroupPrices,0);
});
test('incomplete or incompatible inventory, station conflict, overlap and unsupported tariff rejected',()=>{
  for(const change of [{version:'v1'},{sourceComplete:false},{irveComplete:false},{stationConfirmed:false},
    {contradiction:true},{fallback:{...g.fallback,uniqueSiteCandidates:2}},{receipts:['wrong']}]){
    assert.equal(grouped(change).proposedGroupPrices,0);
  }
  for(const options of [{points:[p]},{evidence:[unnamed[0]]},{groups:[g,{...g,proof:'competing'}]},
    {registry:undefined},{points:[p,{...both[1],power:149}]}]){
    assert.equal(grouped({},options).proposedGroupPrices,0);
  }
  for(const delta of [{standard:'Type 2'},{power:149},{current:'AC'},{reference:'12B'},{completeTariff:false},
    {site:'other'},{tariffProof:null},{priceEvidence:'missing-in-response'},
    ...[{fees:[]},{subscription:'member'},{hours:['night']},{currency:'CHF'},{conditions:[]},
        {energy:[{pricePerKwh:0.43}]}].map(diff=>({tariff:{...tariff,...diff}}))]){
    const r=grouped({},{evidence:[unnamed[0],{...unnamed[1],...delta}]});
    assert.equal(r.proposedGroupPrices,0,JSON.stringify(delta));
  }
});
test('group can close across two lots, one lot alone cannot claim completeness',()=>{
  const groups=[{...g,receipts:['a','b']}];
  const a=lot('a',[unnamed[0]]),b=lot('b',[unnamed[1]]);
  const go=lots=>reconcileLots({...config,lots,points:both,groups});
  assert.equal(go([a]).proposedGroupPrices,0);
  assert.equal(go([a,b]).proposedGroupPrices,2);
  assert.deepEqual(go([a,b]).groupOffers,go([b,a]).groupOffers);
});

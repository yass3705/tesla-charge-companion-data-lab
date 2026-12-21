import test from 'node:test';
import assert from 'node:assert/strict';
import {recommend,archivedCursor} from '../scripts/ev_fr_deferred_offline.mjs';
const a={generation:'fr-live-20261221-01',origin:'a'.repeat(64),now:Date.parse('2026-12-21T20:00:00Z')};
const x={id:'123',reason:'page_budget'};
test('only same-site same-generation receipt-bound cursor resumes',()=>{
 assert.equal(recommend(x,a),'restart_only_this_site');
 const provenCursor={locationId:x.id,generation:a.generation,sourceReceipt:a.origin,savedPagesHash:'b'.repeat(64),cursor:'mock',hasNext:true};
 assert.equal(recommend({...x,provenCursor},a),'resume_proven_cursor');
 assert.equal(recommend({...x,provenCursor:{...provenCursor,locationId:'456'}},a),'restart_only_this_site');
});
test('access and backoff trump a possible retry',()=>{
 assert.equal(recommend({...x,httpStatus:403},a),'stop_access');
 assert.equal(recommend({...x,httpStatus:429},a),'hold_backoff');
 assert.equal(recommend({...x,retryAfterUtc:'2026-12-21T21:00:00Z'},a),'hold_backoff');
});
test('unknown GraphQL error is not a deletion',()=>{
 const g={id:'456',reason:'provider_site_graphql_error'};
 assert.equal(recommend({...g,errorCode:'SITE_NOT_FOUND'},a),'unclassified_requires_proof');
 assert.equal(recommend({...g,errorCode:'SITE_NOT_FOUND',explicitSiteError:true},a),'terminal_confirmed');
 assert.equal(recommend({...g,errorCode:'TIMEOUT',explicitSiteError:true},a),'transient_bounded_retry');
});
test('archived cursor needs an unbroken deduplicated chain from page one',()=>{
 const make=(after,end,pk)=>({after,observedAt:'2026-12-21T18:00:00Z',detail:{chargingLocationPk:'123',
   evses:{pageInfo:{hasNextPage:true,endCursor:end},edges:[{node:{pk}}]}}});
 assert.equal(archivedCursor('123',[make(null,'first',1),make('first','next',2)],a.origin).cursor,'next');
 assert.equal(archivedCursor('123',[make(null,'first',1),make('incorrect','next',2)],a.origin),null);
 assert.equal(archivedCursor('123',[make(null,'first',1),make('first','next',1)],a.origin),null);
});

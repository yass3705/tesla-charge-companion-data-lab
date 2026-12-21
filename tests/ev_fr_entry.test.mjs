import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {resolve,join} from 'node:path';
import {tmpdir} from 'node:os';
import {mkdtemp,rm} from 'node:fs/promises';
import {dispatch,reserve} from '../scripts/ev_fr_entry.mjs';
import {supplierGate} from '../scripts/ev_fr_access.mjs';

const source=resolve(process.env.HISTORY_DIR);
const settings={source,run:'1234567890',attempt:'1',revision:'a'.repeat(40)};
const bare=async t=>{
  const dir=await mkdtemp(join(tmpdir(),'fr-test-'));
  t.after(()=>rm(dir,{recursive:true,force:true}));
  execFileSync('git',['init','--bare','-q',dir]);
  return 'file://'+dir;
};
test('provider rejects missing, unreviewed and synthetic profiles before storage or network',async()=>{
  for(const id of [undefined,'fixture','unknown','../fixture']){
    await assert.rejects(dispatch({...settings,kind:'provider',id}),/NO_VERIFIED_ACCESS|UNREVIEWED_PROFILE/);
  }
  assert.throws(()=>supplierGate('fixture','fixture',Date.UTC(2101,0)),/EXPIRED_PROFILE/);
});
test('same collect entry, fresh inventory, 2 verified partitions, no replay writes',async t=>{
  const url=await bare(t);
  const opts={...settings,url,kind:'fixture',id:'fixture'};
  const a=await dispatch(opts);
  assert.equal(a.writes,3);
  const control=JSON.parse(execFileSync('git',['--git-dir',url.slice(7),'show','refs/heads/ev-fr-control/fr-synthetic-1234567890:control.json']));
  assert.equal(control.review.lots,2);
  assert.equal(control.review.imported,false);
  assert.equal(Object.keys(control.versions).length,2);
  const b=await dispatch({...opts,attempt:'2'});
  assert.equal(b.writes,0);
  assert.equal(b.base,a.base);
});
test('uncertain request survives runner loss and stops a second run',async t=>{
  const url=await bare(t);
  const start={generation:'fr-synthetic-12345678',number:0,stage:'in-flight',run:'1',attempt:'1'};
  await reserve(url,start);
  await assert.rejects(reserve(url,{...start,run:'2'}));
  await assert.rejects(reserve(url,{...start,stage:'verified',attempt:'2'}));
  await reserve(url,{...start,stage:'blocked',stop:'access',due:0});
  await assert.rejects(reserve(url,{...start,number:1}));
});

test('admission IRVE requires pinned tip, accepted source and both file digests',async()=>{
  const {decode}=await import('../scripts/ev_fr_irve.mjs');
  const {gzipSync}=await import('node:zlib');
  const {createHash}=await import('node:crypto');
  const hash=x=>createHash('sha256').update(x).digest('hex');
  const all=gzipSync(JSON.stringify([['site','','',45,3,'op',1,[],[['x','IRVE · CCS 50 kW','DC',50,1,[],['FRABCE01']]]]]));
  function run(state,parent,body=all){
    const receipt=JSON.stringify({state,source:'FR:irve_national',runId:1,sourceRetrievedAt:'2026-12-21T00:00:00Z',allSha256:hash(all)});
    const manifest=JSON.stringify({files:{'runtime/data/v9/france-static/all.json.gz':hash(all),'snapshot-inputs/FR/irve-renewal.json':hash(receipt)}});
    const current=JSON.stringify({revision:'base',manifestSha256:hash(manifest)});
    return decode(p=>p==='current.json'?current:p==='data-manifest.json'?manifest:p.endsWith('.gz')?body:receipt,'tip',parent);
  }
  assert.equal(run('accepted','base').points[0].id,'FRABCE01');
  assert.throws(()=>run('fallback','base'));
  assert.throws(()=>run('accepted','other'));
  assert.throws(()=>run('accepted','base','bad'));
});

test('pinned historical profile, no network, stop and quota',async()=>{
  const {transport}=await import('../scripts/ev_fr_profiles/historical.mjs');
  assert.equal(supplierGate('provider','historical',Date.UTC(2026,11,21)).country,'FR');
  for(const status of [401,403,429]){
    const client=transport(null,async()=>new Response(null,{status,headers:{
      'Retry-After':'1000','RateLimit-Reset':'1300','RateLimit-Remaining':'0'}}),()=>1000);
    assert.ok(client.reserve());
    const r=await client.tileReply({z:9,x:1,y:2});
    assert.equal(r.status,status);
    assert.equal(r.quotaUntil,1301000);
    assert.equal(r.retryAfter,'1000');
    assert.equal(client.reserve(),false);
  }
  const client=transport(null,async(url,payload)=>{
    assert.match(JSON.parse(payload).query,/operator\{name\}/);
    return Response.json({data:{s0:{chargingLocationPk:'1',cookie:'unsafe',operator:{name:'Example'}}}});
  });
  const result=await client.detailReply('chargingLocationPk evses', {});
  assert.deepEqual(result.json.data.s0,{chargingLocationPk:'1',operator:{name:'Example'}});
});
test('pilot skips conflicting, exterior and missing inventory positions',async()=>{
  const {interior}=await import('../scripts/ev_fr_after.mjs');
  const ids=['1','2','3','4'];
  assert.deepEqual(interior({allIds:ids,tiles:{a:{ids,pointFeatures:[
    ['1',49,2],['2',49,2],['3',51,3]]},b:{ids:['2'],pointFeatures:[['2',48,2]]}}}),['1']);
});

test('transport budget resumes pending pages only, never access, never before due',async()=>{
  const {plan}=await import('../scripts/ev_fr_after.mjs');
  const state={stop:'provider_transport_budget',at:10,due:20,retry:['5'],queue:['5','8']};
  assert.equal(plan(state,19),null);
  assert.deepEqual(plan(state,20),{paged:['5'],group:[]});
  assert.equal(plan({...state,retry:[]},20),null);
  assert.equal(plan({...state,stop:'access'},30),null);
});

test('relay binds both revisions and honours the longer pause, fail closed and completion',async()=>{
  const {validate}=await import('../scripts/ev_fr_relay.mjs');
  const parent='a'.repeat(40),base='b'.repeat(40);
  const c={generation:'fr-live-20261221-01',number:8,base,stage:'verified',stop:null,due:900000};
  const receipt={...c,verified:285,remaining:5409,deferred:0,due:1700000};
  assert.deepEqual(validate(parent,c,base,receipt,1),{more:true,delay:1699999});
  assert.equal(validate(parent,c,base,receipt,1800000).delay,0);
  for(const change of [{stage:'in-flight'},{generation:'other'},{base:parent},{number:9}])
    assert.throws(()=>validate(parent,{...c,...change},base,receipt,0));
  for(const stop of ['access','provider_access_or_unavailable','provider_transport_budget'])
    assert.throws(()=>validate(parent,{...c,stop},base,{...receipt,stop},0));
  assert.equal(validate(parent,c,base,{...receipt,verified:5694,remaining:0},1800000).more,false);
  assert.throws(()=>validate(parent,c,base,{...receipt,verified:5695},0));
});
test('stale relay never reserves a new generation',async t=>{
  const url=await bare(t);
  await assert.rejects(reserve(url,{generation:'fr-live-20261221-01',number:0,stage:'in-flight',expected:'a'.repeat(40)}));
});

test('02 requires a fresh inventory and stable pilot count across receipts',async()=>{
  const {validate}=await import('../scripts/ev_fr_relay.mjs');
  const generation='fr-live-20261221-02',base='b'.repeat(40),parent='a'.repeat(40);
  const c={generation,number:2,base,stage:'verified',stop:null,due:0};
  const receipt={generation,number:2,stop:null,due:0,verified:80,remaining:5411,deferred:9};
  const inventory={generation,number:0,remaining:5500,verified:0,deferred:0};
  assert.deepEqual(validate(parent,c,base,receipt,1,inventory),{more:true,delay:0});
  for(const bad of [undefined,{...inventory,remaining:5499},{...inventory,generation:'fr-live-20261221-01'}])
    assert.throws(()=>validate(parent,c,base,receipt,1,bad));
  assert.throws(()=>validate(parent,c,base,{...receipt,stop:'access'},1,inventory));
});

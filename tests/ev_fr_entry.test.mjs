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

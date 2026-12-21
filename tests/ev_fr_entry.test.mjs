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

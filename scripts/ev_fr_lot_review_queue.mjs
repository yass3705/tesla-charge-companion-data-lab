import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync as read, writeFileSync as write, existsSync} from 'node:fs';
import {join} from 'node:path';
const sha=b=>createHash('sha256').update(b).digest('hex');
const json=b=>JSON.parse(b);
const hex=(s,n)=>typeof s==='string' && s.length===n && /^[a-f0-9]+$/.test(s);
const source='b9a620d2510b77088d507e34518e44027da2397a';
const generation=process.env.JOURNAL_GENERATION??'fr-live-20261221-02';
assert(/^fr-live-\d{8}-\d{2}$/.test(generation)&&generation>='fr-live-20261221-02');
const [mode, root, journal, parent, state, report]=process.argv.slice(2);
assert(hex(journal,40)&&hex(parent,40));
const now=Date.now();
const h=json(read(join(root,'head.json')));assert(h.source===source&&h.generation===generation);
assert(Number.isSafeInteger(h.count)&&h.count>0&&h.count<=2000&&hex(h.pin,64));
const entries=[];let previous=null,seen=new Set();
for(let i=0;i<h.count;i++){
 const path=join(root,'lot-'+String(i).padStart(6,'0'));
 const bytes=read(join(path,'receipt.json')),r=json(bytes), rawBytes=read(join(path,'raw.json')), raw=json(rawBytes);
 assert(r.schema==='fr-history/v1'&&r.number===i&&r.generation===generation&&r.source===source&&r.previous===previous&&r.rawSha256===sha(rawBytes)&&r.imported===false&&r.publication===false&&raw.synthetic===false);
 previous=sha(bytes);
 if(!i){assert(raw.inventory?.tiles);continue;}
 const c=raw.result?.checkpoint,p=raw.result?.proof;
 assert(Array.isArray(c?.verified)&&Array.isArray(c?.pending)&&p);
 for(const e of c.verified){assert(!seen.has(e.id));seen.add(e.id);}
 assert.equal(seen.size,r.verified);
 const complete=(r.stop===null&&r.pause==='none'&&c.halt==null&&c.pending.length===0&&c.verified.length>0&&p.verified===p.requested&&p.requested===c.verified.length&&r.diagnostics?.missingCount===0);
 const end=Date.parse(r.endedAt??'');
 if(complete)assert(Number.isFinite(end)&&end<=now);
 const eligible=complete&&now-end<=7*86400000;
 entries.push({lot:i,receipt:previous,eligible,complete,sites:c.verified.length});
}
assert.equal(previous,h.pin);
const selected=mode==='rehearsal'?new Set([2,12,24,25]):null;
const scope='FR:Electroverse';
const old=state&&existsSync(state)?json(read(state)):null;
const done=new Map();
if(old?.parent===parent&&old.scope===scope&&old.generation===generation&&old.mode===mode){
 assert(Array.isArray(old.decisions)&&old.publication===false&&hex(old.chain,64));
 assert.equal(old.lastKnownLot<1 ? null : entries[old.lastKnownLot-1]?.receipt,old.lastKnownLot<1?null:old.chain,'previous queue is not an ancestor');
 for(const d of old.decisions){
  assert(entries[d.lot-1]?.receipt===d.receipt&&!done.has(d.lot),'journal was rewritten or duplicate state');
  assert(['no-change','requires-review'].includes(d.decision)&&d.publication===false);
  if(entries[d.lot-1].eligible)done.set(d.lot,d);
 }
}
const bounded=entries.filter(e=>(!selected||selected.has(e.lot))&&e.eligible&&!done.has(e.lot));
const qualify=bounded.slice(0,12);
const plan={schema:'data-lab/ev-fr-lot-review-queue/v1',scope,generation,mode,parent,journal,chain:h.pin,lastKnownLot:h.count-1,
 publication:false,decisions:[...done.values()],qualify,held:entries.filter(e=>(!selected||selected.has(e.lot))&&!e.eligible),
 backlog:bounded.length-qualify.length};
if(report)write(report,JSON.stringify(plan));
else console.log(JSON.stringify(plan));

// Diagnostic only. Loads a fixed trusted reader and saved checkpoints, never dispatches anything.
import assert from 'node:assert/strict';
import {readFileSync as read} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
const [repo,journal,control,knownBranch,observedBranch,before,after,queuedRef,reader]=process.argv.slice(2);
const git=(cwd,...args)=>execFileSync('git',['--no-replace-objects','-C',cwd,...args],{encoding:'utf8'}).trim();
const hex=x=>typeof x==='string'&&/^[a-f0-9]{40}$/.test(x);
const gen='fr-live-20261221-02';
const implementation='b9a620d2510b77088d507e34518e44027da2397a';
import {compareTrees,workflowMatches} from './ev_fr_handoff.mjs';
function tree(sha){
 const rows=git(repo,'ls-tree',sha).split('\n').filter(Boolean);
 return {sha,truncated:false,tree:rows.map(line=>{
   const [meta,path]=line.split('\t'),[mode,type,sha]=meta.split(' ');
   return {mode,type,sha,path};
 })};
}
const root=ref=>git(repo,'rev-parse',ref+'^{tree}');
const json=(dir,file)=>JSON.parse(read(join(dir,file)));
function reviewMovement(base,current,branchPin,branchHead){
 assert([base,current,branchPin,branchHead].every(hex));
 assert.equal(branchPin,branchHead,'collector workflow/ref changed');
 git(repo,'merge-base','--is-ancestor',base,current);
 compareTrees(root(base),root(current),tree);
 return Number(git(repo,'rev-list','--count',base+'..'+current));
}
const template=read('ev_fr_relay.yml.in','utf8');
const actual=template.replaceAll('PIN_MAIN_SHA',before);
const parents=['df2e3b2210cedf4f8dcd11d5c1558bf2069aa8e0'];
workflowMatches(before,knownBranch,observedBranch,parents,template,actual);
assert.throws(()=>workflowMatches(before,knownBranch,after,parents,template,actual));
assert.throws(()=>workflowMatches(before,knownBranch,observedBranch,[before],template,actual));
assert.throws(()=>workflowMatches(before,knownBranch,observedBranch,parents,template,actual+' '));
assert.throws(()=>compareTrees(root(before),root(after),id=>({...tree(id),truncated:true})));
assert.equal(reviewMovement(before,before,knownBranch,observedBranch),0);
assert.equal(reviewMovement(before,after,knownBranch,observedBranch),1);
assert.equal(reviewMovement(before,queuedRef,knownBranch,observedBranch),2);
assert.throws(()=>reviewMovement(before,after,knownBranch,after),/workflow\/ref changed/);
// A locally constructed commit on an existing access path must not count as an unrelated change.
git(repo,'read-tree',after);
const extra='docs/v9-rebuild/relay-nonexecuted-proof.md';
const blob=execFileSync('git',['-C',repo,'hash-object','-w','--stdin'],{input:'unrelated documentation only\n',encoding:'utf8'}).trim();
git(repo,'update-index','--add','--cacheinfo','100644,'+blob+','+extra);
const documentation=git(repo,'-c','user.name=offline-check','-c','user.email=offline@example.invalid',
 'commit-tree',git(repo,'write-tree'),'-p',after,'-m','unrelated documentation');
assert.equal(reviewMovement(before,documentation,knownBranch,observedBranch),2);
git(repo,'read-tree',after);
git(repo,'update-index','--force-remove','scripts/ev_fr_access.mjs');
const modified=git(repo,'write-tree');
assert.notEqual(modified,git(repo,'rev-parse',after+'^{tree}'));
const temp=git(repo,'-c','user.name=offline-check','-c','user.email=offline@example.invalid',
 'commit-tree',modified,'-p',after,'-m','unreviewed change');
assert.throws(()=>reviewMovement(before,temp,knownBranch,observedBranch),/STALE_HANDOFF/);
for(const file of ['scripts/ev_fr_fresh.mjs','scripts/ev_fr_relay.mjs','scripts/ev_fr_profiles/historical.mjs',
 'scripts/lib/electroverse_g5_matching_hierarchy.mjs','scripts/unknown-dependency.mjs','.github/workflows/ev-fr-production.yml']){
 git(repo,'read-tree',queuedRef);
 git(repo,'update-index','--add','--cacheinfo','100644,'+blob+','+file);
 assert.throws(()=>compareTrees(root(queuedRef),git(repo,'write-tree'),tree),/STALE_HANDOFF/);
}
const h=json(journal,'head.json'), c=json(control,'control.json');
assert.equal(h.source,implementation);
assert(h.generation===gen&&c.generation===gen&&c.stage==='verified'&&c.number===36&&h.count===c.number+1);
assert.equal(c.base,git(journal,'rev-parse','HEAD'));assert.equal(c.revision,before);
assert.equal(c.review.pin,h.pin);assert.equal(c.run,'50898268614');
const {read:replay,plan,SOURCE}=await import(pathToFileURL(reader));
assert.equal(SOURCE,implementation);
const inventory=json(journal,'lot-000000/raw.json');
const {state,parent,count}=await replay(journal,gen,Object.keys(inventory.inventory.tiles),h.pin);
assert.equal(parent,h.pin);assert.equal(count,37);
assert.deepEqual([state.done.length,state.deferred.length,state.queue.length],[1521,75,4096]);
const done=new Set(state.done),queued=new Set(state.queue);
assert.equal(done.size,state.done.length);
assert.equal(queued.size,state.queue.length);
assert(state.queue.every(id=>!done.has(id)));
const request=plan(state,Date.parse('2026-12-21T21:14:00Z'));
assert(request&&(request.paged.length+request.group.length)>0);
assert([...request.paged,...request.group].every(id=>typeof id==='string'&&queued.has(id)&&!done.has(id)));
assert.deepEqual(request,plan(state,Date.parse('2026-12-21T21:14:00Z')));
await assert.rejects(replay(journal,gen,Object.keys(inventory.inventory.tiles),'0'.repeat(64)),/unverified FR checkpoint/);
console.log(JSON.stringify({analysisOnly:true,generation:gen,cursor:c.number,verified:done.size,queued:queued.size,
 deferred:state.deferred.length,duplicatePlanned:0,plannedRecovery:request.paged.length,plannedBatch:request.group.length,
 incomingMainChange:'exact separate price admission and independently classified documentation',changedCollectorsDenied:true,unreviewedCommitsDenied:true}));

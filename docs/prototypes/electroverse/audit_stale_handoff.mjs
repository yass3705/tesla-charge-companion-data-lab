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
const exactSafeImports=new Map([
 ['7ef2ea5800fbca4800f8fade30cff5cc27066cfa',['.github/workflows/ev-fr-existing-admission.yml']],
 ['42d03c867c42d1d3d9bb8e7f43359603be105077',['.github/workflows/ev-fr-lot-review-queue.yml','scripts/ev_fr_lot_review_queue.mjs']],
]);
const json=(dir,file)=>JSON.parse(read(join(dir,file)));
function reviewMovement(base,current,branchPin,branchHead){
 assert([base,current,branchPin,branchHead].every(hex));
 assert.equal(branchPin,branchHead,'collector workflow/ref changed');
 git(repo,'merge-base','--is-ancestor',base,current);
 const commits=git(repo,'rev-list','--ancestry-path',base+'..'+current).split('\n').filter(Boolean);
 for(const commit of commits){
  const paths=git(repo,'diff','--no-renames','--name-only',commit+'^1',commit).split('\n').filter(Boolean);
  // Everything outside the reviewed workflow commits and inert documentation is unclassified.
  const relevant=paths.filter(path=>!/^docs\/v9-rebuild\/[A-Za-z0-9_.-]+\.md$/.test(path));
  if(relevant.length)assert.deepEqual(relevant,exactSafeImports.get(commit),'unreviewed main change');
 }
 return commits.length;
}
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
assert.throws(()=>reviewMovement(before,temp,knownBranch,observedBranch),/unreviewed main change/);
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

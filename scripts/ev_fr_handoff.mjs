// Compare complete Git trees, never a truncated list of changes. No provider access.
import {execFileSync} from 'node:child_process';
const fail=ok=>{if(!ok)throw Error('STALE_HANDOFF')};
const hash=x=>typeof x==='string'&&/^[0-9a-f]{40}$/.test(x);
const reviewed=new Map([
  ['.github/workflows/ev-fr-existing-admission.yml','caf1bbcc38f2e19a72352a18c49737a779910d33'],
  ['.github/workflows/ev-fr-lot-review-queue.yml','a3fcfd2a257ceeced7b0c60e861c0c19a145756f'],
  ['scripts/ev_fr_lot_review_queue.mjs','e6a9443c9b8bcb5de8dcf32e12accc767c2e1f2b']
]);
export function compareTrees(base,head,read,prefix=''){
  fail(hash(base)&&hash(head));
  if(base===head)return;
  function entries(id){
    if(!id)return new Map();
    const page=read(id);
    fail(page.sha===id&&page.truncated===false&&Array.isArray(page.tree));
    const map=new Map(page.tree.map(x=>[x.path,x]));
    fail(map.size===page.tree.length);
    return map;
  }
  const a=entries(base),b=entries(head);
  for(const name of new Set([...a.keys(),...b.keys()])){
    const x=a.get(name),y=b.get(name),path=prefix+name;
    if(x&&y&&x.sha===y.sha&&x.mode===y.mode&&x.type===y.type)continue;
    if(x?.type==='tree'&&y?.type==='tree'){
      compareTrees(x.sha,y.sha,read,path+'/');
      continue;
    }
    const plain=z=>!z||(z.type==='blob'&&z.mode==='100644'&&hash(z.sha));
    fail(plain(x)&&plain(y));
    if(/^docs\/v9-rebuild\/[A-Za-z0-9_.-]+\.md$/.test(path))continue;
    fail(!x&&y&&reviewed.get(path)===y.sha);
  }
}
export function workflowMatches(revision,branchSha,observed,parents,template,actual){
  fail(hash(revision)&&hash(branchSha)&&branchSha===observed);
  fail(parents.length===1&&parents[0]==='df2e3b2210cedf4f8dcd11d5c1558bf2069aa8e0');
  fail(template.includes('PIN_MAIN_SHA')&&template.replaceAll('PIN_MAIN_SHA',revision)===actual);
}
export function verifyCurrent({repo,revision,branch,branchSha,tip,get}){
  const api=(path,...args)=>execFileSync('gh',['api','repos/'+repo+'/'+path,...args],
    {encoding:'utf8',stdio:['ignore','pipe','pipe'],maxBuffer:8000000}).trim();
  const json=path=>JSON.parse(api(path));
  const main=tip('main');
  fail(hash(main)&&hash(revision)&&hash(branchSha)&&tip(branch)===branchSha);
  const commit=id=>json('git/commits/'+id);
  workflowMatches(revision,branchSha,tip(branch),commit(branchSha).parents.map(p=>p.sha),
    get(revision,'scripts/ev_fr_relay.yml.in').toString(),get(branchSha,'.github/workflows/ev-fr-production.yml').toString());
  if(main!==revision){
    fail(api('compare/'+revision+'...'+main+'?per_page=1','--jq','.merge_base_commit.sha')===revision);
    compareTrees(commit(revision).tree.sha,commit(main).tree.sha,id=>json('git/trees/'+id));
  }
  fail(tip(branch)===branchSha&&tip('main')===main);
}

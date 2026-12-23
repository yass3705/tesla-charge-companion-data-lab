// Native v2 handoff to TCC's existing mixed-delta stager. No production push or promotion.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';
import {resolve,relative} from 'node:path';
import {lstatSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {qualificationInput,TCC_CONSUMER} from './ev_fr_national_tcc_source.mjs';
import {stageMixedGroup} from './ev_fr_native_mixed_group_writer.mjs';
import {stageExisting as stageUnknownExact} from './ev_fr_national_unknown_exact_writer.mjs';
const issuerPin='dc125c99e59d47f8fdfce11110932ee9ec94c57b',foundationPin='8d97afeb2d0afa5b35a15e7899a3b4b1f97ea3f0',consumerPin='f6e06970f0ea947aeff9aee163479b44ee5c5dcd';
const git=(cwd,...args)=>execFileSync('git',['-C',cwd,...args],{encoding:'utf8'}).trim();
const hex=(s,n)=>typeof s==='string'&&s.length===n&&/^[a-f0-9]+$/.test(s);
export function validateNationalProposal(view,proposal,parent){
 assert(hex(parent,40)&&proposal?.schema==='data-lab/ev-fr-native-national-delta/v2'&&proposal.publication===false,'NATIONAL_DELTA_SCHEMA');
 const target=qualificationInput(view,proposal.lot);
 assert.equal(proposal.lotReceipt,target.receipt);
 for(const [k,v] of Object.entries(target.origin))assert.equal(proposal.origin?.[k],v,'NATIONAL_DELTA_PROVENANCE '+k);
 assert(Array.isArray(proposal.rows)&&Array.isArray(proposal.additions));
 const all=[...proposal.rows,...proposal.additions];
 assert(all.length<=1000&&new Set(all.map(x=>x.id)).size===all.length);
 assert(all.every(x=>x.lotReceipt===target.receipt&&x.sourceRawSha256===target.receipt),'NATIONAL_DELTA_RAW_PIN');
 return target;
}
export async function stageNational({view,proposal,parent,base,dest,issuerRoot,now=Date.now()}){
 const target=validateNationalProposal(view,proposal,parent);
 const prod=resolve(base),out=resolve(dest);
 assert(prod!==out&&relative(prod,out).startsWith('..'),'STAGE_MUST_BE_ISOLATED');
 assert(git(prod,'rev-parse','HEAD')===parent&&git(prod,'status','--porcelain','--untracked-files=all','--ignored')==='');
 assert(git(issuerRoot,'rev-parse','HEAD')===issuerPin&&git(issuerRoot,'status','--porcelain','--untracked-files=all','--ignored')==='');
 assert(git(issuerRoot,'hash-object','scripts/ev_fr_existing_replacement.mjs')==='ac51ac4ec561b4db89240cf308fbe1db23422c36','WRITER_VERSION');
 const count=proposal.rows.length+proposal.additions.length;
 if(!count)return {schema:'tcc/ev-fr-native-auto-admission/v2',publication:false,qualificationOnly:true,decision:'no-change',
    parent,generation:view.generation,journal:view.journalCommit,chain:view.chain,eventChain:view.eventChain,
    nativeRef:'refs/heads/ev-fr-national-v2/'+view.generation,lot:target.lot,lotReceipt:target.receipt,run:target.run,consumer:TCC_CONSUMER};
 const {stageExisting: legacyExact}=await import(pathToFileURL(resolve(issuerRoot,'scripts/ev_fr_existing_replacement.mjs')).href);
 const all=[...proposal.rows,...proposal.additions];
 const unknown=all.filter(x=>x.fresh?.metadata?.sourceStatus==='UNKNOWN');
 assert(unknown.every(x=>!x.groupEvidence&&!x.aliasEvidence&&x.nationalStatusProof),'UNKNOWN only permitted for exact price proof');
 assert(all.every(x=>!x.nationalStatusProof||x.fresh?.metadata?.sourceStatus==='UNKNOWN'),'Unexpected national public proof outside UNKNOWN exact scope');
 const stageExisting=unknown.length?stageUnknownExact:legacyExact;
 const hasGroup=[...proposal.rows,...proposal.additions].some(x=>x.groupEvidence||x.aliasEvidence);
 const staged=hasGroup?stageMixedGroup(prod,proposal,out,{now,view,target,exactStage:stageExisting}):stageExisting(prod,proposal,out,now);
 assert(staged.lot===target.lot&&staged.lotReceipt===target.receipt&&staged.additions+staged.replacements===count&&staged.afterCount===staged.baselineCount+staged.additions);
 assert(staged.files.every(f=>f==='data-manifest.json'||f==='snapshot-inputs/FR/irve-source-review.json.gz'||f.startsWith('snapshot-inputs/FR/platforms/electroverse/')));
 assert(git(prod,'status','--porcelain','--untracked-files=all','--ignored')==='');
 return {...staged,schema:'tcc/ev-fr-native-auto-admission/v2',qualificationOnly:true,publication:false,parent,
  generation:view.generation,journal:view.journalCommit,chain:view.chain,eventChain:view.eventChain,
  nativeRef:'refs/heads/ev-fr-national-v2/'+view.generation,run:target.run,
  inventoryCommit:view.inventoryCommit,inventoryPin:view.inventoryPin,geometryPin:view.geometryPin,selectionPin:view.selectionPin,
  issuer:issuerPin,foundation:foundationPin,consumerCommit:consumerPin,consumer:TCC_CONSUMER,
  ...(unknown.length?{unknownNationalPricePolicy:unknown[0].nationalStatusProof.schema,unknownNationalPriceProofCount:unknown.length,unknownNationalPriceProofSha256:createHash('sha256').update(JSON.stringify(unknown.map(x=>x.nationalStatusProof))).digest('hex')}:{})};
}

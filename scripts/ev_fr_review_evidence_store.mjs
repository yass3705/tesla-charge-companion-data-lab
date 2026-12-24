// Durable REVIEW EVIDENCE store only. It cannot authorize supplier access, run a
// request, clear the national hold or mutate its journal. No runtime registration.
// An independently reviewed deployment would have to provide and pin the trusted
// signing authority; this candidate introduces no such authority.
import assert from 'node:assert/strict';
import {createHash,createPublicKey,verify as verifySignature} from 'node:crypto';
import {mkdirSync,readFileSync,openSync,closeSync,writeFileSync,fsyncSync,linkSync,unlinkSync,realpathSync,lstatSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {randomUUID} from 'node:crypto';
import {digest} from './ev_fr_national_v2.mjs';
import {fixtureHarness} from './ev_fr_incident666_diagnostic_fixture.mjs';
const schema='ev-fr-review-evidence/v1';
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
function syncDir(dir){const fd=openSync(dir,'r');try{fsyncSync(fd)}finally{closeSync(fd)}}
function append(dir,name,record){
  // Temp bytes are durable BEFORE atomic no-replace link. Competing processes
  // cannot win the same reservation; crashes never leave a partial final file.
  const path=join(dir,name),temp=join(dir,'.tmp-'+randomUUID());
  const fd=openSync(temp,'wx',0o600);
  try{writeFileSync(fd,JSON.stringify(record)+'\n');fsyncSync(fd)}finally{closeSync(fd)}
  try{linkSync(temp,path);syncDir(dir)}finally{unlinkSync(temp)}
  return digest(record);
}
export function reviewEvidenceStore({directory,archive,reviewKeyPem,expectedKeyPin}){
  assert(hex(expectedKeyPin));
  const key=createPublicKey(reviewKeyPem);
  assert(key.asymmetricKeyType==='ed25519');
  assert(createHash('sha256').update(key.export({format:'der',type:'spki'})).digest('hex')===expectedKeyPin,'REVIEW_KEY_MISMATCH');
  const {binding}=fixtureHarness(archive); // exact existing immutable journal bytes
  const bindingPin=digest(binding);
  const root=resolve(directory);assert(realpathSync(root)===root&&lstatSync(root).isDirectory(),'ISOLATED_REVIEW_DIRECTORY_REQUIRED');
  const dir=join(root,'ev-fr-review-evidence-'+bindingPin);
  try{mkdirSync(dir,{mode:0o700});syncDir(root)}catch(e){if(e.code!=='EEXIST')throw e}
  assert(realpathSync(dir)===dir&&lstatSync(dir).isDirectory(),'REVIEW_DIRECTORY_INVALID');
  function authenticate(record,kind){
    assert(record&&record.payload&&typeof record.signature==='string');
    const p=record.payload;
    assert(p.schema===schema&&p.kind===kind&&p.bindingPin===bindingPin&&p.reviewKeyPin===expectedKeyPin,'UNBOUND_REVIEW');
    assert(verifySignature(null,Buffer.from(JSON.stringify(p)+'\n'),key,Buffer.from(record.signature,'base64')),'UNVERIFIED_SIGNATURE');
    return p;
  }
  function load(name,kind){const record=JSON.parse(readFileSync(join(dir,name)));authenticate(record,kind);return record;}
  // Reserve only an evidence REVIEW slot. This does not grant authorization or
  // permit a supplier call. Actual access admission remains a separate service.
  function reserveReview(record){
    const p=authenticate(record,'review-intent');
    assert(Number.isSafeInteger(p.reviewedAt)&&p.reviewedAt>=binding.notBefore&&p.reviewOnly===true&&p.maxEvidenceRecords===1,'INVALID_INTENT');
    return append(dir,'intent.json',record);
  }
  function recordEvidence(record){
    const p=authenticate(record,'reviewed-result');
    const reserved=load('intent.json','review-intent');
    assert(p.intentPin===digest(reserved)&&Number.isSafeInteger(p.observedAt)&&p.observedAt>=reserved.payload.reviewedAt&&p.notAuthorization===true,'UNBOUND_RESULT');
    assert(['positive','refused','rate_limited','unknown'].includes(p.disposition)&&hex(p.evidencePin),'INVALID_RESULT');
    // Signed external evidence is retained as a distinct opaque digest, never
    // relabels the historical event and never changes production state.
    return append(dir,'result.json',record);
  }
  const status=()=>{
    try{const intent=load('intent.json','review-intent');
      try{const result=load('result.json','reviewed-result');assert(result.payload.intentPin===digest(intent));return {state:'result_recorded',held:true,intentPin:digest(intent),resultPin:digest(result)}}
      catch(e){if(e.code!=='ENOENT')throw e;return {state:'review_reserved',held:true,intentPin:digest(intent)}}
    }catch(e){if(e.code!=='ENOENT')throw e;return {state:'unused',held:true}}
  };
  return {bindingPin,reserveReview,recordEvidence,status};
}

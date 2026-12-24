import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {generateKeyPairSync,sign,createHash} from 'node:crypto';
import {reviewEvidenceStore} from '../scripts/ev_fr_review_evidence_store.mjs';
const dir=process.env.EV_INCIDENT_DIR;assert(dir);
const archive={head:'a7164c3ec9bf2ae07712cd46005d77e102e9fa38',eventBytes:readFileSync(dir+'/event.json'),stateBytes:readFileSync(dir+'/state.json')};
const {publicKey,privateKey}=generateKeyPairSync('ed25519');
const pem=publicKey.export({format:'pem',type:'spki'});
const keyPin=createHash('sha256').update(publicKey.export({format:'der',type:'spki'})).digest('hex');
const now=JSON.parse(archive.eventBytes).finishedAt+900000;
const signed=payload=>({payload,signature:sign(null,Buffer.from(JSON.stringify(payload)+'\n'),privateKey).toString('base64')});
test('durable no-replace reservation and distinct signed result survive reopen; stop remains held',()=>{
 const directory=mkdtempSync(join(tmpdir(),'ev-review-'));
 try{
   const args={directory,archive,reviewKeyPem:pem,expectedKeyPin:keyPin};
   const a=reviewEvidenceStore(args),b=reviewEvidenceStore(args);
   const fields={schema:'ev-fr-review-evidence/v1',bindingPin:a.bindingPin,reviewKeyPin:keyPin};
   const intent=signed({...fields,kind:'review-intent',reviewedAt:now,reviewOnly:true,maxEvidenceRecords:1});
   assert.throws(()=>a.reserveReview({...intent,signature:'invalid'}),/UNVERIFIED_SIGNATURE/);
   assert.throws(()=>a.reserveReview(signed({...intent.payload,reviewedAt:now-1})),/INVALID_INTENT/);
   const intentPin=a.reserveReview(intent);assert.equal(b.status().state,'review_reserved');
   assert.throws(()=>b.reserveReview(intent),{code:'EEXIST'});
   assert.throws(()=>reviewEvidenceStore({...args,expectedKeyPin:'0'.repeat(64)}),/REVIEW_KEY_MISMATCH/);
   const result=signed({...fields,kind:'reviewed-result',intentPin,observedAt:now,notAuthorization:true,disposition:'positive',evidencePin:'a'.repeat(64)});
   assert.throws(()=>b.recordEvidence(signed({...result.payload,intentPin:'b'.repeat(64)})),/UNBOUND_RESULT/);
   const resultPin=b.recordEvidence(result);assert.throws(()=>a.recordEvidence(result),{code:'EEXIST'});
   assert.deepEqual(reviewEvidenceStore(args).status(),{state:'result_recorded',held:true,intentPin,resultPin});
 }finally{rmSync(directory,{recursive:true,force:true})}
});

import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync as read, writeFileSync as write, mkdirSync} from 'node:fs';
import {gzipSync,gunzipSync} from 'node:zlib';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {loadUnknownNationalProof} from './ev_fr_unknown_national_status.mjs';
const sha=x=>createHash('sha256').update(x).digest('hex');
const norm=x=>String(x).toUpperCase().replace(/[^A-Z0-9]/g,'');
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const parse=x=>JSON.parse(read(x));
const encode=x=>Buffer.from(JSON.stringify(x));
const prefix='snapshot-inputs/FR/platforms/electroverse/';
const reviewPath='snapshot-inputs/FR/irve-source-review.json.gz';
const changedPricing=(a,b)=>JSON.stringify(a)!==JSON.stringify(b);
function requireObservedStatus(x,verify){
 const status=x.fresh.metadata.sourceStatus;
 if(['AVAILABLE','CHARGING'].includes(status)){assert(!x.nationalStatusProof);return null;}
 assert.equal(status,'UNKNOWN');
 assert(x.nationalStatusProof&&verify,'UNKNOWN requires exact signed national evidence');
 const actual=verify(x.fresh.evseIds[0],x.nationalStatusProof.stationId,status);
 assert(actual,'UNKNOWN source tariff has no unambiguous active/public national proof');
 assert.deepEqual(x.nationalStatusProof,actual);
 return actual;
}
export function replaceOffer(e,incoming,{now,lotReceipt,verify}){
  assert.deepEqual(e,incoming.prior,'published preimage changed');
  const v=incoming.fresh;
  assert.equal(e.provider,'Electroverse');assert.equal(v.provider,'Electroverse');
  assert.deepEqual(e.countries,['FR']);assert.deepEqual(v.countries,['FR']);
  assert.equal(e.verifiedScope,'exact_evse');assert.equal(v.verifiedScope,e.verifiedScope);
  assert.equal(e.currency,'EUR');assert.equal(v.currency,e.currency);
  assert(!e.subscriptionId&&!v.subscriptionId);
  assert.equal(e.evseIds.length,1);assert.equal(v.evseIds.length,1);
  assert.equal(norm(e.evseIds[0]),incoming.id);assert.equal(norm(v.evseIds[0]),incoming.id);
  assert.equal(incoming.lotReceipt,lotReceipt);assert(hex(lotReceipt)&&hex(incoming.sourceRawSha256));
  assert.equal(v.metadata.checkedAt,incoming.observedAt);
  const nationalStatusProof=requireObservedStatus(incoming,verify);
  const checkedAt=e.metadata?.checkedAt??e.metadata?.fetchedAt;
  // This is the source observation in the old production tariff, not the snapshot date.
  assert.equal(String(e.metadata.electroverseLocationPk),String(incoming.locationPk));
  assert.equal(String(e.metadata.electroverseEvsePk),String(incoming.unitPk));
  // Do not infer the timestamp of an older price from job execution or publication time.
  const old=Date.parse(checkedAt??''), next=Date.parse(incoming.observedAt);
  assert(Number.isFinite(old)&&old<next&&next<=now&&now-next<=7*864e5,'missing or nonmonotone tariff observation timestamp');
  assert(changedPricing(e.pricing,v.pricing));
  assert(v.pricing?.rules?.length>0&&v.pricing.rules.every(rule=>rule.currency==='EUR'&&rule.billing==='kwh'&&rule.pricePerKwh>0));
  const metadata={...e.metadata};
  if(nationalStatusProof){
    if(metadata.sourceStatus!=null) metadata.lastExactSourceStatus={status:metadata.sourceStatus,observedAt:metadata.sourceStatusObservedAt??checkedAt};
    metadata.sourceStatus='UNKNOWN';metadata.sourceStatusObservedAt=incoming.observedAt;metadata.nationalStatusProof=nationalStatusProof;
  } else if(metadata.nationalStatusProof){
    metadata.lastNationalStatusProof=metadata.nationalStatusProof;delete metadata.nationalStatusProof;
    metadata.sourceStatus=v.metadata.sourceStatus;metadata.sourceStatusObservedAt=incoming.observedAt;
  }
  return {...e,pricing:v.pricing,metadata:{...metadata,checkedAt:incoming.observedAt,
    tariffUpdateEvidence:{kind:'historical-exact-verified',lotReceipt,sourceRawSha256:incoming.sourceRawSha256,
      previousObservedAt:checkedAt,normalizedGridSha256:sha(encode(v.pricing))}}};
}
export function stageExisting(base,proposal,dest,now=Date.now()){
 assert.equal(proposal.publication,false);assert(Number.isSafeInteger(proposal.lot)&&proposal.lot>0);
 assert(Array.isArray(proposal.rows)&&proposal.rows.length+proposal.additions.length>0&&proposal.rows.length+proposal.additions.length<=1000);
 let want=new Map(proposal.rows.map(x=>[x.prior.id,x]));
 assert.equal(want.size,proposal.rows.length);
 assert.equal(new Set(proposal.rows.map(x=>x.id)).size,want.size);
 const additions=proposal.additions;
 const unknown=[...proposal.rows,...additions].some(x=>x.fresh?.metadata?.sourceStatus==='UNKNOWN');
 const verify=unknown?loadUnknownNationalProof(base):null;
 const newPdc=new Set(additions.map(x=>x.id)),newOffer=new Set(additions.map(x=>x.fresh.id));
 assert.equal(newPdc.size,additions.length);assert.equal(newOffer.size,additions.length);
 const applied=new Set();
 for(const x of additions){
   const v=x.fresh, at=Date.parse(x.observedAt);
   assert(v.metadata.previewOnly===true&&v.provider==='Electroverse'&&v.verifiedScope==='exact_evse');
   assert.deepEqual(v.countries,['FR']);assert(!v.subscriptionId&&v.currency==='EUR');
   assert(v.evseIds.length===1&&norm(v.evseIds[0])===x.id&&/^FR[A-Z0-9]+$/.test(x.id));
   assert.equal(x.tile,'t_'+Math.floor(x.latitude*2)+'_'+Math.floor(x.longitude*2)+'.json.gz');
   assert(hex(x.sourceRawSha256)&&hex(proposal.lotReceipt)&&x.lotReceipt===proposal.lotReceipt);
   assert(v.metadata.checkedAt===x.observedAt&&at<=now&&now-at<7*864e5);
   requireObservedStatus(x,verify);
   assert(v.pricing?.rules?.length&&v.pricing.rules.every(r=>r.currency==='EUR'&&r.billing==='kwh'&&r.pricePerKwh>0));
   assert(Number.isFinite(x.expectedSimulation)&&x.expectedSimulation>0);
 }
 const p=parse(join(base,'current.json'));const m0=read(join(base,'data-manifest.json'));
 assert.equal(sha(m0),p.manifestSha256);
 const outer=JSON.parse(m0), untouched=structuredClone(outer.files), patches=new Map(), samples=[];
 const inner0=read(join(base,prefix,'manifest.json'));assert.equal(sha(inner0),outer.files[prefix+'manifest.json']);
 const inner=JSON.parse(inner0);
 let originalCount=0,rebuiltCount=0;
 const visited=new Set();
 for(const t of inner.tiles){
   assert(/^t_\d+_-?\d+\.json\.gz$/.test(t.file));
   const path=prefix+t.file,bytes=read(join(base,path));assert.equal(sha(bytes),t.sha256);assert.equal(t.sha256,outer.files[path]);
   const tile=JSON.parse(gunzipSync(bytes));assert.equal(tile.country,'FR');originalCount+=tile.emspOffers.length;
   let changed=false;
   const amended=tile.emspOffers.map(e=>{
      assert(!newOffer.has(e.id)&&!(e.evseIds||[]).some(id=>newPdc.has(norm(id))));
      if(!want.has(e.id))return e;
      assert(!visited.has(e.id),'ambiguous published offer uniqueness');
      const x=want.get(e.id), after=replaceOffer(e,x,{now,lotReceipt:proposal.lotReceipt,verify});
      visited.add(e.id);changed=true;
      samples.push({lat:x.latitude,lon:x.longitude,offerId:e.id,expected:x.expectedSimulation});
      return after;
   });
   for(const x of additions.filter(x=>x.tile===t.file)){
     assert(!applied.has(x.id));applied.add(x.id);
     const {previewOnly,...metadata}=x.fresh.metadata;
     amended.push({...x.fresh,metadata:{...metadata,identityEvidence:'historical-exact-verified',
       lotReceipt:x.lotReceipt,sourceRawSha256:x.sourceRawSha256,...(x.nationalStatusProof?{nationalStatusProof:x.nationalStatusProof}:{})}});
     samples.push({lat:x.latitude,lon:x.longitude,offerId:x.fresh.id,expected:x.expectedSimulation});
     changed=true;t.count++;
   }
   rebuiltCount+=amended.length;
   if(!changed)continue;
   const result=gzipSync(encode({...tile,emspOffers:amended}));
   patches.set(path,result);t.sha256=outer.files[path]=sha(result);t.bytes=result.length;
 }
 assert.equal(visited.size,want.size);assert.equal(applied.size,additions.length);assert.equal(originalCount+applied.size,rebuiltCount);
 const innerBytes=encode(inner);patches.set(prefix+'manifest.json',innerBytes);
 const binding=outer.files[prefix+'manifest.json']=sha(innerBytes);
 const rb=read(join(base,reviewPath));assert.equal(sha(rb),outer.files[reviewPath]);
 const review=JSON.parse(gunzipSync(rb));assert.equal(review.platforms.electroverse.manifestSha256,untouched[prefix+'manifest.json']);
 review.platforms.electroverse.manifestSha256=binding;
 const reviewBytes=gzipSync(encode(review));patches.set(reviewPath,reviewBytes);outer.files[reviewPath]=sha(reviewBytes);
 assert.deepEqual(Object.keys(outer.files).filter(k=>outer.files[k]!==untouched[k]).sort(),[...patches.keys()].sort());
 const manifest=encode(outer);patches.set('data-manifest.json',manifest);
 // Pointer is assigned by the separate Git CAS stager only after constructing the immutable data commit.
 for(const [path,bytes] of patches){const dst=join(dest,path);mkdirSync(join(dst,'..'),{recursive:true});write(dst,bytes);}
 return {publication:false,lot:proposal.lot,lotReceipt:proposal.lotReceipt,parentRevision:p.revision,
   baselineCount:originalCount,afterCount:rebuiltCount,additions:applied.size,replacements:visited.size,candidateSha:sha(manifest),files:[...patches.keys()].sort(),samples};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [base,proposal,dest]=process.argv.slice(2);
 assert.equal(process.env.EV_PUBLICATION,'false');
 console.log(JSON.stringify(stageExisting(base,parse(proposal),dest)));
}

// Mixed national v2 data-only writer. The exact writer remains unchanged; group scope is independently rechecked.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync as read,writeFileSync as write,mkdirSync,existsSync} from 'node:fs';
import {gzipSync,gunzipSync} from 'node:zlib';
import {join,dirname} from 'node:path';
import {GROUP,proofDigest,findNationalGroups} from './ev_fr_national_group_qualification.mjs';
import {ALIAS,findAliasExact} from './ev_fr_national_operator_alias.mjs';
const hash=x=>createHash('sha256').update(x).digest('hex');
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const norm=x=>String(x??'').toUpperCase().replace(/[^A-Z0-9]/g,'');
const encode=x=>Buffer.from(JSON.stringify(x));
const canon=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
const prefix='snapshot-inputs/FR/platforms/electroverse/',reviewPath='snapshot-inputs/FR/irve-source-review.json.gz',staticPath='runtime/data/v9/france-static/all.json.gz',irvePath='snapshot-inputs/FR/irve-renewal.json';
const active=x=>['AVAILABLE','CHARGING'].includes(x);
const tileFor=x=>'t_'+Math.floor(x.latitude*2)+'_'+Math.floor(x.longitude*2)+'.json.gz';
const groupKey=(station,loc,p)=>JSON.stringify([String(station),String(loc),p.standard,p.current,String(p.power??p.powerKw)]);
const sorted=a=>[...a].sort();
function parsed(bytes,path){return JSON.parse(path.endsWith('.gz')?gunzipSync(bytes):bytes);}
function groupEvidence(x,g,{view,target,irveHash,irveReceiptHash,now}){
 const e=x.groupEvidence,v=x.fresh;
 assert(e?.schema==='tcc/ev-fr-station-profile-tariff-equivalent/v2'&&e.country==='FR'&&e.physicalCorrespondence===false&&e.perPdcStatusInferred===false&&e.allSourceUnitsOperational===true);
 const {proofSha256,...proof}=e;assert(hex(proofSha256)&&proofDigest(proof)===proofSha256);
 assert.deepEqual(e.operatorAlias??null,g.operatorAlias??null);
 assert.equal(e.stationId,String(g.site.id));assert.equal(e.sourceLocationPk,g.sourceLocationPk);
 assert.deepEqual(e.sourceUnits,sorted(g.members.map(m=>String(m.u.pk))));
 assert.deepEqual(e.targetPdcIds,sorted(g.targets.map(m=>norm(m.id))));
 assert.deepEqual(e.unresolvedTargetPdcIds,sorted(g.unresolved.map(m=>m.id)));
 assert(g.members.every(m=>active(m.u.status))&&e.sourceUnits.length===e.targetPdcIds.length&&e.targetPdcIds.length>0&&new Set(e.sourceUnits).size===e.sourceUnits.length&&new Set(e.targetPdcIds).size===e.targetPdcIds.length&&e.unresolvedTargetPdcIds.includes(x.id));
 const t=g.targets[0];assert.deepEqual(e.profile,{standard:t.standard,current:t.current,powerKw:String(t.power)});
 assert.equal(e.geometryPin,view.geometryPin);assert.equal(e.inventoryPin,view.inventoryPin);assert.equal(e.selectionPin,view.selectionPin);assert.equal(e.irveVersion,irveHash);assert.equal(e.irveReceiptSha256,irveReceiptHash);
 assert.equal(e.lotReceipt,target.receipt);assert.equal(e.sourceRawSha256,target.receipt);assert.equal(e.lotReceipt,g.lotReceipt);assert.equal(e.sourceRawSha256,g.sourceRawSha256);
 assert.equal(x.lotReceipt,e.lotReceipt);assert.equal(x.sourceRawSha256,e.sourceRawSha256);assert.equal(x.observedAt,e.observedAt);assert.equal(e.observedAt,g.observedAt);
 const at=Date.parse(e.observedAt);assert(Number.isFinite(at)&&now>=at&&now-at<=7*864e5);
 const match=g.unresolved.find(m=>m.id===x.id);assert(match);assert.equal(x.latitude,match.point.lat);assert.equal(x.longitude,match.point.lon);
 assert(v.provider==='Electroverse'&&v.currency==='EUR'&&v.verifiedScope==='exact_evse'&&!v.subscriptionId&&v.metadata.previewOnly===true&&v.metadata.publication===false);
 assert.deepEqual(v.countries,['FR']);assert(v.evseIds.length===1&&v.evseIds[0]===match.point.id&&norm(v.evseIds[0])===x.id);
 assert.equal(v.metadata.checkedAt,e.observedAt);assert.equal(String(v.metadata.electroverseLocationPk),e.sourceLocationPk);
 assert(!('sourceStatus' in v.metadata)&&!('electroverseEvsePk' in v.metadata)&&!('physicalReference' in v.metadata),'Group evidence must not infer individual source code or status');
 assert.deepEqual(v.metadata.groupTariffEvidence,e);assert.equal(e.pricingSha256,proofDigest(v.pricing));
 assert(v.pricing?.rules?.length&&v.pricing.rules.every(r=>r.currency==='EUR'&&r.billing==='kwh'&&r.pricePerKwh>0));
 assert(Number.isFinite(x.expectedSimulation)&&x.expectedSimulation>0);
 if(x.prior){
   assert(match.previousOffers.length===1);assert.deepEqual(x.prior,match.previousOffers[0]);
   assert.equal(String(x.prior.metadata?.electroverseLocationPk),e.sourceLocationPk);
   const p=x.prior;assert(p.provider==='Electroverse'&&p.verifiedScope==='exact_evse'&&p.currency==='EUR'&&!p.subscriptionId&&p.evseIds.length===1&&norm(p.evseIds[0])===x.id);
   assert.deepEqual(p.countries,['FR']);
   const prev=p.metadata.checkedAt??p.metadata.fetchedAt;assert(Number.isFinite(Date.parse(prev))&&Date.parse(prev)<at&&canon(p.pricing)!==canon(v.pricing),'Group prior tariff time or variation unproved');
 }else{assert(match.previousOffers.length===0);assert.equal(v.id,'local-preview:'+x.id);assert.equal(x.tile,tileFor(x));}
}
function replaceGroup(e,x){
 assert.deepEqual(e,x.prior,'Group target preimage changed');
 const previousObservedAt=e.metadata.checkedAt??e.metadata.fetchedAt;
 const {sourceStatus,sourceStatusObservedAt,previewOnly,...metadata}=e.metadata;
 if(sourceStatus!=null)metadata.lastExactSourceStatus={status:sourceStatus,observedAt:sourceStatusObservedAt??previousObservedAt};
 return {...e,pricing:x.fresh.pricing,metadata:{...metadata,checkedAt:x.observedAt,groupTariffEvidence:x.groupEvidence,
   tariffUpdateEvidence:{kind:GROUP,lotReceipt:x.lotReceipt,sourceRawSha256:x.sourceRawSha256,previousObservedAt,groupProofSha256:x.groupEvidence.proofSha256,normalizedGridSha256:x.groupEvidence.pricingSha256}}};
}
function addGroup(x){const {previewOnly,...metadata}=x.fresh.metadata;return {...x.fresh,metadata:{...metadata,identityEvidence:GROUP,lotReceipt:x.lotReceipt,sourceRawSha256:x.sourceRawSha256}};}
function aliasEvidence(x,a,{view,target,irveHash,irveReceiptHash,now}){
 const e=x.aliasEvidence,v=x.fresh,p=a.point,u=a.source;
 assert(e&&v&&e.schema==='tcc/ev-fr-registered-operator-alias-exact/v2'&&e.country==='FR');
 const expected={schema:e.schema,country:'FR',operatorAlias:a.alias,stationId:String(p.site),targetPdcId:a.id,profile:{standard:p.standard,current:p.current,powerKw:String(p.power)},sourceLocationPk:u.station,sourceEvsePk:u.unit,physicalReference:u.reference,sourceStatus:u.status,observedAt:u.observedAt,lotReceipt:target.receipt,sourceRawSha256:target.receipt,rawGridSha256:proofDigest(a.connector),pricingSha256:proofDigest(v.pricing),geometryPin:view.geometryPin,inventoryPin:view.inventoryPin,selectionPin:view.selectionPin,irveReceiptSha256:irveReceiptHash,irveVersion:irveHash};
 expected.proofSha256=proofDigest(expected);assert.deepEqual(e,expected);
 assert.equal(x.id,a.id);assert.equal(x.lotReceipt,target.receipt);assert.equal(x.sourceRawSha256,target.receipt);assert.equal(x.observedAt,u.observedAt);assert.equal(u.lotReceipt,target.receipt);assert.equal(u.sourceRawSha256,target.receipt);
 const at=Date.parse(u.observedAt);assert(Number.isFinite(at)&&at<=now&&now-at<=7*864e5&&active(u.status));
 assert.equal(x.latitude,p.lat);assert.equal(x.longitude,p.lon);
 assert(v.provider==='Electroverse'&&v.currency==='EUR'&&v.verifiedScope==='exact_evse'&&!v.subscriptionId&&v.metadata.previewOnly===true&&v.metadata.publication===false);
 assert.deepEqual(v.countries,['FR']);assert(v.evseIds.length===1&&v.evseIds[0]===p.id&&norm(v.evseIds[0])===x.id);
 assert.equal(v.metadata.checkedAt,u.observedAt);assert.equal(v.metadata.sourceStatus,u.status);assert.equal(String(v.metadata.electroverseLocationPk),u.station);assert.equal(String(v.metadata.electroverseEvsePk),u.unit);assert.equal(v.metadata.physicalReference,u.reference);
 assert.equal(v.metadata.technicalProfile,p.standard);assert.equal(v.metadata.power,p.power);assert.deepEqual(v.metadata.operatorAliasEvidence,e);
 assert(v.pricing?.rules?.length&&v.pricing.rules.every(r=>r.currency==='EUR'&&r.billing==='kwh'&&r.pricePerKwh>0));
 assert(Number.isFinite(x.expectedSimulation)&&x.expectedSimulation>0);
 if(x.prior){
   assert(a.previousOffers.length===1);assert.deepEqual(x.prior,a.previousOffers[0]);
   const old=x.prior;assert(old.provider==='Electroverse'&&old.verifiedScope==='exact_evse'&&old.currency==='EUR'&&!old.subscriptionId&&old.evseIds.length===1&&norm(old.evseIds[0])===x.id);
   assert.deepEqual(old.countries,['FR']);assert.equal(String(old.metadata?.electroverseLocationPk),u.station);assert.equal(String(old.metadata?.electroverseEvsePk),u.unit);assert.equal(x.locationPk,u.station);assert.equal(x.unitPk,u.unit);
   const prev=old.metadata.checkedAt??old.metadata.fetchedAt;assert(Number.isFinite(Date.parse(prev))&&Date.parse(prev)<at&&canon(old.pricing)!==canon(v.pricing));
 }else{assert(a.previousOffers.length===0);assert.equal(v.id,'local-preview:'+x.id);assert.equal(x.tile,tileFor(x));}
}
function replaceAlias(e,x){
 assert.deepEqual(e,x.prior,'Alias target preimage changed');
 const previousObservedAt=e.metadata.checkedAt??e.metadata.fetchedAt;
 const {groupTariffEvidence,previewOnly,...meta}=e.metadata;
 const {previewOnly:discard,...fresh}=x.fresh.metadata;
 return {...e,pricing:x.fresh.pricing,metadata:{...meta,...fresh,identityEvidence:ALIAS,operatorAliasEvidence:x.aliasEvidence,
   tariffUpdateEvidence:{kind:ALIAS,lotReceipt:x.lotReceipt,sourceRawSha256:x.sourceRawSha256,previousObservedAt,aliasProofSha256:x.aliasEvidence.proofSha256,normalizedGridSha256:x.aliasEvidence.pricingSha256}}};
}
function addAlias(x){const {previewOnly,...meta}=x.fresh.metadata;return {...x.fresh,metadata:{...meta,identityEvidence:ALIAS,lotReceipt:x.lotReceipt,sourceRawSha256:x.sourceRawSha256}};}
export function stageMixedGroup(base,proposal,dest,{now,view,target,exactStage}){
 assert(proposal.publication===false&&proposal.lot===target.lot&&proposal.lotReceipt===target.receipt);
 const all=[...proposal.rows,...proposal.additions];assert(all.length<=1000&&new Set(all.map(x=>x.id)).size===all.length);
 assert(all.every(x=>!(x.groupEvidence&&x.aliasEvidence)));
 const special=x=>x.groupEvidence||x.aliasEvidence;
 const rows=proposal.rows.filter(special),adds=proposal.additions.filter(special);
 assert(rows.length+adds.length>0);
 const exact={...proposal,rows:proposal.rows.filter(x=>!special(x)),additions:proposal.additions.filter(x=>!special(x))};
 const baseManifest=read(join(base,'data-manifest.json')),pointer=JSON.parse(read(join(base,'current.json')));
 assert.equal(hash(baseManifest),pointer.manifestSha256);
 const original=JSON.parse(baseManifest),files=original.files;
 const baseBytes=path=>{const b=read(join(base,path));assert.equal(hash(b),files[path]);return b;};
 const staticBytes=baseBytes(staticPath),stations=new Map();
 for(const [id,name,address,lat,lon,operator,,,groups] of parsed(staticBytes,staticPath)){
   const s=stations.get(id)??{id,name,address,lat,lon,operator,points:[]};stations.set(id,s);
   for(const [,label,current,power,,,ids] of groups){
     const standard=/^IRVE · (CCS|Type 2|CHAdeMO) [\d.,]+ kW$/.exec(label)?.[1]??null;
     for(const p of ids)s.points.push({id:p,site:id,operator,address,lat,lon,current,power,standard,country:'FR'});
   }
 }
 const baseline=new Map(),baseInner=parsed(baseBytes(prefix+'manifest.json'),prefix+'manifest.json');let originalCount=0;
 for(const t of baseInner.tiles){
   const path=prefix+t.file,bytes=baseBytes(path);assert.equal(hash(bytes),t.sha256);const tile=parsed(bytes,path);assert.equal(tile.country,'FR');assert.equal(tile.emspOffers.length,t.count);originalCount+=t.count;
   for(const o of tile.emspOffers)for(const id of o.evseIds??[]){const k=norm(id),a=baseline.get(k)??[];a.push(o);baseline.set(k,a);}
 }
 const rawGroups=findNationalGroups({stations:[...stations.values()],locations:view.locations,verified:view.verified,targetIds:target.targetIds,baseline});
 const lookup=new Map(rawGroups.groups.map(g=>[groupKey(g.site.id,g.sourceLocationPk,g.targets[0]),g]));
 assert.equal(lookup.size,rawGroups.groups.length);
 const aliasCandidates=findAliasExact({stations:[...stations.values()],locations:view.locations,verified:view.verified,targetIds:target.targetIds,baseline});
 const aliasLookup=new Map(aliasCandidates.candidates.map(c=>[c.id,c]));
 for(const x of [...rows,...adds]){if(x.aliasEvidence){const a=aliasLookup.get(x.id);assert(a,'No independently verified registered alias');aliasEvidence(x,a,{view,target,irveHash:hash(staticBytes),irveReceiptHash:files[irvePath],now});continue;}
 const e=x.groupEvidence,g=lookup.get(groupKey(e?.stationId,e?.sourceLocationPk,e?.profile??{}));assert(g,'No independently verified station/profile group');groupEvidence(x,g,{view,target,irveHash:hash(staticBytes),irveReceiptHash:files[irvePath],now});}
 const exactReport=exact.rows.length+exact.additions.length?exactStage(base,exact,dest,now):null;
 if(exactReport)assert.equal(exactReport.baselineCount,originalCount);
 const outer=exactReport?JSON.parse(read(join(dest,'data-manifest.json'))):structuredClone(original);
 const beforeGroup=outer.files.copy?outer.files.copy():{...outer.files};
 const readStage=path=>{const b=read(existsSync(join(dest,path))?join(dest,path):join(base,path));assert.equal(hash(b),outer.files[path],path);return b;};
 const inner=parsed(readStage(prefix+'manifest.json'),prefix+'manifest.json'),patches=new Map();
 const want=new Map(rows.map(x=>[x.prior.id,x])),newIds=new Set(adds.map(x=>x.fresh.id)),newPdc=new Set(adds.map(x=>x.id)),visited=new Set(),applied=new Set(),samples=[];
 assert.equal(want.size,rows.length);assert.equal(newIds.size,adds.length);assert.equal(newPdc.size,adds.length);
 for(const t of inner.tiles){
   const path=prefix+t.file,bytes=readStage(path);assert.equal(hash(bytes),t.sha256);
   const tile=parsed(bytes,path);assert.equal(tile.country,'FR');assert.equal(tile.emspOffers.length,t.count);
   let changed=false;
   const amended=tile.emspOffers.map(e=>{
     assert(!newIds.has(e.id)&&!(e.evseIds??[]).some(id=>newPdc.has(norm(id))));
     if(!want.has(e.id))return e;
     const x=want.get(e.id);assert(!visited.has(e.id));assert.equal(tileFor(x),t.file);
     const v=x.aliasEvidence?replaceAlias(e,x):replaceGroup(e,x);visited.add(e.id);changed=true;samples.push({lat:x.latitude,lon:x.longitude,offerId:e.id,expected:x.expectedSimulation});return v;
   });
   for(const x of adds.filter(x=>x.tile===t.file)){
     assert(!applied.has(x.id));applied.add(x.id);amended.push(x.aliasEvidence?addAlias(x):addGroup(x));samples.push({lat:x.latitude,lon:x.longitude,offerId:x.fresh.id,expected:x.expectedSimulation});changed=true;
   }
   if(changed){
     const b=gzipSync(encode({...tile,emspOffers:amended}));patches.set(path,b);t.sha256=outer.files[path]=hash(b);t.count=amended.length;t.bytes=b.length;
   }
 }
 assert.equal(visited.size,rows.length);assert.equal(applied.size,adds.length);
 const afterCount=inner.tiles.reduce((n,t)=>n+t.count,0),added=(exactReport?.additions??0)+adds.length,replaced=(exactReport?.replacements??0)+rows.length;
 assert.equal(afterCount,originalCount+added);
 const innerBytes=encode(inner);patches.set(prefix+'manifest.json',innerBytes);outer.files[prefix+'manifest.json']=hash(innerBytes);
 const review=parsed(readStage(reviewPath),reviewPath);
 assert.equal(review.platforms.electroverse.manifestSha256,beforeGroup[prefix+'manifest.json']);
 review.platforms.electroverse.manifestSha256=outer.files[prefix+'manifest.json'];
 const reviewBytes=gzipSync(encode(review));patches.set(reviewPath,reviewBytes);outer.files[reviewPath]=hash(reviewBytes);
 const final=encode(outer);patches.set('data-manifest.json',final);
 const modified=Object.keys(outer.files).filter(k=>outer.files[k]!==files[k]).sort();
 const expected=[...new Set([...(exactReport?.files??[]),...patches.keys()])].filter(k=>k!=='data-manifest.json').sort();
 assert.deepEqual(modified,expected);assert(modified.every(k=>k===reviewPath||k.startsWith(prefix)));
 for(const [path,b] of patches){const dst=join(dest,path);mkdirSync(dirname(dst),{recursive:true});write(dst,b);}
 return {publication:false,lot:proposal.lot,lotReceipt:proposal.lotReceipt,parentRevision:pointer.revision,baselineCount:originalCount,afterCount,additions:added,replacements:replaced,groupAdditions:adds.filter(x=>x.groupEvidence).length,groupReplacements:rows.filter(x=>x.groupEvidence).length,aliasAdditions:adds.filter(x=>x.aliasEvidence).length,aliasReplacements:rows.filter(x=>x.aliasEvidence).length,candidateSha:hash(final),files:[...modified,'data-manifest.json'].sort(),samples:[...(exactReport?.samples??[]),...samples]};
}

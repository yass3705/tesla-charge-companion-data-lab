import assert from 'node:assert/strict';
import {createUnknownNationalProof,UNKNOWN_POLICY} from '../scripts/ev_fr_unknown_national_status.mjs';
import {replaceOffer} from '../scripts/ev_fr_national_unknown_exact_writer.mjs';
const ids=["FRECHECMAFN2","FRECHECMAFN3","FRECHECMAFN1","FRECHECFHJT1","FRECHECFHJT3","FRECHECFHJT2","FRECHECBBJQ1","FRECHECBBJQ3","FRECHECBBJQ2","FRECHECMRNV3","FRECHECMRNV2","FRECHECMRNV1","FRECHECGSJT1","FRECHECJAJK1","FRECHECJAJK3","FRECHECJAJK2","FRECHECPREA2","FRECHECPREA3","FRECHECPREA1","FRECHECAWSH1","FRECHECHZFH3","FRECHECHZFH1","FRECHECHZFH2","FRECHECEYZQ1","FRECHECEYZQ2","FRECHECEYZQ3"],positive='FRECHECAWSH1',site='FRECHPCAWSH',when='2026-12-23T08:50:13.457686Z';
const h=x=>x.repeat(64),hashes={all:h('a'),access:h('b'),dynamic:h('c'),receipt:h('d')};
function fixture(){
 const receipt={state:'accepted',source:'FR:irve_national',publication:false,allSha256:hashes.all,dynamicSha256:hashes.dynamic,sourceRetrievedAt:when,dynamicMatchedPdc:26,runId:51290671627};
 const manifest={dataset:'france-irve-static-v9',allSha256:hashes.all,sourceSha256:h('e'),sourceRetrievedAt:when,siteAccess:{}};
 const dynamic={country:'FR',generatedAt:when,enServicePdcIds:[positive],records:ids.filter(x=>x!==positive).map(id_pdc_itinerance=>({id_pdc_itinerance,etat_pdc:'inconnu'})),matchedPdc:26,states:{en_service:1}};
 const stations=ids.map(id=>{const s=id===positive?site:'FRSITE'+id;manifest.siteAccess[s]='open';return [s,'site','addr',48,2,'EASYCHARGE',1,0,[['g','IRVE · Type 2 22 kW','AC',22,1,[],[id]]]]});
 return {receipt,manifest,dynamic,stations,hashes};
}
const f=fixture(),proof=createUnknownNationalProof(f),p=proof(positive,site,'UNKNOWN');
assert.equal(p.schema,UNKNOWN_POLICY);assert.equal(p.sourceStatus,'UNKNOWN');assert.equal(p.availabilityInferred,false);assert.equal(p.nationalState,'en_service');
assert.equal(ids.length,26);assert(ids.filter(x=>x!==positive).every(x=>proof(x,'FRSITE'+x,'UNKNOWN')===null));
for(const st of ['OFFLINE','OUTOFORDER','INOPERATIVE','OUT_OF_ORDER','OUT_OF_SERVICE','REMOVED','AVAILABLE','CHARGING'])assert.equal(proof(positive,site,st),null);
for(const code of ['mixed','restricted','conditional','customers','unknown',undefined]){const x=fixture();x.manifest.siteAccess[site]=code;assert.equal(createUnknownNationalProof(x)(positive,site,'UNKNOWN'),null);}
for(const change of [
 x=>{x.dynamic.enServicePdcIds.push(positive);x.dynamic.states.en_service++;x.dynamic.records.pop();},
 x=>{x.dynamic.records[0].id_pdc_itinerance=positive;},
 x=>{x.stations.push(['OTHER','site','addr',48,2,'EASYCHARGE',1,0,[['g','IRVE · Type 2 22 kW','AC',22,1,[],[positive]]]])},
 x=>{x.dynamic.enServicePdcIds[0]='OTHER'},
]){const x=fixture();change(x);assert.equal(createUnknownNationalProof(x)(positive,site,'UNKNOWN'),null);}
for(const change of [x=>{x.receipt.dynamicSha256=h('f')},x=>{x.manifest.allSha256=h('f')},x=>{x.dynamic.generatedAt='2026-12-22T00:00:00Z'}]){const x=fixture();change(x);assert.throws(()=>createUnknownNationalProof(x));}
const oldAt='2026-12-20T08:00:00Z',nextAt='2026-12-23T09:00:00Z',lot=h('9');
const old={provider:'Electroverse',countries:['FR'],verifiedScope:'exact_evse',currency:'EUR',evseIds:[positive],pricing:{rules:[{currency:'EUR',billing:'kwh',pricePerKwh:.5}]},metadata:{checkedAt:oldAt,electroverseLocationPk:'1',electroverseEvsePk:'2',sourceStatus:'AVAILABLE'}};
const fresh={...structuredClone(old),pricing:{rules:[{currency:'EUR',billing:'kwh',pricePerKwh:.4}]},metadata:{...old.metadata,checkedAt:nextAt,sourceStatus:'UNKNOWN'}};
const x={id:positive,prior:old,fresh,lotReceipt:lot,sourceRawSha256:lot,observedAt:nextAt,locationPk:'1',unitPk:'2',nationalStatusProof:p};
const opts={now:Date.parse('2026-12-23T10:00:00Z'),lotReceipt:lot,verify:proof};
const result=replaceOffer(old,x,opts);
assert.equal(result.metadata.sourceStatus,'UNKNOWN');assert.equal(result.metadata.lastExactSourceStatus.status,'AVAILABLE');assert.deepEqual(result.metadata.nationalStatusProof,p);
for(const y of [{...x,nationalStatusProof:undefined},{...x,nationalStatusProof:{...p,availabilityInferred:true}},{...x,fresh:{...fresh,metadata:{...fresh.metadata,sourceStatus:'OFFLINE'}}}])assert.throws(()=>replaceOffer(old,y,opts));
console.log('26 exact cases: 1 national active public positive, 25 national unknown held; explicit outages, access, duplicate, stale and forged proofs rejected');

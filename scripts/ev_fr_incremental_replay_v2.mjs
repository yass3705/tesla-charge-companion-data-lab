// Command-line qualification only. Source historical parser and TCC data are
// committed snapshots; this command has no write or network capability.
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { createHash } from 'node:crypto';
import { gunzipSync } from 'node:zlib';
import { execFileSync } from 'node:child_process';
import assert from 'node:assert/strict';
import { replay, spatialPairs } from './ev_fr_historical_identity.mjs';
import {findAliasExact} from './ev_fr_national_operator_alias.mjs';
import { findNationalGroups } from './ev_fr_national_group_qualification.mjs';

const [journal,prod,map,legacyCode]=process.argv.slice(2);
assert(journal&&prod&&map&&(legacyCode||process.env.TCC_BROWSER_REVIEW==='1'),'Usage: node scripts/ev_fr_historical_replay.mjs JOURNAL PROD HISTORIC_MAP HISTORIC_SOURCE');
const src='b9a620d2510b77088d507e34518e44027da2397a';
const [rev,pin,prodTip,offset]=[process.env.JOURNAL_SHA,process.env.JOURNAL_CHAIN_SHA,process.env.TCC_TIP,Number(process.env.JOURNAL_LOT)];
for(const x of [rev,prodTip])assert.match(x,/^[a-f0-9]{40}$/);
assert.match(pin,/^[a-f0-9]{64}$/);assert(Number.isSafeInteger(offset)&&offset>0);
const oldMapBlob='00281c116c4bd10b4d74130c028e23f97a87d223';
const codeBlob='4334625c443b2162b91e31cde40a4d9dd1bf3a5f';
const sha=x=>createHash('sha256').update(x).digest('hex');
const owner=x=>String(x??'').trim().toUpperCase().replace(/[^A-Z0-9]/g,'');
function head(d,expected){
  const git=(...args)=>execFileSync('git',['--no-optional-locks','-C',d,...args],{encoding:'utf8',
    env:{...process.env,GIT_NO_REPLACE_OBJECTS:'1',GIT_OPTIONAL_LOCKS:'0',GIT_TERMINAL_PROMPT:'0'}});
  assert.equal(git('rev-parse','HEAD').trim(),expected);
  assert.equal(git('status','--porcelain','--untracked-files=all','--ignored').trim(),'');
  return git;
}
head(journal,rev);
const gh=head(prod,prodTip);
const prodData=gh('rev-parse','HEAD^').trim();
// V2 is a separate native source, never projected as fictitious v1 receipts.
import {inspectNationalOnce,qualificationInput,loadAdmission} from './ev_fr_national_tcc_source.mjs';
const issuer=process.env.NATIONAL_ADMISSION_ISSUER,issuerRoot=process.env.NATIONAL_ADMISSION_ROOT,inventoryRoot=process.env.NATIONAL_INVENTORY_ROOT,inventoryCommit=process.env.NATIONAL_INVENTORY_SHA;
assert.match(issuer??'',/^[a-f0-9]{40}$/);assert(issuerRoot&&inventoryRoot);
head(issuerRoot,issuer);
const reviewed=loadAdmission({issuerRoot,journalRoot:journal}); // both checkouts are clean and pinned
assert(reviewed?.schema==='tcc/ev-fr-national-source-admission/v2'&&reviewed.approved===true&&reviewed.consumerWorkflowId===464106426);
assert(reviewed.source===src&&reviewed.inventoryCommit===inventoryCommit&&/^fr-live-national-[a-z0-9-]{8,40}$/.test(reviewed.generation));
const base='repos/yass3705/tesla-charge-companion-data-lab/';
const api=(...p)=>execFileSync('gh',['api',...p],{encoding:'utf8'}).trim();
const main=api(base+'branches/main','--jq','.commit.sha');
assert.equal(api(base+'compare/'+issuer+'...'+main+'?per_page=1','--jq','.merge_base_commit.sha'),issuer,'unreviewed issuer');
const nativeTip=api(base+'git/ref/heads/ev-fr-national-v2/'+reviewed.generation,'--jq','.object.sha');
assert.match(nativeTip,/^[a-f0-9]{40}$/);assert.equal(api(base+'compare/'+rev+'...'+nativeTip+'?per_page=1','--jq','.merge_base_commit.sha'),rev,'journal commit not in native ref');
const sourceView=await inspectNationalOnce({root:journal,commit:rev,inventoryRoot,inventoryCommit,admission:reviewed,
  fetchOfficialRun:id=>JSON.parse(execFileSync('gh',['api','repos/yass3705/tesla-charge-companion-data-lab/actions/runs/'+id],{encoding:'utf8'})),
  fetchOfficialJobs:id=>JSON.parse(execFileSync('gh',['api','repos/yass3705/tesla-charge-companion-data-lab/actions/runs/'+id+'/jobs?per_page=100'],{encoding:'utf8'}))},process.env.NATIONAL_VIEW_CACHE);
assert(sourceView.chain===pin&&sourceView.generation===reviewed.generation);
const input=qualificationInput(sourceView,offset);
const {locations,verified,targetIds}=input,targetReceipt=input.receipt,previous=sourceView.eventChain;
const oldMap=readFileSync(map),oldCode=legacyCode?readFileSync(legacyCode):null;
const blob=file=>execFileSync('git',['hash-object','--no-filters',file],{encoding:'utf8'}).trim();
assert.equal(blob(map),oldMapBlob);if(legacyCode)assert.equal(blob(legacyCode),codeBlob);
const historical=new Map(JSON.parse(oldMap).mappings.map(x=>[String(x.electroverseLocationPk),new Set(x.irvePdcIds.map(owner))]));
const done=new Set(verified.map(x=>x.id));
const p=JSON.parse(readFileSync(join(prod,'current.json')));
const m=readFileSync(join(prod,'data-manifest.json')), mf=JSON.parse(m).files;
assert.equal(p.revision,prodData);assert.equal(p.manifestSha256,sha(m));
function pinned(path){const b=readFileSync(join(prod,path));assert.equal(sha(b),mf[path],path);return b;}
const irveRaw=pinned('runtime/data/v9/france-static/all.json.gz');
const irveReceipt=JSON.parse(pinned('snapshot-inputs/FR/irve-renewal.json'));
assert(Number.isSafeInteger(irveReceipt.runId)&&irveReceipt.runId>0);assert.equal(irveReceipt.allSha256,sha(irveRaw));
const stations=new Map();
for(const [id,name,address,lat,lon,operator,,,groups] of JSON.parse(gunzipSync(irveRaw))){
  if(!stations.has(id))stations.set(id,{id,name,address,lat,lon,operator,points:[],pdcs:new Set()});
  const s=stations.get(id);
  for(const [,label,current,power,,,ids] of groups){
    const standard=/^IRVE · (CCS|Type 2|CHAdeMO) [\d.,]+ kW$/.exec(label)?.[1]??null;
    for(const p of ids){s.points.push({id:p,site:id,operator,address,lat,lon,current,power,standard,country:'FR'});s.pdcs.add(p);}
  }
}
const overlay='snapshot-inputs/FR/platforms/electroverse/';
const tiles=Object.keys(mf).filter(x=>x.startsWith(overlay)&&x.endsWith('.json.gz'));
assert(tiles.length>300);
const published=new Set(),baseline=new Map();
for(const f of tiles){
  const raw=JSON.parse(gunzipSync(pinned(f)));
  assert(raw.country==='FR'&&Array.isArray(raw.emspOffers));
  for (const offer of raw.emspOffers) for(const id of offer.evseIds??[]){const k=owner(id);published.add(k);const arr=baseline.get(k)??[];arr.push(offer);baseline.set(k,arr);}
}
assert(published.size>50_000);
// Run the original pure historical matching section verbatim. Exclude all
// imports, supplier calls, external CSV loading and the writing tail.
const stationPoints=[...stations.values()].filter(s=>Number.isFinite(s.lat)&&Number.isFinite(s.lon));
if(legacyCode){
const legacy=oldCode.toString('utf8');
const range=(start,end)=>{
  const left=legacy.indexOf(start),right=legacy.indexOf(end,left);
  assert(left>=0&&right>left,'historic code markers mismatch');
  return legacy.slice(left,right);
};
const inner=range('const cellKey=','const lower=')+
  range('function hav(','async function latestIrve(')+
  range('function gridify(','const t0=')+
  'export function run(stations,ev){'+range('const sg=','mappings.sort')+'return mappings;}';
const historicCode=await import('data:text/javascript;base64,'+Buffer.from('const CELL=.0025;\n'+inner).toString('base64'));
const locationsMap=new Map(locations.map(q=>[q.pk,q]));
const actualPairs=historicCode.run(new Map(stationPoints.map(s=>[s.id,s])),locationsMap);
const ourPairs=spatialPairs(stationPoints,locations);
assert.equal(actualPairs.length,ourPairs.size,'historic pair parity count');
for(const row of actualPairs){
 const now=ourPairs.get(row.electroverseLocationPk);
 assert(now&&now.site===row.irveStationId&&Number(now.distance.toFixed(2))===row.evidence.distanceM,
  'historic pair parity disagreement');
}
}
const found=[];
const result=replay({stations:stationPoints,locations,verified,published,historic:historical,includeUnit:u=>targetIds.has(String(u.station)),onCandidate:c=>found.push({...c,previousOffers:baseline.get(c.id)??[]})});
const groupFound=findNationalGroups({stations:stationPoints,locations,verified,targetIds,baseline});
const aliasFound=findAliasExact({stations:stationPoints,locations,verified,targetIds,baseline});
export {found,groupFound,aliasFound,baseLineForQualification,offset,targetReceipt,targetIds,result};
function baseLineForQualification(){return {p,tiles,overlay,pinned,dataManifest:JSON.parse(m),verifiedOrigin:{journalVerified:true,irveVerified:true,
  journalCommit:rev,journalPin:pin,nativeChainSha:previous,...input.origin,irveReceiptSha256:mf['snapshot-inputs/FR/irve-renewal.json'],
  irveVersion:sha(irveRaw),irveRun:irveReceipt.runId,irveRetrievedAt:irveReceipt.sourceRetrievedAt}};}
assert.equal(result.uniqueStrictCandidates,(result.counts.alreadyPublishedElectroversePdc??0)+(result.counts.newVsPinnedElectroversePdc??0));
if (process.env.PRICE_QUAL !== '1') console.log(JSON.stringify({journal:rev,lot:offset,targetCount:targetIds.size,strictMatchesForLot:found.length,prod:prodData,allHistoricSpatialPairsReproduced:!!legacyCode,
  comparedOverlayTiles:tiles.length,actualMappingStations:historical.size,actualPilotStations:done.size,
  ...result},null,2));

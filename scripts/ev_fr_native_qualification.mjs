// Read-only qualification of a pinned native Data Lab Electroverse pilot.
// No provider transport, application, receipt signing, publish or file mutation.
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { lstat, readFile, readdir } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { read as validateJournalState, SOURCE } from './ev_fr_after.mjs';
import { decode as decodeIrve } from './ev_fr_irve.mjs';
import { reconcileLots } from './ev_fr_review.mjs';
import { compileG5CpoProofs } from './lib/electroverse_g5_matching_hierarchy.mjs';

const sha = data => createHash('sha256').update(data).digest('hex');
const digest = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
const commit = value => typeof value === 'string' && /^[a-f0-9]{40}$/.test(value);
const identifier = value => String(value ?? '');
const pdc = value => typeof value === 'string' && /^[A-Z0-9*\s-]+$/i.test(value)
  ? value.toUpperCase().replace(/[\s*-]/g, '') : '';
const check = (condition, reason) => { if (!condition) throw new Error(reason); };
const lotName = n => 'lot-' + String(n).padStart(6, '0');
const keyOf = ({receipt, station, evse, connector}) =>
  JSON.stringify([receipt, ...[station, evse, connector].map(identifier)]);
const pointKey = x => [x.id, x.site, x.operator].join('|');
const typeMap = new Map([
  ['IEC_62196_T2', ['Type 2', 'AC']],
  ['IEC_62196_T2_COMBO', ['CCS', 'DC']],
  ['CHADEMO', ['CHAdeMO', 'DC']],
]);

function git(root, args) {
  return execFileSync('git', ['--no-optional-locks', '-C', root, ...args], {
    env: {...process.env, GIT_NO_REPLACE_OBJECTS:'1', GIT_OPTIONAL_LOCKS:'0', GIT_TERMINAL_PROMPT:'0'},
    maxBuffer: 32 * 1024 * 1024,
  });
}
function verifyHead(root, expected) {
  check(commit(expected) && resolve(root) === git(root, ['rev-parse', '--show-toplevel']).toString().trim(),
    'checkout root mismatch');
  check(git(root, ['rev-parse', 'HEAD']).toString().trim() === expected, 'checkout commit mismatch');
  check(!git(root, ['status', '--porcelain', '--untracked-files=all', '--ignored']).length, 'dirty checkout');
}
// Read the actual committed object, not untrusted overlays or local files.
function at(root, revision, path) { return git(root, ['show', revision + ':' + path]); }

export function toTechnicalProfile(standard, observedCurrent, declaredCountry, lat, lon) {
  const scheme = typeMap.get(standard);
  const frenchInterior = Number.isFinite(lat) && Number.isFinite(lon) &&
    lat >= 48.4 && lat <= 49.3 && lon >= 1.5 && lon <= 3.1;
  if (!scheme || !frenchInterior || (declaredCountry != null && declaredCountry !== 'FR')) return null;
  const [name, current] = scheme;
  if (observedCurrent != null && observedCurrent !== current) return null;
  return {standard:name, current, country:'FR'};
}

export function parseReviewedOwnership(bytes, expectedDigest) {
  if (bytes == null && expectedDigest == null) return {registry:{schemaVersion:1,approvedPairs:[]}, bindings:new Map()};
  check(bytes && digest(expectedDigest) && sha(bytes) === expectedDigest, 'ownership ledger digest mismatch');
  const doc = JSON.parse(bytes);
  check(doc.schemaVersion === 1 && Array.isArray(doc.bindings), 'ownership ledger format');
  compileG5CpoProofs(doc.registry);
  const bindings = new Map();
  for (const binding of doc.bindings) {
    check(digest(binding.receipt) && ['station','evse','connector','supplierOperatorId'].every(
      k => /^\d+$/.test(identifier(binding[k]))) &&
      binding.reviewStatus === 'INDEPENDENT_CONNECTOR_REVIEW_APPROVED' &&
      typeof binding.supplierRecord === 'string' && /^https:\/\//.test(binding.supplierRecord) &&
      typeof binding.nationalRecord === 'string' && /^https:\/\//.test(binding.nationalRecord) &&
      binding.supplierRecord !== binding.nationalRecord &&
      /^FR[A-Z0-9]{3}E[A-Z0-9]+$/.test(pdc(binding.sourceReference)) &&
      pdc(binding.sourceReference) === pdc(binding.targetPdcId) &&
      typeof binding.targetSite === 'string' && binding.targetSite &&
      typeof binding.targetOperator === 'string' && binding.targetOperator,
    'unreviewed or unscoped ownership binding');
    const k = keyOf(binding);
    check(!bindings.has(k), 'duplicate ownership binding');
    bindings.set(k,binding);
  }
  return {registry:doc.registry,bindings};
}

export function prepareNativeEvidence({receipt, entry, unit, connector, ownership, targets}) {
  const {id:station, detail, observedAt} = entry;
  const {pk:evse, physicalReference:reference} = unit;
  const {pk:connectorId} = connector;
  const lat = detail.latitude ?? detail.coordinates?.latitude;
  const lon = detail.longitude ?? detail.coordinates?.longitude;
  const profile = toTechnicalProfile(connector.standard?.name, connector.powerType, detail.countryCode, lat, lon);
  const original = {station, evse, connector:connectorId, reference, physicalReference:reference, observedAt,
    lat, lon, address:detail.address, power:connector.kilowatts,
    priceEvidence:connector.priceComponents?.length || connector.complexPricingDetail?.restrictions?.length ||
      connector.isChargingFree === true ? 'present' : 'missing-in-response'};
  if (!profile) return {input:original, technical:false, ownership:false};
  const input={...original,...profile};
  const binding=ownership.bindings.get(keyOf({receipt,station,evse,connector:connectorId}));
  const candidates=targets.get(pdc(reference)) ?? [];
  if (!binding || candidates.length !== 1) return {input,technical:true,ownership:false};
  const point=candidates[0];
  const liveSupplier=detail.operatorId ?? detail.operator?.id;
  // A label alone is never used to bind operators. The receipt and source
  // connector identity must match, and the same reviewed target must still
  // exist with identical technical facts in the independently pinned IRVE.
  if (pdc(binding.sourceReference)!==pdc(reference) || binding.targetPdcId!==point.id ||
      binding.targetSite!==point.site || binding.targetOperator!==point.operator ||
      (liveSupplier!=null && identifier(liveSupplier)!==identifier(binding.supplierOperatorId)) ||
      point.country!=='FR' || point.standard!==profile.standard || point.current!==profile.current ||
      point.power!==input.power) return {input,technical:true,ownership:false};
  // Site is deliberately not inserted into input: the existing G5 geo/address
  // corroboration still runs instead of being short-circuited by this binding.
  return {input:{...input,operatorId:identifier(binding.supplierOperatorId)},
    technical:true,ownership:true};
}

export async function qualify({journalRoot, productionRoot, lock, expectedTiles, ledgerBytes = null}) {
  check(/^fr-live-\d{8}-\d+$/.test(lock.generation) && lock.sourceCommit === SOURCE &&
    commit(lock.journalCommit) && digest(lock.journalPin) && commit(lock.productionTip) &&
    commit(lock.productionRevision) && digest(lock.productionManifest) && Number.isSafeInteger(lock.irveRun) &&
    Number.isSafeInteger(lock.count) && lock.count > 1, 'incomplete pinned qualification');
  check(expectedTiles.length===568 && digest(lock.expectedTilesSha256) &&
    sha(JSON.stringify([...expectedTiles].sort()))===lock.expectedTilesSha256, 'inventory tile lock mismatch');
  verifyHead(journalRoot, lock.journalCommit);
  verifyHead(productionRoot, lock.productionTip);
  const head = JSON.parse(at(journalRoot,lock.journalCommit,'head.json'));
  check(head.count===lock.count && head.pin===lock.journalPin && head.source===SOURCE &&
    head.generation===lock.generation, 'journal head lock mismatch');
  const dirs=await readdir(journalRoot);
  check(dirs.filter(d=>d!=='.git').length===head.count+1 &&
    dirs.filter(d=>d!=='head.json'&&d!=='.git').every(d=>/^lot-\d{6}$/.test(d)), 'unexpected journal members');
  const {count,state} = await validateJournalState(journalRoot,head.generation,expectedTiles,head.pin);
  check(count===head.count && !state.queue.length && !state.stop &&
    Number.isSafeInteger(lock.pilotSize) && lock.pilotSize>0 &&
    state.done.length+state.deferred.length===lock.pilotSize, 'pilot not terminal or inventory not reconciled');
  // decodeIrve checks the public manifest, pointer-parent identity, source
  // receipt, IRVE snapshot digest and accepted source before parsing rows.
  const prodPath = path => at(productionRoot,lock.productionTip,path);
  check(JSON.parse(prodPath('current.json')).manifestSha256===lock.productionManifest &&
    git(productionRoot,['rev-parse','HEAD^']).toString().trim()===lock.productionRevision,
  'public production pointer mismatch');
  const {points,version,origin} = decodeIrve(prodPath,lock.productionTip,lock.productionRevision);
  check(origin.runId===lock.irveRun, 'IRVE run mismatch');
  const ownership=parseReviewedOwnership(ledgerBytes,lock.ownershipLedgerSha256);
  const targets=new Map();
  for (const point of points) {
    const k=pdc(point.id);
    if (!k || !/^FR[A-Z0-9]{3}E[A-Z0-9]+$/.test(k)) continue;
    if (!targets.has(k)) targets.set(k,new Map());
    // Retain every technically distinct row; even identical duplicates are
    // kept by the main reconciler and can block before any promotion.
    const group=targets.get(k);
    const mk=JSON.stringify([pointKey(point),point.lat,point.lon,point.address,point.current,point.power,point.standard]);
    group.set(mk,point);
  }
  for (const [k,v] of targets) targets.set(k,[...v.values()]);
  const lots=[];
  let previous=null, technical=0, scopedOwnership=0, connectorCount=0;
  for(let n=0;n<count;n++){
    const dir=lotName(n);
    const raw=at(journalRoot,lock.journalCommit,dir+'/raw.json');
    const receiptBytes=at(journalRoot,lock.journalCommit,dir+'/receipt.json');
    // Native loader already verified worktree hashes and state; prove that
    // the same exact committed bytes back every partition consumed here.
    check(sha(await readFile(join(journalRoot,dir,'raw.json')))===sha(raw) &&
      sha(await readFile(join(journalRoot,dir,'receipt.json')))===sha(receiptBytes), 'checkout byte drift');
    const payload=JSON.parse(raw), r=JSON.parse(receiptBytes);
    check(payload.synthetic===false && r.schema==='fr-history/v1' && r.generation===head.generation &&
      r.number===n && r.source===SOURCE && r.previous===previous && r.rawSha256===sha(raw) &&
      r.publication===false && r.imported===false,'non-native or unverified journal partition');
    previous=sha(receiptBytes);
    if(!n) continue;
    const evidence=[];
    const c=payload.result.checkpoint;
    for(const entry of c.verified) for(const {node:unit} of entry.detail.evses.edges)
      for(const {node:connector} of unit.connectors.edges){
        const mapped=prepareNativeEvidence({receipt:previous,entry,unit,connector,ownership,targets});
        connectorCount++;
        if(mapped.technical) technical++;
        if(mapped.ownership) scopedOwnership++;
        evidence.push({...mapped.input,contradiction:c.pending.length!==0||!!c.halt});
      }
    lots.push({version,receipt:previous,evidence});
  }
  check(previous===head.pin,'terminal pin mismatch');
  verifyHead(journalRoot,lock.journalCommit);
  verifyHead(productionRoot,lock.productionTip);
  const args={lots,version,points,registry:ownership.registry,baseline:[]};
  const result=reconcileLots(args);
  if(lock.testDuplicateReplay===true){
    const repeated=reconcileLots({...args,lots:[...lots,...lots]});
    check(sha(JSON.stringify(result.decisions))===sha(JSON.stringify(repeated.decisions)),'duplicate receipt not idempotent');
  }
  return {schemaVersion:1,mode:'qualification_only',generation:head.generation,journalCommit:lock.journalCommit,
    journalPin:head.pin,productionRevision:lock.productionRevision,irveRun:origin.runId,irveVersion:version,
    lots:lots.length,verified:state.done.length,deferred:state.deferred.length,connectorCount,technical,scopedOwnership,
    confirmedIdentities:result.decisions.filter(r=>r.reason==='confirmed').length,
    withPriceComponents:result.decisions.filter(r=>r.priceEvidence==='present').length,
    decisionCounts:result.totals,decisionsSha256:sha(JSON.stringify(result.decisions)),
    duplicateReplayVerified:lock.testDuplicateReplay===true,admittedTariffs:0,imported:false,publication:false};
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  const [journalRoot,productionRoot,lockPath,tilesPath,ledgerPath] = process.argv.slice(2);
  if (![journalRoot,productionRoot,lockPath,tilesPath].every(Boolean)) throw Error(
    'Usage: node scripts/ev_fr_native_qualification.mjs JOURNAL PROD LOCK_JSON EXPECTED_TILES_JSON [REVIEWED_OWNERSHIP_JSON]');
  // File sizes stay bounded by trusted operator-controlled inputs.
  check((await lstat(lockPath)).size<=100_000&&(await lstat(tilesPath)).size<=100_000&&
    (!ledgerPath||(await lstat(ledgerPath)).size<=16_000_000),'unreasonable qualification input size');
  const report=await qualify({journalRoot:resolve(journalRoot),productionRoot:resolve(productionRoot),
    lock:JSON.parse(await readFile(lockPath)),expectedTiles:JSON.parse(await readFile(tilesPath)),
    ledgerBytes:ledgerPath?await readFile(ledgerPath):null});
  console.log(JSON.stringify(report,null,2));
}

// Proposal for strictly scoped historical exact identity proof. This module is
// used solely by the non-promotable rehearsal, not by the runtime G5 exporter.
import { classifyStrict } from './ev_fr_historical_identity.mjs';
import { qualifyGrid } from './ev_fr_pricing_qualification.mjs';

export const EVIDENCE_PATH='historical-exact-verified';
const DAY=86400000;
const DIGEST=/^[a-f0-9]{64}$/;
const COMMIT=/^[a-f0-9]{40}$/;
const TIMESTAMP=/(?:Z|[+-]\d\d:\d\d)$/;
const norm=x=>String(x??'').normalize('NFKD').toUpperCase().replace(/[\u0300-\u036f]/g,'').replace(/[^A-Z0-9]/g,'');
const nameValid=x=>typeof x==='string'&&norm(x).length>=3&&!['UNKNOWN','INCONNU','AUTRE','AUTRES','NA','NULL','DEFAULT','CHARGING','CHARGE'].includes(norm(x));
const finite=x=>Number.isFinite(x);
const past=(x,now,window)=>typeof x==='string'&&TIMESTAMP.test(x)&&finite(Date.parse(x))&&now>=Date.parse(x)&&now-Date.parse(x)<=window;
const digits=x=>/^\d{1,20}$/.test(String(x??''));
const allNumbers=x=>Array.isArray(x)&&x.every(digits)&&new Set(x.map(String)).size<=1;
const gate=(disposition,why)=>({path:EVIDENCE_PATH,disposition,why,admitted:false,publishable:false});
// National geometry is independently pinned and selected IDs are checked by inspectNational.
// A strict mutual spatial pairing and a unique national IRVE PDC remain mandatory.
const metropolitanEnvelope=(a)=>finite(a?.lat)&&finite(a?.lon)&&a.lat>=41&&a.lat<=51.2&&a.lon>=-5.6&&a.lon<=9.8;

/**
 * Builds an exact-review receipt only when supplied with already verified
 * journal and IRVE evidence from the isolated loader. No numeric CPO code is
 * created. No alternate proof applies to suffixes, other countries or groups. Only the reviewed national source adapter may invoke this version.
 * The caller must pass source and target facts separately, and must not pass
 * this receipt to an active ingestion or promotion interface.
 */
export function reviewHistoricalExactDraft(candidate,{configuration,provenance,compiler,now}){
  if(configuration?.path!==EVIDENCE_PATH||configuration?.mode!=='draft_rehearsal'||
    configuration?.promotion!==false||configuration?.requireReview!==true)
    return gate('hold','not_explicit_draft');
  const {source,point,oldRoute,sourceOwners,nationalOwners,aliases,providerTariffGridCount,sourceConnectorCount}=candidate;
  if(!finite(now)||provenance?.journalVerified!==true||provenance?.irveVerified!==true||
    !COMMIT.test(String(provenance.journalCommit))||!DIGEST.test(String(provenance.journalPin))||
    !DIGEST.test(String(provenance.lotReceipt))||!DIGEST.test(String(provenance.sourceRawSha256))||
    !DIGEST.test(String(provenance.irveReceiptSha256))||!DIGEST.test(String(provenance.irveVersion))||
    !Number.isSafeInteger(provenance.irveRun)||
    !past(provenance.irveRetrievedAt,now,7*DAY)||!past(source?.observedAt,now,7*DAY))
    return gate('hold','unverified_or_stale_inputs');
  if(provenance.sourceKind!=='native-v2'||!DIGEST.test(String(provenance.geometryPin))||!DIGEST.test(String(provenance.selectionPin))||!DIGEST.test(String(provenance.inventoryPin))||!metropolitanEnvelope(source)||!metropolitanEnvelope(point)||point.country!=='FR'||
    (source.country!=null&&source.country!=='FR'))
    return gate('hold','cross_country_or_outside_verified_national');
  if(!Array.isArray(aliases)||aliases.length!==0)return gate('hold','alias_or_uncertain_reference');
  if(!oldRoute||!finite(oldRoute.distance)||oldRoute.distance<0||oldRoute.distance>15||
    !(oldRoute.firstMargin>=10)||!(oldRoute.secondMargin>=10))
    return gate('hold','mutual_geo_margin_unproved');
  if(!nameValid(source.operator)||!nameValid(point.operator)||norm(source.operator)!==norm(point.operator))
    return gate('hold','operator_label_not_independently_corroborated');
  const observed=source.operatorNumericIds;
  const expected=candidate.reviewedExpectedNumericIds;
  if(!allNumbers(observed)||!allNumbers(expected)||
     (observed.length&&expected.length&&String(observed[0])!==String(expected[0])))
    return gate('hold','numeric_operator_contradiction');
  if(!Array.isArray(source?.connectors)||sourceConnectorCount!==source.connectors.length||
      providerTariffGridCount!==1)
    return gate('hold','multiple_or_uncertain_connector_tariff_grids');
  const same=classifyStrict({source,point,oldRoute,sourceOwners,nationalOwners,sourceConnectors:source.connectors});
  if(same.state!=='exact-identity-review-candidate'||same.connector!==candidate.connector)
    return gate('hold',same.state==='exact-identity-review-candidate'?'wrong_connector_price_scope':same.state);
  if(!['AVAILABLE','CHARGING','UNKNOWN','OUTOFORDER','INOPERATIVE','OFFLINE','OUT_OF_ORDER','OUT_OF_SERVICE','REMOVED'].includes(source.status))
    return gate('hold','missing_or_unrecognized_status');
  const quote=qualifyGrid(candidate,{compiler,now});
  if(!quote.ok)return gate('hold',quote.reason);
  return {...gate(source.status==='UNKNOWN'?'review_unknown_status':'ready_for_review',null),
    sourceReceipt:provenance.lotReceipt,irveReceipt:provenance.irveReceiptSha256,
    targetId:point.id,operatorNumericIdAdded:false,sourceStatus:source.status,tariff:quote.offer,
    identityOnlyEvidence:{operatorLabel:point.operator,geoMetres:oldRoute.distance,
      type:point.standard,powerKw:point.power,current:point.current}};
}

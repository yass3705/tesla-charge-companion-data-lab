// Read-only Electroverse V9 price rehearsal. Historical exact identities are
// review candidates, not an override of the admission/ownership gate.
import { createHash } from 'node:crypto';
const hash=x=>createHash('sha256').update(x).digest('hex');
const terms=['ConsumptionRate','TimeRate','ParkingTimeRate','ConnectionFee','VAT'];
const parseable = {
  ConsumptionRate: /^Consumption rate:\s*(?:€|EUR\s*)(\d+(?:[.,]\d+)?)\s*(?:\/\s*)?kWh$/i,
  TimeRate: /^Time rate:\s*(?:€|EUR\s*)(\d+(?:[.,]\d+)?)\s*\/\s*min$/i,
  ParkingTimeRate: /^(?:Parking time rate|Time rate):\s*(?:€|EUR\s*)(\d+(?:[.,]\d+)?)\s*\/\s*min$/i,
  ConnectionFee: /^Connection fee:\s*(?:€|EUR\s*)(\d+(?:[.,]\d+)?)$/i,
  VAT: /^VAT rate:\s*(0+(?:[.,]0+)?)\s*%$/i,
};
const restrictionKeys=new Set(['restrictionTypes','timeRestrictions','durationRestrictions','dateRestrictions','weekdayRestrictions','priceComponents']);
const days=new Set(['MONDAY','TUESDAY','WEDNESDAY','THURSDAY','FRIDAY','SATURDAY','SUNDAY']);
const day=/^\d{4}-\d{2}-\d{2}$/;
const time=/^(?:(?:[01]\d|2[0-3]):[0-5]\d|24:00)(?::00)?$/;
const scope=k=>String(k??'').trim().toUpperCase().replace(/[^A-Z0-9]/g,'');
const bad=reason=>({ok:false,reason});
const ok=(o,keys)=>Object.keys(o??{}).every(k=>keys.includes(k));
const amount=(o)=>{const a=parseable[o?.__typename]?.exec(String(o?.formattedValue??'').trim().replace(/\u00a0/g,' '));
  return a?Number(a[1].replace(',','.')):NaN;};
const observationTime=x=>typeof x==='string'&&/(Z|[+-]\d\d:\d\d)$/.test(x)?Date.parse(x):NaN;

export async function publishedCompiler(source,expectedDigest,asOf){
  if(hash(source)!==expectedDigest)throw Error('historical parser mismatch');
  if(!day.test(asOf))throw Error('parser requires fixed as-of date');
  const begin=source.indexOf('function activeDateRestriction('),end=source.indexOf('function pricingSig(',begin);
  if(begin<0||end<=begin)throw Error('parser boundaries changed');
  const isolated=source.slice(begin,end);
  if(/\b(?:fetch|readFile|writeFile|process\.env|eval|spawn|exec)\s*\(/.test(isolated))throw Error('parser no longer pure');
  const pre='const text=x=>String(x??"").trim();const round=(x,d=6)=>Number(Number(x).toFixed(d));'+
    'const weekdays={SUNDAY:0,MONDAY:1,TUESDAY:2,WEDNESDAY:3,THURSDAY:4,FRIDAY:5,SATURDAY:6};'+
    'const TODAY_FR='+JSON.stringify(asOf)+';';
  const unit=await import('data:text/javascript;base64,'+Buffer.from(pre+isolated+'export {compileConnector};').toString('base64'));
  return unit.compileConnector;
}
function componentCheck(components,needsBase=false){
  if(!Array.isArray(components)||!components.length)return false;
  const seen=new Set();
  for(const comp of components){
    if(!ok(comp,['__typename','formattedValue'])||!terms.includes(comp?.__typename)||seen.has(comp.__typename)||!Number.isFinite(amount(comp)))return false;
    seen.add(comp.__typename);
  }
  return !needsBase||terms.every(t=>seen.has(t));
}
function restrictionsPass(r,asOf){
  if(!ok(r,[...restrictionKeys])||!Array.isArray(r.restrictionTypes)||!componentCheck(r.priceComponents))return false;
  // Do not ignore a marker whose semantics are absent from this parser.
  const allowed=new Set(['TIME','TIME_BASED','DURATION','DURATION_BASED','DATE','DATE_BASED','WEEKDAY','WEEK_DAY','TIME_OF_DAY','TIME_OF_WEEK','DAY_OF_WEEK']);
  if(r.restrictionTypes.some(x=>!allowed.has(x)))return false;
  const tr=r.timeRestrictions,dr=r.durationRestrictions,dt=r.dateRestrictions,wd=r.weekdayRestrictions;
  if(tr!=null&&(!ok(tr,['startTime','endTime'])||![tr.startTime,tr.endTime].every(x=>time.test(x))||tr.startTime===tr.endTime))return false;
  if(dr!=null&&(!ok(dr,['minDurationSeconds','maxDurationSeconds'])||
    ![dr.minDurationSeconds,dr.maxDurationSeconds].every(x=>x==null||(Number.isInteger(Number(x))&&Number(x)>=0))||
    (dr.minDurationSeconds!=null&&dr.maxDurationSeconds!=null&&Number(dr.minDurationSeconds)>=Number(dr.maxDurationSeconds))))return false;
  // A past start with no end stays applicable throughout the rehearsal.
  // Hold finite or future validity rather than flattening the date regime.
  if(!ok(dt,['startDate','endDate'])||dt?.endDate||
    (dt?.startDate&&(!day.test(dt.startDate)||dt.startDate > asOf)))return false;
  if(wd!=null&&(!ok(wd,['daysOfWeek'])||!Array.isArray(wd.daysOfWeek)||!wd.daysOfWeek.length||
    new Set(wd.daysOfWeek).size!==wd.daysOfWeek.length||wd.daysOfWeek.some(x=>!days.has(x))))return false;
  if(r.restrictionTypes.some(x=>/^(TIME|TIME_BASED|TIME_OF_DAY)$/.test(x))&&!tr)return false;
  if(r.restrictionTypes.some(x=>/^(DURATION|DURATION_BASED)$/.test(x))&&!dr)return false;
  if(r.restrictionTypes.some(x=>/^(WEEKDAY|WEEK_DAY|DAY_OF_WEEK|TIME_OF_WEEK)$/.test(x))&&!wd)return false;
  if(r.restrictionTypes.some(x=>/^(DATE|DATE_BASED)$/.test(x))&&!dt?.startDate)return false;
  return true;
}
export function qualifyGrid(x,{compiler,now}){
  const c=x.connector, d=c?.complexPricingDetail;
  const seenAt=observationTime(x.source?.observedAt);
  if(!Number.isFinite(seenAt)||!(now>=seenAt&&now-seenAt<=7*86400000))return bad('freshness_unproved');
  const status=x.source.status;
  if(['OUTOFORDER','INOPERATIVE','OFFLINE','OUT_OF_ORDER','OUT_OF_SERVICE','REMOVED'].includes(status))
    return bad('explicit_non_operational');
  if(!['AVAILABLE','CHARGING','UNKNOWN'].includes(status))return bad('unrecognized_status');
  if(c.isChargingFree!==false)return bad('free_flag_or_contradiction_unproved');
  if(!d||d.currency!=='EUR'||!ok(d,['currency','restrictions'])||!Array.isArray(d.restrictions)||!d.restrictions.length)
    return bad('explicit_eur_complete_grid_required');
  if(!componentCheck(c.priceComponents,true))return bad('missing_or_ambiguous_grid_component');
  if(amount(c.priceComponents.find(a=>a.__typename==='ConsumptionRate'))<=0)return bad('positive_energy_required');
  const frenchDay=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Paris',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(now));
  if(d.restrictions.some(r=>!restrictionsPass(r,frenchDay)))return bad('restriction_or_fee_semantics_unproved');
  const compiled=compiler(c);
  if(!compiled.ok)return bad(compiled.reason);
  const rules=compiled.pricing.rules;
  if(!rules.length||rules.some(r=>r.currency!=='EUR'||r.billing!=='kwh'||!Number.isFinite(r.pricePerKwh)||r.pricePerKwh<=0))
    return bad('incomplete_compiled_rules');
  const prior=x.previousOffers??[];
  if(prior.length!==0&&(prior.length!==1||prior[0].provider!=='Electroverse'||prior[0].subscriptionId||
    prior[0].verifiedScope!=='exact_evse'||prior[0].countries?.length!==1||prior[0].countries[0]!=='FR'||
    prior[0].evseIds?.length!==1||scope(prior[0].evseIds[0])!==x.id))
    return bad('existing_tariff_scope_or_subscription_ambiguous');
  return {ok:true,activeStatus:status!=='UNKNOWN',offer:{id:'local-preview:'+x.id,provider:'Electroverse',
    countries:['FR'],verifiedScope:'exact_evse',currency:'EUR',evseIds:[x.point.id],
    pricing:compiled.pricing,metadata:{previewOnly:true,publication:false,timeZone:'Europe/Paris',
      checkedAt:x.source.observedAt,sourceStatus:status}}};
}

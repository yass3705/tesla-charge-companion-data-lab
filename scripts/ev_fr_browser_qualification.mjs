import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { chromium } from 'playwright';

const url='https://yass3705.github.io/tesla-charge-companion-production/v9-production-shell/';
const repo='https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/';
const rev='32bbd308dc0fc4097596ea24a33097bbe0932fa1';
const folder=resolve(process.env.TCC_REVIEW_DIR||'candidate-browser-review');
const spots=JSON.parse(readFileSync(folder+'/spots.json'));
assert(spots.length&&spots.every(x=>Number.isFinite(x.lat)&&Number.isFinite(x.lon)));
const focus=spots[0], wanted=spots.filter(p=>p.station===focus.station);
const locs=[{country:'FR',lat:focus.lat,lon:focus.lon,radius:'1'},
 {country:'CH',lat:47.3769,lon:8.5417,radius:'5'}];
const ev=async page=>page.evaluate(()=>{
 const value=window.__TCC_V9_SHELL__;
 return {snapshot:window.__TCC_V9_SHELL_CONFIG__?.snapshotId,ready:!!value?.ready,error:value?.error};
});
const browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});

async function visit(width,height,touch,candidate){
 const context=await browser.newContext({viewport:{width,height},hasTouch:touch,serviceWorkers:'block'});
 const hits=[];
 try{
  const page=await context.newPage();
  await page.route('https://router.project-osrm.org/**',r=>r.abort());
  await page.route('https://nominatim.openstreetmap.org/**',r=>r.abort());
  await page.route(repo+'**',async r=>{
    const p=new URL(r.request().url()).pathname;
    const prefix='/yass3705/tesla-charge-companion-production/';
    const root=prefix+rev+'/';
    const headers={'access-control-allow-origin':'*'};
    const replace=(path,contentType)=>{if(candidate)hits.push(p);return r.fulfill({body:readFileSync(path),contentType,headers});};
    if(p===prefix+'v9-public-data/current.json')return replace(folder+(candidate?'/current.json':'/baseline-current.json'),'application/json');
    if(!candidate)return r.fallback();
    if(p===root+'data-manifest.json')return replace(folder+'/outer.json','application/json');
    const overlay=root+'snapshot-inputs/FR/platforms/electroverse/';
    if(p===overlay+'manifest.json')return replace(folder+'/inner.json','application/json');
    if(p.startsWith(overlay)){
      const filename=p.slice(overlay.length);
      if(/^t_\d+_-?\d+\.json\.gz$/.test(filename)&&existsSync(folder+'/tiles/'+filename))
        return replace(folder+'/tiles/'+filename,'application/octet-stream');
    }
    return r.fallback();
  });
  await page.addInitScript(rows=>{ for(const r of rows)sessionStorage.setItem('tcc-v9-country:'+r.lat.toFixed(3)+','+r.lon.toFixed(3),r.country); },locs);
  const response=await page.goto(url,{waitUntil:'domcontentloaded',timeout:45_000});
  assert.equal(response.status(),200);
  await page.waitForFunction(()=>window.__TCC_V9_SHELL__?.ready||window.__TCC_V9_SHELL__?.error,null,{timeout:100_000});
  const boot=await ev(page);
  assert(boot.ready&&!boot.error&&boot.snapshot==='2026-12-19-r50483344124','unexpected published shell');
  await page.evaluate(()=>{document.querySelector('nav button[data-tab="compare"]')?.click();document.getElementById('compare')?.classList.add('active');
    document.querySelectorAll('details.v9-filter-group').forEach(group=>group.open=true);});
  const results=[];
  for(const loc of locs){
   await page.locator('#simOrigin').fill(String(loc.lat)+', '+String(loc.lon));
   await page.locator('#simMaxDistance').fill(loc.radius);
   await page.locator('#simNow').fill('20');
   await page.locator('#simTarget').fill('80');
   const observed=await page.evaluate(async({country,wanted})=>{
     const area=await window.compare();
     const stations=(area?.stations||[]).filter(s=>s.countryCode===country);
     const idToExample=new Map(wanted.map(x=>[x.previewId,x]));
     const previews=[],control=[];
     for(const s of stations){
       const best=area.sessionEvaluations?.[s.id]?.best;
       if(best?.result?.complete)control.push([s.id,best.offerId,best.total]);
       for(const offer of s.offers??[]){
        const exact=idToExample.get(offer.id);
        if(!exact)continue;
        const result=window.TCCV9PricingEngine.evaluateOffer(offer,{startAt:'2026-12-21T10:00:00Z',energyKwh:20,
          durationMinutes:35,chargingMinutes:35,postChargeMinutes:0,timeZone:'Europe/Paris'});
        previews.push({id:offer.id,pdc:offer.evseIds?.[0],sameChannel:offer.provider==='Electroverse',
          location:s.id,total:result.totalEur,valid:result.complete,expected:exact.simulationEur});
       }
     }
     return {country:area?.query?.countryCode,stations:stations.length,control:control.sort(),previews,
       cards:document.querySelectorAll('#results .v9-result-card').length,
       overflow:document.documentElement.scrollWidth>innerWidth};
   },{country:loc.country,wanted});
   assert.equal(observed.country,loc.country);
   assert(observed.stations>0&&observed.cards>0&&!observed.overflow);
   results.push(observed);
  }
  assert(candidate?hits.some(x=>x.endsWith('/current.json'))&&hits.some(x=>x.endsWith('/data-manifest.json'))&&
    hits.some(x=>x.endsWith('/electroverse/manifest.json'))&&hits.some(x=>x.endsWith('.json.gz')):hits.length===0);
  return {results,hitCount:hits.length};
 }finally{await context.close();}
}
try{
 const results=[];
 for(const [w,h,touch] of [[1280,900,false],[390,844,true]]){
   const before=await visit(w,h,touch,false),after=await visit(w,h,touch,true);
   const [baselineFrance,baseControl]=before.results,[candidateFrance,candidateControl]=after.results;
   assert.equal(baselineFrance.previews.length,0);
   assert(candidateFrance.previews.length>0,'candidate not consumed by TCC browser pipeline');
   assert(candidateFrance.previews.every(x=>x.sameChannel&&x.valid&&Math.abs(x.total-x.expected)<1e-6));
   assert.deepEqual(candidateControl,baseControl,'Suisse unaffected control');
   results.push({viewport:w,baselineFranceCards:baselineFrance.cards,candidateFranceCards:candidateFrance.cards,
     renderPriceCandidates:candidateFrance.previews.length,sample:candidateFrance.previews[0],readOverrides:after.hitCount,
     untouchedControlCountry:candidateControl.country,controlStationCount:candidateControl.stations});
 }
 console.log(JSON.stringify({scope:'client-side ephemeral browser route only',checks:results,
  publication:false,productionWrite:false,g5VetoPreserved:true},null,2));
}finally{await browser.close();}

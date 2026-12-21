import assert from 'node:assert/strict';
import {readFileSync,existsSync} from 'node:fs';
import {chromium} from 'playwright';
import {resolve} from 'node:path';
const [baseDir,candidateDir,report]=process.argv.slice(2);
const data=JSON.parse(readFileSync(report));
assert.equal(data.replacements,2);
assert.equal(data.baselineCount,data.afterCount);
const site='https://yass3705.github.io/tesla-charge-companion-production/v9-production-shell/';
const remote='https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/';
const p=JSON.parse(readFileSync(baseDir+'/current.json'));
const c=JSON.parse(readFileSync(candidateDir+'/current.json'));
const nativePrices=new Map(data.samples.map(s=>[s.offerId,s.expected]));
const focus=data.samples[0];
const browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});
try{
 for(const width of [1280,390]){
 const out=[];
 for(const staged of [false,true]){
   const context=await browser.newContext({viewport:{width,height:900},hasTouch:width<500,serviceWorkers:'block'});
   try{
   const page=await context.newPage();
   await page.route('https://router.project-osrm.org/**',r=>r.abort());
   await page.route('https://nominatim.openstreetmap.org/**',r=>r.abort());
   await page.route(remote+'**',async r=>{
     const x=r.request().url().slice(remote.length),prefix=c.revision+'/';
     const pick=((x.startsWith(prefix)&&staged)?x.slice(prefix.length):'');
     const pointer=x==='v9-public-data/current.json';
     if(pointer||pick){
       const file=pointer?resolve(staged?candidateDir:baseDir,'current.json'):resolve(candidateDir,pick);
       if((pointer||file.startsWith(resolve(candidateDir)+'/'))&&existsSync(file))
          return r.fulfill({body:readFileSync(file),contentType:file.endsWith('.gz')?'application/octet-stream':'application/json',headers:{'access-control-allow-origin':'*'}});
       if(pick)return r.continue({url:remote+p.revision+'/'+pick});
     }
     return r.fallback();
   });
   await page.addInitScript(rows=>{for(const x of rows)sessionStorage.setItem('tcc-v9-country:'+x.lat.toFixed(3)+','+x.lon.toFixed(3),x.country);},
    [{lat:focus.lat,lon:focus.lon,country:'FR'},{lat:47.3769,lon:8.5417,country:'CH'}]);
   assert.equal((await page.goto(site,{waitUntil:'domcontentloaded',timeout:45000})).status(),200);
   await page.waitForFunction(()=>window.__TCC_V9_SHELL__?.ready||window.__TCC_V9_SHELL__?.error,null,{timeout:100000});
   assert(await page.evaluate(()=>window.__TCC_V9_SHELL__?.ready&&!window.__TCC_V9_SHELL__?.error));
   await page.evaluate(()=>{document.querySelector('nav button[data-tab="compare"]')?.click();document.getElementById('compare')?.classList.add('active');document.querySelectorAll('details.v9-filter-group').forEach(g=>g.open=true);});
   const combined=[];
   for(const [country,lat,lon,rad] of [['FR',focus.lat,focus.lon,'2'],['CH',47.3769,8.5417,'5']]){
     await page.locator('#simOrigin').fill(lat+', '+lon);await page.locator('#simMaxDistance').fill(rad);
     await page.locator('#simNow').fill('20');await page.locator('#simTarget').fill('80');
     combined.push(await page.evaluate(async({country,samples})=>{
        const area=await window.compare();const prices={}, control=[];
        for(const s of area.stations.filter(s=>s.countryCode===country)){
          const best=area.sessionEvaluations?.[s.id]?.best;if(best?.result?.complete)control.push([s.id,best.offerId,best.total]);
          for(const o of s.offers??[])if(samples.includes(o.id)){
            const x=window.TCCV9PricingEngine.evaluateOffer(o,{startAt:'2026-12-21T10:00:00Z',energyKwh:20,
                durationMinutes:35,chargingMinutes:35,postChargeMinutes:0,timeZone:'Europe/Paris'});
            if(x.complete&&o.provider==='Electroverse')prices[o.id]=x.totalEur;
          }
        }
        return {country:area.query.countryCode,prices,control:control.sort()};
     },{country,samples:[...nativePrices.keys()]}));
   }
   out.push(combined);
   }finally{await context.close();}
 }
 assert.equal(out[0][0].country,'FR');assert.equal(out[1][0].country,'FR');
 assert.equal(out[0][1].country,'CH');assert.deepEqual(out[0][1],out[1][1]);
 for(const [id,after] of nativePrices){
   assert.equal(out[0][0].prices[id],15.8);
   assert.equal(out[1][0].prices[id],after);
 }
 console.log(JSON.stringify({width,before:out[0][0].prices,after:out[1][0].prices,swissControl:out[1][1].control.length,publication:false}));
 }
}finally{await browser.close();}

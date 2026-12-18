import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import zlib from 'node:zlib';
const file='data/snapshot-inputs/FR/irve-source-review.json.gz';
const review=JSON.parse(zlib.gunzipSync(fs.readFileSync(file)));
const ids=Object.fromEntries(Object.entries(review.platforms).map(([k,v])=>[k,v.verifiedRenumberings.map(o=>o.offerId)]));
const browser=await chromium.launch({channel:'chrome',args:['--no-sandbox']});
const report=[];
try {
 for(const width of [1280,390]){
  const page=await browser.newPage({viewport:{width,height:900},hasTouch:width===390,serviceWorkers:'block'});
  let hits=0;
  await page.route('**/*',route=>{
    const u=new URL(route.request().url());
    if(u.hostname==='raw.githubusercontent.com'&&u.pathname.endsWith('/snapshot-inputs/FR/irve-source-review.json.gz')){
      hits++;
      return route.fulfill({path:file,contentType:'application/gzip',headers:{'access-control-allow-origin':'*'}});
    }
    if(u.hostname==='yass3705.github.io'&&u.pathname.endsWith('/assets/v9/session-engine.js'))
      return route.fulfill({path:'production/runtime-overrides/assets/v9/session-engine.js',contentType:'text/javascript'});
    return ['yass3705.github.io','raw.githubusercontent.com','cdn.jsdelivr.net','unpkg.com'].includes(u.hostname)?route.continue():route.abort();
  });
  await page.addInitScript(()=>sessionStorage.setItem('tcc-v9-country:49.726,0.366','FR'));
  await page.goto('https://yass3705.github.io/tesla-charge-companion-production/v9-production-shell/',{waitUntil:'domcontentloaded'});
  await page.waitForFunction(()=>window.__TCC_V9_SHELL__?.ready,null,{timeout:90000});
  await page.locator('nav button[data-tab="compare"]').click();
  await page.evaluate(()=>{
    document.querySelectorAll('details.v9-filter-group').forEach(g=>g.open=true);
    const run=window.compare;
    window.compare=async(...args)=>window.resultArea=await run(...args);
  });
  for(const [k,v] of Object.entries({simOrigin:'49.726, 0.366',simMaxDistance:'5',simNow:'20',simTarget:'80'}))
    await page.locator('#'+k).fill(v);
  await page.getByRole('button',{name:'Simuler',exact:true}).click();
  await page.waitForFunction(()=>window.resultArea?.stations,null,{timeout:90000});
  const proof=await page.evaluate(ids=>{
    const a=window.resultArea;
    const offers=a.stations.flatMap(s=>s.offers||[]);
    const quotes=a.stations.flatMap(s=>{const e=a.sessionEvaluations?.[s.id];return [e?.best,...(e?.alternatives||[])].filter(q=>q?.result?.complete)});
    return {cards:document.querySelectorAll('#results .v9-result-card').length,ranking:document.querySelector('#simRanking').value,
      channels:Object.fromEntries(Object.entries(ids).map(([k,list])=>[k,{loaded:list.filter(id=>offers.some(o=>o.id===id)).length,priced:list.filter(id=>quotes.some(q=>q.offerId===id)).length}])),
      direct:quotes.filter(q=>q.kind==='direct').length,lidl:quotes.filter(q=>/lidl/i.test(q.provider+' '+q.offerId)).length};
  },ids);
  console.log('BROWSER',JSON.stringify({width,hits,...proof}));
  report.push({width,hits,...proof});
  assert.ok(hits&&proof.cards&&proof.ranking==='costPerKm');
  for(const c of Object.values(proof.channels))assert.equal(c.loaded,26);
  await page.close();
 }
 fs.writeFileSync('report/browser.json',JSON.stringify(report,null,2));
} finally {await browser.close()}

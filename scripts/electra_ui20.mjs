import {chromium} from 'playwright';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const site='https://yass3705.github.io/tesla-charge-companion-production/',raw='https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/';
const read=p=>JSON.parse(fs.readFileSync(p)),ptr=read('live/current.json'),points=read('witness.json');
const browser=await chromium.launch({channel:'chrome',args:['--no-sandbox']});
try{
 const page=await browser.newPage({serviceWorkers:'block'});
 const seen=new Set();
 await page.route('**/*',r=>{
 const u=r.request().url().split('?')[0];
 if(u.startsWith(site)||u===raw+'v9-public-data/current.json'||u.startsWith(raw+ptr.revision+'/'))return r.continue();
 return r.abort();
 });
 page.on('response',r=>{if(r.ok())seen.add(r.url().split('?')[0]);});
 await page.addInitScript(points=>{for(const [,a,b] of points)sessionStorage.setItem('tcc-v9-country:'+a.toFixed(3)+','+b.toFixed(3),'FR')},points);
 await page.goto(site+'v9-production-shell/',{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>window.__TCC_V9_SHELL__?.ready);
 await page.locator('nav button[data-tab="compare"]').click();
 await page.evaluate(()=>{const run=window.compare;window.compare=async(...args)=>window.resultArea=await run(...args)});
 let proof=[];
 for(const width of [1366,390]){
 await page.setViewportSize({width,height:900});
 for(const [tag,lat,lon,ids] of points){
 await page.evaluate(()=>{window.resultArea=null;document.querySelectorAll('details.v9-filter-group').forEach(d=>d.open=true)});
 for(const [k,v] of Object.entries({simOrigin:lat+', '+lon,simMaxDistance:'1',simNow:'20',simTarget:'80'}))await page.locator('#'+k).fill(v);
 await page.getByRole('button',{name:'Simuler',exact:true}).click();
 await page.waitForFunction(()=>window.resultArea?.stations,null,{timeout:60000});
 const stats=await page.evaluate(ids=>{
 for(let i=0;i<10&&document.querySelector('#results .v9-more-stations');i++)document.querySelector('#results .v9-more-stations').click();
 const rows=[...document.querySelectorAll('#results .v9-pdc-detail')].filter(d=>ids.includes(d.querySelector('summary b').textContent.trim()));
 if(new Set(rows.map(d=>d.querySelector("summary b").textContent.trim())).size!==rows.length)throw Error("Duplicate witness PDC");
 return [rows.length,...['Electra','Electroverse','Direct'].map(l=>rows.filter(d=>Number(d.querySelector('[data-v9-lane-label="'+l+'"]')?.dataset.v9EffectiveTotal)>0).length)];
 },ids);
 console.log('UI',width,tag,...stats);
 if(tag==="LECLERC")assert.deepEqual(stats.slice(0,3),[26,26,26]);
 if(tag==="CARREFOUR")assert.deepEqual(stats.slice(0,3),[8,0,8]);
 if(tag==="BUMP")assert.deepEqual(stats.slice(0,2),[2,0]);
 proof.push([width,tag,...stats]);
 }
 }
 assert(seen.has(raw+ptr.revision+'/data-manifest.json'));
 assert([...seen].some(x=>x.includes('/platforms/electra/t_')));
 fs.writeFileSync('ui20.json',JSON.stringify(proof));
}finally{await browser.close()}

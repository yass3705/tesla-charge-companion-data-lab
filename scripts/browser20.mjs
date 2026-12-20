import {chromium} from 'playwright';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const site='https://yass3705.github.io/tesla-charge-companion-production/',raw='https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/';
const hash=b=>createHash('sha256').update(b).digest('hex'),read=p=>fs.readFileSync(p),json=p=>JSON.parse(read(p));
const sites=json('sites.json'),all=sites.flatMap(x=>x[2]),browser=await chromium.launch({channel:'chrome',args:['--no-sandbox']});
try{
for(const mode of ['live','candidate']){
 const ptr=json('live/current.json'),m=json('live/data-manifest.json'),files=new Map();
 for(const [k,h] of Object.entries(m.files)){
 if(!k.startsWith('snapshot-inputs/FR/platforms/electroverse/'))continue;
 const b=read(mode+'/'+k);files.set(k,b);m.files[k]=hash(b);
 }
 const body=mode==='live'?read('live/data-manifest.json'):Buffer.from(JSON.stringify(m));
 ptr.manifestSha256=hash(body);
 const page=await browser.newPage({serviceWorkers:'block',viewport:{width:1366,height:900}});
 await page.route('**/*',async r=>{
 const u=r.request().url().split('?')[0];
 if(u.startsWith(site))return r.continue();
 if(!u.startsWith(raw))return r.abort();
 const key=u.slice(raw.length).split('/').slice(1).join('/');
 const b=key==='current.json'?Buffer.from(JSON.stringify(ptr)):key==='data-manifest.json'?body:files.get(key)|| (m.files[key]?read('live/'+key):null);
 if(!b)return r.abort();
 if(m.files[key])assert.equal(hash(b),m.files[key]);
 return r.fulfill({body:b,headers:{'access-control-allow-origin':'*','content-type':key.endsWith('.gz')?'application/octet-stream':'application/json'}});
 });
 page.on('pageerror',e=>console.log('PAGE',e.message.slice(0,100)));
 await page.addInitScript(s=>{for(const [a,b] of s)sessionStorage.setItem('tcc-v9-country:'+a.toFixed(3)+','+b.toFixed(3),'FR')},sites);
 await page.goto(site+'v9-production-shell/',{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>window.__TCC_V9_SHELL__?.ready);
 await page.locator('nav button[data-tab="compare"]').click();
 await page.evaluate(()=>{const run=window.compare;window.compare=async(...args)=>window.resultArea=await run(...args)});
 for(const [lat,lon,ids] of sites.slice(0,2)){
 await page.evaluate(()=>{window.resultArea=null;document.querySelectorAll('details.v9-filter-group').forEach(d=>d.open=true)});
 for(const [k,v] of Object.entries({simOrigin:lat+', '+lon,simMaxDistance:'2',simNow:'20',simTarget:'80'}))await page.locator('#'+k).fill(v);
 await page.getByRole('button',{name:'Simuler',exact:true}).click();
 await page.waitForFunction(()=>window.resultArea?.stations,null,{timeout:60000});
 console.log('UI',mode,ids.length,await page.evaluate(all=>{
 const rows=[...document.querySelectorAll('#results .v9-pdc-detail')],out=rows.filter(d=>all.includes(d.querySelector('summary b').textContent.trim()));
 return [resultArea.stations.length,rows.length,out.length,out.map(d=>d.querySelector('[data-v9-lane-label="Electroverse"]')?.dataset.v9EffectiveTotal).slice(0,10)];
 },all));
 }
 await page.close();
}
}finally{await browser.close()}

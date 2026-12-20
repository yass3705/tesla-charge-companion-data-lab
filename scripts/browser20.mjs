import {chromium} from 'playwright';
import {gunzipSync,gzipSync} from 'node:zlib';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const site='https://yass3705.github.io/tesla-charge-companion-production/',raw='https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/';
const hash=b=>createHash('sha256').update(b).digest('hex'),read=p=>fs.readFileSync(p),json=p=>JSON.parse(read(p));
const sites=json('sites.json'),all=sites.flatMap(x=>x[2]),browser=await chromium.launch({channel:'chrome',args:['--no-sandbox']});
try{
const allowed=json('allow.json'), targets=sites.filter(x=>x[2].some(k=>allowed.includes(k)));
console.log('TARGETS',targets.length);
const result={};
const cities=[['GB',51.5072,-.1276],['NL',52.3676,4.9041],['BE',50.8503,4.3517],['DE',52.52,13.405],['ES',40.4168,-3.7038],['IT',41.9028,12.4964],['CH',47.3769,8.5417],['MA',33.5731,-7.5898]];
const checks={},hold=new Set(),actual=json('actual.json');
function assemble(){
 const src='priceonly/snapshot-inputs/FR/platforms/electroverse/',dst=src.replace('priceonly','qualified');
 const manifest=json(src+'manifest.json');
 fs.mkdirSync(dst,{recursive:true});
 let changed=0;
 for(const t of manifest.tiles){
 const next=JSON.parse(gunzipSync(read(src+t.file))),prev=JSON.parse(gunzipSync(read(src.replace('priceonly','live')+t.file)));
 let dirty=false;
 next.emspOffers=next.emspOffers.map((b,i)=>{
 const a=prev.emspOffers[i];assert.equal(a.id,b.id);
 if(hold.has(actual[b.id])||JSON.stringify(a)===JSON.stringify(b))return a;
 assert(allowed.includes(actual[b.id]));assert.deepEqual(a.evseIds,b.evseIds);
 changed++;dirty=true;return b;
 });
 const bytes=dirty?gzipSync(JSON.stringify(next)):read(src.replace('priceonly','live')+t.file);
 t.sha256=hash(bytes);fs.writeFileSync(dst+t.file,bytes);
 }
 fs.writeFileSync(dst+'manifest.json',JSON.stringify(manifest));
 console.log('GATE final',changed,hold.size);
 fs.writeFileSync('group-receipts/final.json',JSON.stringify({changed,withheld:allowed.filter(k=>hold.has(k)).length,manifest:hash(read(dst+'manifest.json')),base:json('live/current.json'),published:false}));
}
for(const width of [1366])for(const mode of (width===1366?['live','priceonly']:['live','qualified'])){
 const observed=checks[width+mode]={};
 const totals=result[width+mode]={};
 const ptr=json('live/current.json'),m=json('live/data-manifest.json'),files=new Map();
 for(const [k,h] of Object.entries(m.files)){
 if(!k.startsWith('snapshot-inputs/FR/platforms/electroverse/'))continue;
 const b=read(mode+'/'+k);files.set(k,b);m.files[k]=hash(b);
 }
 const body=mode==='live'?read('live/data-manifest.json'):Buffer.from(JSON.stringify(m));
 ptr.manifestSha256=hash(body);
 const page=await browser.newPage({serviceWorkers:'block',viewport:{width,height:900}});
 await page.route('**/*',async r=>{
 const u=r.request().url().split('?')[0];
 if(u.startsWith(site))return r.continue();
 if(!u.startsWith(raw))return r.abort();
 const key=u.slice(raw.length).split('/').slice(1).join('/');
 if(key!=='current.json'&&key!=='data-manifest.json'&&!files.has(key)){
 if(!u.startsWith(raw+ptr.revision+'/'))return r.abort();
 return r.continue();
 }
 const b=key==='current.json'?Buffer.from(JSON.stringify(ptr)):key==='data-manifest.json'?body:files.get(key)|| (m.files[key]?read('live/'+key):null);
 if(!b)return r.abort();
 if(m.files[key])assert.equal(hash(b),m.files[key]);
 return r.fulfill({body:b,headers:{'access-control-allow-origin':'*','content-type':key.endsWith('.gz')?'application/octet-stream':'application/json'}});
 });
 page.on('pageerror',e=>console.log('PAGE',e.message.slice(0,100)));
 await page.addInitScript(s=>{for(const [a,b] of s)sessionStorage.setItem('tcc-v9-country:'+a.toFixed(3)+','+b.toFixed(3),'FR')},sites);
 await page.addInitScript(s=>{for(const [c,a,b] of s)sessionStorage.setItem('tcc-v9-country:'+a.toFixed(3)+','+b.toFixed(3),c)},cities);
 await page.goto(site+'v9-production-shell/',{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>window.__TCC_V9_SHELL__?.ready);
 await page.locator('nav button[data-tab="compare"]').click();
 await page.evaluate(()=>{const run=window.compare;window.compare=async(...args)=>window.resultArea=await run(...args)});
 const controls=sites.filter(s=>!targets.includes(s)).slice(-2);
 for(const [lat,lon,ids,country] of [targets[5],targets[13],targets[22]]){
 await page.evaluate(()=>{window.resultArea=null;document.querySelectorAll('details.v9-filter-group').forEach(d=>d.open=true)});
 for(const [k,v] of Object.entries({simOrigin:lat+', '+lon,simMaxDistance:country?'5':'1',simNow:'20',simTarget:'80'}))await page.locator('#'+k).fill(v);
 await page.getByRole('button',{name:'Simuler',exact:true}).click();
 await page.waitForFunction(()=>window.resultArea?.stations,null,{timeout:60000});
 if(country){
 const stats=await page.evaluate(()=>[resultArea.query.countryCode,resultArea.stations.length,Object.values(resultArea.sessionEvaluations||{}).filter(e=>e.best).length]);
 assert.equal(stats[0],country);assert(stats[1]>0);
 observed[country]=stats;
 console.log('COUNTRY',width,mode,...stats);
 continue;
 }
 const rows=await page.evaluate(all=>{
 for(let i=0;i<10&&document.querySelector('#results .v9-more-stations');i++)document.querySelector('#results .v9-more-stations').click();
 const rows=[...document.querySelectorAll('#results .v9-pdc-detail')],out=rows.filter(d=>all.includes(d.querySelector('summary b').textContent.trim()));
 return out.map(d=>[d.querySelector('summary b').textContent.trim(),...['Electroverse','Direct','Electra'].map(l=>d.querySelector('[data-v9-lane-label="'+l+'"]')?.dataset.v9EffectiveTotal||null)]);
 },ids);
 console.log('REASONS',mode,JSON.stringify(await page.evaluate(ids=>[...document.querySelectorAll('#results .v9-pdc-detail')].filter(d=>ids.includes(d.querySelector('summary b').textContent.trim())).map(d=>{
 const r=d.querySelector('[data-v9-lane-label="Electroverse"]');
 return [r?.dataset.v9TariffState,r?.textContent.slice(0,170)];
 }),ids)));
 console.log('UI',width,mode,ids.length,rows.length,rows.filter(r=>r[1]).length);
 for(const [k,...t] of rows){assert(!totals[k]);totals[k]=t;}
 }
 await page.close();
 const displayed=Object.keys(totals).filter(k=>allowed.includes(k));
 console.log('SUMMARY',width,mode,displayed.length,displayed.filter(k=>totals[k][0]).length,Object.keys(totals).length);
 if(mode==='priceonly'){
 const old=result[width+'live'];
 for(const [,,keys] of targets){
 if(keys.some(k=>!old[k]||!totals[k]||(old[k][0]&&!totals[k][0])||(!allowed.includes(k)&&old[k][0]!==totals[k][0])||JSON.stringify(old[k].slice(1))!==JSON.stringify(totals[k].slice(1)))){
 keys.forEach(k=>hold.add(k));
 }}
 fs.writeFileSync("group-receipts/diagnostic.json",JSON.stringify({before:16,after:7}));
 assert.equal(Object.values(old).filter(t=>t[0]).length,16);assert.equal(Object.values(totals).filter(t=>t[0]).length,7);
 const lost=Object.keys(old).filter(k=>old[k][0]&&!totals[k][0]);
 console.log('LOSS',lost.length,lost.filter(k=>allowed.includes(k)).length,lost.filter(k=>!allowed.includes(k)).length);
 assert.equal(lost.filter(k=>allowed.includes(k)).length,8);
 break;
 }
 if(mode==='qualified'){
 assert.deepEqual(observed,checks[width+'live']);
 const old=result[width+'live'];
 assert.deepEqual(Object.keys(totals).sort(),Object.keys(old).sort());
 let gain=0,change=0;
 for(const [k,t] of Object.entries(totals)){
 assert.deepEqual(t.slice(1),old[k].slice(1));
 if(old[k][0])assert(t[0]);
 if(t[0]!==old[k][0]){assert(!hold.has(k)&&allowed.includes(k)&&Number(t[0])>0);old[k][0]?change++:gain++;}
 }
 console.log('DIFF',width,Object.keys(totals).length,gain,change,displayed.filter(k=>!hold.has(k)&&old[k][0]).length,displayed.filter(k=>!hold.has(k)&&totals[k][0]).length);
 assert.equal(displayed.length,allowed.length);assert(gain+change>0);
 }
}
}finally{await browser.close()}

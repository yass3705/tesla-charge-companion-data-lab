// Positions of the stations that TCC shows in one country, read by the engine of the site from its published data.
// usage: node ev_abroad_positions.cjs <runtime folder: assets + data> <CC> <out.json>
const fs=require('fs'),path=require('path'),{pathToFileURL}=require('url');
const [,,folder,country,out]=process.argv,root=path.resolve(folder),load=p=>require(path.join(root,'assets/v9',p));
const engine=load('data-engine.js'),base=load('browser-loaders.js'),extension=load('production-loader-extension.js');
const camel=x=>x.replace(/-./g,m=>m[1].toUpperCase());
const adapters=Object.fromEntries(fs.readdirSync(path.join(root,'assets/v9/adapters')).filter(f=>f.endsWith('.js')).map(f=>[camel(f.slice(0,-3)),load('adapters/'+f)]));
extension.install({baseLoaders:base,adapters});
const fetchImpl=async url=>{try{return new Response(fs.readFileSync(String(url).startsWith('file:')?new URL(String(url).split('?')[0]):path.resolve(root,String(url))),{status:200});}catch(e){return new Response(String(e),{status:404});}};
const registry=JSON.parse(fs.readFileSync(path.join(root,'data/v9/source-registry.json')));
registry.sources=registry.sources.filter(s=>s.id!=='tesla-global'&&(s.capabilities||[]).some(c=>c!=='tariff'));
(async()=>{
  const loaders=base.createRegistryLoaders({registry,basePath:pathToFileURL(root+path.sep).href.replace(/\/$/,''),adapters,fetchImpl});
  const area=await engine.createEngine({registry,loaders}).queryArea({countryCode:country,origin:{lat:48,lon:6},radiusKm:3500});
  if(area.diagnostics.errors.length)throw Error(JSON.stringify(area.diagnostics.errors).slice(0,500));
  const found=area.stations.map(s=>[Number(s.latitude),Number(s.longitude)]).filter(p=>p.every(v=>Number.isFinite(v)&&v!==0));
  fs.writeFileSync(out,JSON.stringify(found));console.log(country,found.length,'stations');
})().catch(e=>{console.error(e);process.exit(1);});

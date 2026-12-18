from pathlib import Path
p=Path('production/scripts/audit-fr-emsp.cjs')
s=p.read_text()
a=s.index('  for(const tile')
b=s.index('      offers.push',a)
s=s[:a]+"""  const registry=JSON.parse(fs.readFileSync(path.join(root,'runtime/data/v9/source-registry.json')));
  const id=channel==='electra'?'france-electra-platform':'france-electroverse-r8';
  const source=registry.sources.find(s=>s.id===id);
  const browser={...require('../runtime-owned/assets/v9/browser-loaders.js')};
  require('../runtime-overrides/assets/v9/production-loader-extension.js').install({baseLoaders:browser});
  const loader=browser.createRegistryLoaders({registry:{sources:[source]},adapters:{directOffers:adapter},
    basePath:path.resolve(root,'runtime'),fetchImpl:async file=>new Response(fs.readFileSync(file))})[id];
  const result=await loader({origin:{lat:0,lon:0},radiusKm:24000});
  if(!result.offerRules.length)throw Error('empty registry');
  {
    for(const rule of result.offerRules){
"""+s[b:]
p.with_name('registry.cjs').write_text('(async()=>{\n'+s+'\n})().catch(e=>{console.error(e);process.exitCode=1})')

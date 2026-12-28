// The Electra collector reads the whole European list every week and keeps France only. This adds nothing to what it
// asks: it writes to separate files the places of the other countries of TCC that are already in the pages read.
// usage: node scripts/electra_platform_abroad.mjs <collector.mjs>   (rewrites the checked-out collector, or changes nothing)
import fs from 'node:fs';
export const COUNTRIES=['BE','CH','DE','ES','GB','IT','LU','NL','PT'],FOLDER='/tmp/tcc-electra-abroad';
const accept="if(x?.country==='FR'&&compatible(x))locations.push(x);",census="console.error('TCC_ELECTRA_COVERAGE=",start='let duplicateIds=0;';
const store=`
// Places outside France, one JSON line each; every page is appended as its own gzip member.
const abroadFolder=process.env.TCC_ELECTRA_ABROAD||${JSON.stringify(FOLDER)},abroadCountries=new Set(${JSON.stringify(COUNTRIES)}),abroadCounts={};
let abroadLines={};
fss.rmSync(abroadFolder,{recursive:true,force:true});fss.mkdirSync(abroadFolder,{recursive:true});
function keepAbroad(x){
  const country=x?.country==='UK'?'GB':String(x?.country??'');
  abroadCounts[country]=(abroadCounts[country]||0)+1;
  if(abroadCountries.has(country))(abroadLines[country]??=[]).push(JSON.stringify(x));
}
function flushAbroad(){
  for(const [country,lines] of Object.entries(abroadLines))fss.appendFileSync(path.join(abroadFolder,country+'.ndjson.gz'),zlib.gzipSync(lines.join('\\n')+'\\n',{level:6}));
  abroadLines={};
}
function finishAbroad(coverage){
  const files=Object.fromEntries(fss.readdirSync(abroadFolder).filter(n=>n.endsWith('.gz')).sort().map(n=>[n,sha(fss.readFileSync(path.join(abroadFolder,n)))]));
  fss.writeFileSync(path.join(abroadFolder,'manifest.json'),JSON.stringify({schemaVersion:1,dataset:'electra-platform-abroad',generatedAt:new Date().toISOString(),querySha256:sha(Q),coverage,duplicatedIds:[...duplicated].sort(),counts:abroadCounts,files})+'\\n');
}
`;
export function widen(source){
  const once=(text,from,to)=>{if(text.split(from).length!==2)throw Error('collector changed: '+from.slice(0,40));return text.replace(from,()=>to);};
  let out=once(source,start,start+store);
  out=once(out,accept,accept+"\n    else if(x?.country!=='FR')keepAbroad(x);");
  out=once(out,"  writeCheckpoint('in_progress');\n}\nacceptPage(first.data,0);","  flushAbroad();writeCheckpoint('in_progress');\n}\nacceptPage(first.data,0);");
  return once(out,census,"finishAbroad({initialTotal,minObserved,maxObserved,terminalTotal:total??null,uniqueLocations:ids.size,duplicates:duplicateIds,pagesRead:offsetCounts.size,pagesExpected:totalPages});\n"+census);
}
if(process.argv[2]){
  const file=process.argv[2];fs.writeFileSync(file,widen(fs.readFileSync(file,'utf8')));console.log('Electra: the other countries are kept in '+FOLDER);
}

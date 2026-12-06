import fs from 'node:fs/promises';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { collect } from './ev_provider_inventory.mjs';

export const parentKey='9/255/170';
export const children=[0,1].flatMap(dx=>[0,1].map(dy=>({z:10,x:510+dx,y:340+dy,region:'metropolitan_france_corsica'})));

export function compare(parent, childTiles) {
  function ids(tile){
    if (!Array.isArray(tile?.ids) || tile.ids.some(x=>typeof x!=='string'||!/^\d+$/.test(x)) ||
      new Set(tile.ids).size!==tile.ids.length) throw Error('tile_identity_unverified');
    return tile.ids;
  }
  const p=new Set(ids(parent)), c=new Set(childTiles.flatMap(ids));
  return {parentIds:p.size,childUniqueIds:c.size,
    childCounts:childTiles.map(t=>t.ids.length),
    onlyInChildren:[...c].filter(id=>!p.has(id)).length,
    onlyInParent:[...p].filter(id=>!c.has(id)).length,
    anyChildAtPossibleCap:childTiles.some(t=>t.ids.length>=10000)};
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  const [, , parentPath, scratch, out]=process.argv;
  const parent=JSON.parse(await fs.readFile(parentPath,'utf8')).tiles[parentKey];
  if(parent?.z!==9||parent.x!==255||parent.y!==170||parent.ids?.length!==10000)
    throw Error('unexpected_parent');
  const run=await collect(scratch,children);
  const keys=children.map(t=>t.z+'/'+t.x+'/'+t.y);
  const sub=run.status==='tiles_verified'?JSON.parse(await fs.readFile(join(scratch,'inventory-v2.json'),'utf8')).tiles:null;
  const report={parentKey,requests:run.attempts,verified:run.verifiedTiles,halt:run.halt,
    resumeNotBeforeUtc:run.resumeNotBeforeUtc,comparison:sub?compare(parent,keys.map(k=>sub[k])):null,
    nationalCoverageValidated:false,publication:false};
  await fs.writeFile(join(out,'audit.json'),JSON.stringify(report)+'\n');
  if (sub) for (const k of keys) await fs.copyFile(join(scratch,'tiles',k.replaceAll('/','-')+'.json'),join(out,k.replaceAll('/','-')+'.json'));
  console.log(JSON.stringify(report));
  if(!sub)process.exitCode=2;
}

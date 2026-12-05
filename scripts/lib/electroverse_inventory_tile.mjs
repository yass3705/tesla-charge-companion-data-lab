// Decode the provider's map inventory without requiring an IRVE mapping.
const decoder = new TextDecoder();
function readVarint(b, start) {
  let value = 0, scale = 1;
  for (let p = start; p < b.length && p < start + 8; p++) {
    const byte = b[p];
    value += (byte & 127) * scale;
    if (!Number.isSafeInteger(value)) throw new Error('unsafe_mvt_number');
    if (byte < 128) return [value, p + 1];
    scale *= 128;
  }
  throw new Error('truncated_mvt_varint');
}
function fields(b) {
  const out = [];
  for (let p = 0; p < b.length;) {
    let code, v;
    [code, p] = readVarint(b, p);
    const id = Math.floor(code / 8), wire = code % 8;
    if (!id) throw new Error('invalid_mvt_field');
    if (wire === 0) {
      [v, p] = readVarint(b, p);
    } else {
      let size = wire === 1 ? 8 : wire === 5 ? 4 : -1;
      if (wire === 2) [size, p] = readVarint(b, p);
      if (size < 0 || p + size > b.length) throw new Error('invalid_mvt_wire_or_size');
      v = b.subarray(p, p + size);
      p += size;
    }
    out.push({id,wire,v});
  }
  return out;
}
const one = (f,id,wire) => f.find(x=>x.id===id&&x.wire===wire)?.v;
const many = (f,id,wire) => f.filter(x=>x.id===id&&x.wire===wire).map(x=>x.v);
const asText = b => typeof b === 'undefined' ? null : decoder.decode(b);
const zz = x => x % 2 ? -(x+1)/2 : x/2;
function packed(b) {
  const values=[];
  for(let p=0;p<b.length;){let v;[v,p]=readVarint(b,p);values.push(v);}
  return values;
}
function coordinates(f,t,extent) {
  if(one(f,3,0)!==1)return [null,null];
  const g=many(f,4,2).flatMap(packed);
  if(g.length!==3||g[0]!==9)return [null,null];
  const scale=2**t.z, x=t.x+zz(g[1])/extent, y=t.y+zz(g[2])/extent;
  const lon=x/scale*360-180;
  const lat=Math.atan(Math.sinh(Math.PI*(1-2*y/scale)))*180/Math.PI;
  if(!Number.isFinite(lat)||!Number.isFinite(lon)||Math.abs(lat)>90||Math.abs(lon)>180)return[null,null];
  return [Number(lat.toFixed(7)),Number(lon.toFixed(7))];
}
function propertyValue(encoded){
  const f=fields(encoded);
  const x=asText(one(f,1,2))??one(f,4,0)??one(f,5,0)??one(f,7,0);
  if(x!=null)return x;
  const i=one(f,6,0);return typeof i==='undefined'?null:zz(i);
}
export function decodeInventoryTile(bytes,tile){
  const points=new Map(),conflicts=new Set();
  for(const payload of many(fields(bytes),3,2)){
    const layer=fields(payload);
    if(asText(one(layer,1,2))!=='hits')continue;
    const extent=one(layer,5,0)??4096;
    if(!Number.isSafeInteger(extent)||extent<1)throw new Error('invalid_mvt_extent');
    const keys=many(layer,3,2).map(asText),encodedValues=many(layer,4,2),idIndex=keys.indexOf('_id');
    if(idIndex<0)continue;
    for(const payload of many(layer,2,2)){
      const f=fields(payload), tags=many(f,2,2).flatMap(packed);
      if(tags.length%2)throw new Error('invalid_mvt_tags');
      let id=null;
      for(let i=0;i<tags.length;i+=2){
        if(tags[i]!==idIndex)continue;
        if(!encodedValues[tags[i+1]])throw new Error('invalid_mvt_tag_value');
        const raw=propertyValue(encodedValues[tags[i+1]]);
        if(raw!==null&&String(raw).trim()!=='')id=String(raw);
        break;
      }
      if(id===null)continue;
      const pos=coordinates(f,tile,extent), prior=points.get(id);
      if(!prior||prior[0]===null&&!conflicts.has(id))points.set(id,pos);
      else if(pos[0]!==null&&(prior[0]!==pos[0]||prior[1]!==pos[1])){
        conflicts.add(id);points.set(id,[null,null]);
      }
    }
  }
  return {ids:[...points.keys()],pointFeatures:[...points.entries()].map(([id,p])=>[id,...p]),positionConflictCount:conflicts.size};
}

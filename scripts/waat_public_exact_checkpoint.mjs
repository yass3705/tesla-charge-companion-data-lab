// Exact local-only checkpoint for the historical WAAT public collector.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
export const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
export const digest=v=>sha(JSON.stringify(v));
function publicValue(v,depth=0){
  if(depth>40)return false;
  if(v===null||typeof v==='boolean')return true;
  if(typeof v==='number')return Number.isFinite(v);
  if(typeof v==='string')return v.length<=12000&&!/authorization\s*:|cookie\s*:|bearer\s+[A-Za-z0-9._-]{12,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\./i.test(v);
  if(Array.isArray(v))return v.every(x=>publicValue(x,depth+1));
  if(v&&typeof v==='object')return Object.entries(v).every(([k,x])=>! /^(authorization|cookie|set.cookie|api.key|access.token|refresh.token|client.secret|password|credential|headers)$/i.test(k)&&publicValue(x,depth+1));
  return false;
}
const fail=msg=>{throw new Error('WAAT checkpoint '+msg)};
export class Checkpoint{
  constructor(file,binding,expected,clock=()=>Date.now()/1000){
    this.file=file;this.clock=clock;
    this.state={schemaVersion:1,source:'FR:waat_monta_public',binding,notBefore:0,phases:{}};
    if(fs.existsSync(file)){
      if(fs.lstatSync(file).isSymbolicLink()||fs.statSync(file).size>100000000)fail('file invalid');
      const raw=fs.readFileSync(file);
      if(!expected||sha(raw)!==expected)fail('trusted digest mismatch');
      const s=JSON.parse(raw);
      if(!s||Object.keys(s).sort().join()!==Object.keys(this.state).sort().join()||s.schemaVersion!==1||s.source!==this.state.source||s.binding!==binding||!Number.isFinite(s.notBefore)||s.notBefore<0||!s.phases||Array.isArray(s.phases)||Object.keys(s.phases).some(k=>!['map','group'].includes(k)))fail('binding mismatch');
      this.state=s;
    }else if(expected)fail('expected file absent');
    if(clock()<this.state.notBefore)fail('cooldown');
  }
  save(){
    fs.mkdirSync(path.dirname(this.file),{recursive:true});
    const tmp=this.file+'.tmp-'+crypto.randomUUID();
    try{fs.writeFileSync(tmp,JSON.stringify(this.state),{mode:0o600,flag:'wx'});fs.renameSync(tmp,this.file);}
    finally{if(fs.existsSync(tmp))fs.unlinkSync(tmp);}
  }
  phase(name,plan,validate){
    if(new Set(plan).size!==plan.length)fail('duplicate units');
    const state=this.state.phases[name]??={plan:digest(plan),successes:{}};
    if(Object.keys(state).sort().join()!=='plan,successes'||state.plan!==digest(plan)||!state.successes||Array.isArray(state.successes))fail('plan mismatch');
    for(const [key,row] of Object.entries(state.successes)){
      if(!plan.includes(key)||!row||Object.keys(row).sort().join()!=='sha256,value'||row.sha256!==digest(row.value)||!validate(key,row.value)||!publicValue(row.value))fail('invalid unit');
    }
    return {
      get:key=>Object.hasOwn(state.successes,key)?state.successes[key].value:null,
      put:(key,value)=>{
        if(!plan.includes(key)||!validate(key,value)||!publicValue(value))fail('unit rejected');
        state.successes[key]={sha256:digest(value),value};this.save();
      }
    };
  }
  halt(delay){
    this.state.notBefore=this.clock()+Math.max(300,Number.isFinite(delay)&&delay>=0?Math.ceil(delay):300);
    this.save();
  }
}

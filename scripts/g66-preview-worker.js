'use strict';
let ready;
async function initialize(descriptor) {
  const base=new URL('./',self.location.href);
  async function bytes(name) {
    const response=await fetch(new URL(name,base));
    if(!response.ok)throw Error('Ressource de calcul indisponible');
    const raw=await response.arrayBuffer(),hash=await crypto.subtle.digest('SHA-256',raw);
    if(Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('')!==descriptor.files[name])throw Error('Empreinte de calcul invalide');
    return raw;
  }
  async function textGzip(name) {
    return new Response(new Blob([await bytes(name)]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
  }
  importScripts('pyodide.js','tariff-engine.js','runner.js');
  const py=await loadPyodide({indexURL:base.href});
  py.unpackArchive(await bytes('calculator.zip'),'zip',{extractDir:'/g66'});
  await py.runPythonAsync("import sys; sys.path.insert(0,'/g66'); exec(open('/g66/entry.py').read())");
  const [rates,bindings]=await Promise.all([textGzip('rates.bin'),textGzip('bindings.bin')]);
  py.globals.set('rate_text',rates);py.globals.set('binding_text',bindings);
  py.runPython("gate=initialize(rate_text,binding_text); del rate_text,binding_text");
  return py.globals.get('evaluate');
}
self.onmessage=async ({data})=>{
  try {
    ready??=initialize(data.descriptor);
    const evaluate=await ready;
    self.postMessage({id:data.id,answers:JSON.parse(evaluate(JSON.stringify(data.requests)))});
  } catch(error) { self.postMessage({id:data.id,error:String(error)}); }
};

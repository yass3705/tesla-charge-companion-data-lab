"""Export the audited calculation code and a minimal connector projection for an isolated preview."""
import argparse
import ast
import gzip
import hashlib
import json
import shutil
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNERS = ("replay_g6_fr_combined_windows_engine", "replay_g66b5b_clock_candidate", "replay_g66b5c_clock_candidate")


PYODIDE_SHA256 = {
    "pyodide-lock.json": "9c45b916001a750f4102fc287494f3eab215909c7535c626a20db80fd6333e2c",
    "pyodide.asm.js": "6b4c90de5b7172873f04f21884d0e9d2274e305fe32116558fe3e4fbe3618d51",
    "pyodide.asm.wasm": "a50dd1843f805a0b7c45b61037ee0d7b26dfe85efe0e18ef95a34ad24e401f5f",
    "pyodide.js": "b4cb23a53aba19c221659b9fb40a2f18281d685691dc06647fb0afd0681baf98",
    "python_stdlib.zip": "16611534726e5d8ac2bd8f926410b2dcb8d6f49aa24913463533b457a2115c16"
}


def runtime_modules():
    """Follow named Python dependencies; exclude collection, CLI and audit-only entry points."""
    needed = defaultdict(set)
    parsed = {}
    pending = [("scripts.g66b5e_dynamic_gate", "DynamicPlannerGate")]
    while pending:
        module, symbol = pending.pop()
        if symbol in needed[module]:
            continue
        if module not in parsed:
            path = ROOT / (module.replace(".", "/") + ".py")
            units = {}
            for node in ast.parse(path.read_text()).body:
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    units[node.name] = node
                elif isinstance(node, ast.Assign):
                    for target in node.targets:
                        for name in ast.walk(target):
                            if isinstance(name, ast.Name):
                                units[name.id] = node
                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    for alias in node.names:
                        single = type(node)(**{**{k:getattr(node,k) for k in node._fields},"names":[alias]})
                        units[alias.asname or alias.name] = single
            parsed[module] = units
        units = parsed[module]
        node = units[symbol]
        needed[module].add(symbol)
        if isinstance(node, ast.ImportFrom) and node.module.startswith("scripts."):
            pending.append((node.module,node.names[0].name))
        elif isinstance(node, ast.ImportFrom) and node.module == "scripts":
            alias = node.names[0]
            for key in needed[module].copy():
                for ref in ast.walk(units[key]):
                    if isinstance(ref, ast.Attribute) and isinstance(ref.value,ast.Name) and ref.value.id == symbol:
                        pending.append(("scripts."+alias.name,ref.attr))
        else:
            for ref in ast.walk(node):
                if isinstance(ref, ast.ImportFrom) and ref.module and ref.module.startswith("scripts."):
                    pending.extend((ref.module, imported.name) for imported in ref.names)
                if isinstance(ref,ast.Attribute) and isinstance(ref.value,ast.Name):
                    dep=units.get(ref.value.id)
                    if isinstance(dep,ast.ImportFrom) and dep.module=="scripts":
                        pending.append(("scripts."+dep.names[0].name,ref.attr))
            for name in ast.walk(node):
                if isinstance(name,ast.Name) and isinstance(name.ctx,ast.Load) and name.id in units:
                    pending.append((module,name.id))
    return {module: "\n\n".join(ast.unparse(node) for node in dict.fromkeys(
        node for key,node in parsed[module].items() if key in names))+"\n" for module,names in needed.items()}


def export(inputs, vendor, out):
    descriptor=json.loads((inputs/"descriptor.json").read_bytes())
    registry=json.loads((inputs/"registry.json").read_bytes())
    bindings=json.loads((inputs/"bindings.json").read_bytes())
    lineage=json.loads((inputs/"lineage.json").read_bytes())
    out.mkdir()
    def compressed(name,value):
        raw=json.dumps(value,ensure_ascii=False,separators=(",",":")).encode()
        (out/name).write_bytes(gzip.compress(raw,mtime=0))
    compressed("bindings.bin",bindings)
    from datetime import date
    from decimal import Decimal
    from scripts.evaluate_g6_fr_dynamic import prepare
    from scripts.g66b5a_planner_gate import congestion_evidence
    def encode(value):
        if isinstance(value,Decimal):return {"decimal":str(value)}
        if isinstance(value,date):return {"date":value.isoformat()}
        if isinstance(value,(set,frozenset)):return {"set":sorted(value)}
        if isinstance(value,tuple):return {"tuple":[encode(v) for v in value]}
        if isinstance(value,list):return [encode(v) for v in value]
        if isinstance(value,dict):return {"pairs":[[encode(k),encode(v)] for k,v in value.items()]}
        return value
    models={}
    for sig,r in registry.items():
        models[sig]=dict(family=r["family"], evidence=congestion_evidence(r["raw"]),
                         prepared=encode(prepare(r["raw"],r["family"],r["baseline"],sig)))
    compressed("rates.bin",models)
    engine=ROOT/"migration/v9/g6-candidate/pricing-engine.cjs"
    if hashlib.sha256(engine.read_bytes()).hexdigest()!=lineage["candidateSha256"]:
        raise ValueError("Pinned JS tariff engine changed")
    with zipfile.ZipFile(out/"calculator.zip","x",zipfile.ZIP_DEFLATED) as z:
        for module,src in runtime_modules().items():
            z.writestr(module.replace(".","/")+".py",src)
        z.writestr("scripts/__init__.py","")
        z.write(engine,"migration/v9/g6-candidate/pricing-engine.cjs")
        z.write("/usr/share/zoneinfo/Europe/Paris","tz/Europe/Paris")
        z.writestr("lineage.json",json.dumps(lineage))
        z.write(ROOT/"scripts/g66_browser_entry.py","entry.py")
    shutil.copyfile(engine,out/"tariff-engine.js")
    src="self.runG66Candidate = function(name, input) {\nlet output;\nconst process={argv:[null,null,'engine'],stdout:{write:s=>{output=s}}};\nconst require=k=>{if(k==='node:fs')return {readFileSync:()=>input};if(k==='engine')return self.TCCV9PricingEngine;throw Error('Unknown dependency')};\nswitch(name){\n"
    for name in RUNNERS:
        src+=f"case '{name}.cjs': {{\n"+(ROOT/"scripts"/(name+".cjs")).read_text()+"\nbreak;\n}\n"
    (out/"runner.js").write_text(src+"default: throw Error('Unknown tariff runner')} return output;};\n")
    if json.loads((vendor/"package.json").read_bytes())["version"]!="0.27.7":
        raise ValueError("Unexpected Python browser distribution")
    for name, expected in PYODIDE_SHA256.items():
        if hashlib.sha256((vendor/name).read_bytes()).hexdigest() != expected:
            raise ValueError("Browser runtime digest mismatch: "+name)
        shutil.copyfile(vendor/name,out/name)
    for license_file in vendor.glob("LICENSE*"):
        shutil.copyfile(license_file,out/license_file.name)
    shutil.copyfile(ROOT/"scripts/g66-preview-worker.js",out/"worker.js")
    descriptor["files"]={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir()}
    (out/"descriptor.json").write_text(json.dumps(descriptor,sort_keys=True))
    return descriptor


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("inputs","vendor","out"):
        p.add_argument("--"+name,type=Path,required=True)
    args=p.parse_args()
    print(json.dumps(export(args.inputs,args.vendor,args.out)))

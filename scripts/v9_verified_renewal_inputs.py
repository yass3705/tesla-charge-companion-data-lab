#!/usr/bin/env python3
"""Verify isolated complete source objects and run explicit-parent renewals."""
import hashlib,json,shutil,re
from pathlib import Path
from datetime import datetime,timezone
from v9_rebuild.orchestrator import artifact_digest,safe_relative,validated_dependency,run_batch
def require(ok,code):
    if not ok:raise ValueError(code)
def digest_file(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verified_state(bundle,spec):
    # This is integrity verification, not a generic replacement for module validators.
    # Consumers must call their own exact validator after this check.
    bundle=Path(bundle)
    require(not bundle.is_symlink() and not any(p.is_symlink() for p in bundle.rglob("*")),"unsafe_collection_path")
    m=json.loads((bundle/"manifest.json").read_bytes())
    require(m.get("schema_version")==1 and m.get("status")=="complete" and len(m.get("sources",[]))==1,"collection_manifest")
    r=m["sources"][0];sid=spec["id"]
    require(r.get("source")==sid and r.get("module")==spec["module"] and r.get("status")=="ok","collection_source")
    require(r.get("manifest_sha256")==spec["manifest_sha256"],"collection_registry")
    d=r.get("artifact_set_sha256")
    require(isinstance(d,str) and re.fullmatch(r"[a-f0-9]{64}",d),"collection_set_sha")
    expected=Path("objects")/sid.replace(":","_")/d/safe_relative(spec["output_file"])
    require(safe_relative(r["artifact"])==expected,"collection_object_path")
    f=bundle/expected;state=bundle/Path(*expected.parts[:3])
    require(f.is_file() and f.resolve().is_relative_to(bundle.resolve()) and digest_file(f)==r["sha256"],"collection_primary_sha")
    require(artifact_digest(state)==(d,r["files"]),"collection_set_integrity")
    return state
def seal(out,spec,stage,*,parent_sha):
    # Only called after the specific adapter validation. No supplier freshness claim.
    d,files=artifact_digest(stage);target=out/"objects"/spec["id"].replace(":","_")/d
    target.parent.mkdir(parents=True,exist_ok=True)
    require(not target.exists(),"collection_exists")
    stage.rename(target)
    relative=target.relative_to(out)/safe_relative(spec["output_file"])
    row={"source":spec["id"],"module":spec["module"],"status":"ok","manifest_sha256":spec["manifest_sha256"],
         "artifact":relative.as_posix(),"sha256":digest_file(out/relative),"artifact_set_sha256":d,"files":files}
    (out/"manifest.json").write_text(json.dumps({"schema_version":1,"created_at":datetime.now(timezone.utc).isoformat(),"status":"complete","sources":[row],"parentSetSha256":parent_sha},indent=2)+"\n")
    verified_state(out,spec)
    return row
def fixed_continuation(out,spec,module,parent,runner,*,parent_spec=None):
    require(not out.exists(),"new_generation_required")
    state=verified_state(parent,parent_spec or spec)
    pd,_=artifact_digest(state)
    out.mkdir(parents=True);stage=out/"staged"
    seeds={p:state/p for p in module.DATA}
    module.run(stage,seeds=seeds,runner=runner)
    report=module.validate_output(stage,seeds)
    require(artifact_digest(state)[0]==pd,"parent_modified")
    row=seal(out,spec,stage,parent_sha=pd)
    return row,report
def derived(out,child,parent_spec,parent,runner):
    require(not out.exists(),"new_generation_required")
    state=validated_dependency(parent,parent_spec["id"],parent_spec["module"])
    pd,files=artifact_digest(state)
    dep=out/"input_dependencies"/parent_spec["id"].replace(":","_")
    shutil.copytree(parent,dep)
    try:
        manifest=run_batch([child],out,workers=1,attempts=1,runner=runner)
        r=manifest["sources"][0]
        require(artifact_digest(state)==(pd,files),"parent_modified")
        if r["status"]=="ok":verified_state(out,child)
        return {"source":child["id"],"status":r["status"],"reason":r.get("reason"),"parentSetSha256":pd,"artifactSetSha256":r.get("artifact_set_sha256"),"freshTariffProof":False}
    finally:shutil.rmtree(dep)

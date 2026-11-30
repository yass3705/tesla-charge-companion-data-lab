#!/usr/bin/env python3
"""Independent, immutable status-cycle history; never gates tariff renewal."""
import shutil
from scripts.v9_electroverse_cycle import S,STATUS,validate_baseline,status_step,read,write
from scripts.v9_verified_renewal_inputs import require,verified_state
from v9_rebuild.orchestrator import artifact_digest
from v9_rebuild import electroverse_status as status
from v9_rebuild import electroverse_overlay as overlay

def status_proof(bundle):
    state=verified_state(bundle,S[STATUS])
    status.validate_complete(state,require_fresh_parts=False)
    m=read(bundle/"manifest.json")
    return {"artifactSetSha256":artifact_digest(state)[0],
            "parentSetSha256":m["parentSetSha256"],"fingerprint":status.cache_fingerprint(state)}

def describe(root):
    require(not root.is_symlink() and not any(p.is_symlink() for p in root.rglob("*")),"status_history_symlink")
    pending=None;complete=None
    if (root/"last-good").exists():complete=status_proof(root/"last-good")
    if (root/"pending").exists():
        _,parent,d=validate_baseline(root/"parent")
        p=root/"pending";state=p/"state";v=status.validate_partial(state);sd,files=artifact_digest(state)
        fp=status.cache_fingerprint(parent)
        require(read(p/"checkpoint.json")=={"parentSetSha256":d,"fingerprint":fp,"artifactSetSha256":sd,"files":files}
                and v["fingerprint"]==fp,"status_history_checkpoint")
        pending={"parentSetSha256":d,"fingerprint":fp,"artifactSetSha256":sd,
                 "verifiedLocations":v["verified_locations"],"partitions":len(v["partitions"])}
    else:require(not (root/"parent").exists(),"status_history_orphan_parent")
    return {"schemaVersion":1,"pending":pending,"lastGood":complete}

def validate(root):
    m=read(root/"status-history.json")
    require(m==describe(root),"status_history_manifest")
    expected={"status-history.json"}
    if m["pending"]:expected.update(("pending","parent"))
    if m["lastGood"]:expected.add("last-good")
    require({p.name for p in root.iterdir()}==expected,"status_history_entries")
    return m

def advance(out,baseline,*,previous=None,runner=None):
    """Continue the old pinned census even when current tariffs changed."""
    require(not out.exists(),"status_history_new")
    prior=validate(previous) if previous is not None else None
    parent=previous/"parent" if prior and prior["pending"] else baseline
    pending=previous/"pending" if prior and prior["pending"] else None
    out.mkdir(parents=True)
    args={} if runner is None else {"runner":runner}
    r=status_step(out/"attempt",parent,pending=pending,**args)
    keep=out/"history";keep.mkdir()
    if r["status"]=="checkpoint":
        shutil.copytree(parent,keep/"parent")
        shutil.copytree(out/"attempt/retained",keep/"pending")
        if prior and prior["lastGood"]:shutil.copytree(previous/"last-good",keep/"last-good")
    elif r["status"]=="complete":
        shutil.copytree(out/"attempt/collection",keep/"last-good")
        require(status_proof(keep/"last-good")["parentSetSha256"]==validate_baseline(parent)[2],"status_history_parent")
    else:raise ValueError("status_history_result")
    write(keep/"status-history.json",describe(keep))
    return validate(keep)

def optional_status(baseline,history):
    _,tariff,_=validate_baseline(baseline)
    if history is None:return None,{"selected":False,"reason":"optional_status_missing"}
    try:
        m=validate(history)
        if not m["lastGood"]:return None,{"selected":False,"reason":"optional_status_missing"}
        bundle=history/"last-good"
        state=verified_state(bundle,S[STATUS])
        selection=overlay.select_optional_status(tariff,state)
        return (bundle if selection["selected"] else None),selection
    except (OSError,ValueError,TypeError,KeyError,RuntimeError):
        return None,{"selected":False,"reason":"optional_status_bundle_invalid"}

#!/usr/bin/env python3
"""Retain one validated national or direct source with its reviewed timeout."""
import argparse,json,os,sys,tempfile
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from v9_rebuild.orchestrator import read_sources,run_source
P=json.loads((ROOT/"docs/v9-rebuild/evidence/renewal-20261128/global-national-direct.json").read_bytes())
RECIPES={x["source"]:x for x in P["recipes"]}
def run(source,out,runner=None,require_secrets=True):
    recipe=RECIPES[source];spec=next(x for x in read_sources() if x["id"]==source)
    if set(spec["secret_names"])!=set(recipe["secretNames"]):raise ValueError("credential_contract_drift")
    out=out.resolve()
    if out.exists() or out==ROOT or ROOT in out.parents:raise ValueError("isolated_new_directory_required")
    out.mkdir(parents=True)
    missing=[x for x in spec["secret_names"] if not os.environ.get(x,"").strip()] if require_secrets else []
    if missing:row={"source":source,"status":"failed","reason":"required_credential_unavailable","missingCredentialNames":missing,"attempts":0}
    else:
        try:row=run_source(spec,out,attempts=1,timeout_s=recipe["timeout"],**({"runner":runner} if runner else {}))
        except Exception as e:row={"source":source,"status":"failed","reason":"collector_exception","exceptionType":type(e).__name__,"attempts":1}
    m={"schema_version":1,"created_at":datetime.now(timezone.utc).isoformat(),"status":"complete" if row["status"]=="ok" else "partial_failure","sources":[row]}
    with tempfile.NamedTemporaryFile(mode="w",dir=out,delete=False) as f:
        json.dump(m,f,indent=2);f.write("\n");tmp=Path(f.name)
    tmp.replace(out/"manifest.json")
    return m
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",choices=RECIPES,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if os.environ.get("GITHUB_REF")!="refs/heads/main" or os.environ.get("GITHUB_EVENT_NAME")!="schedule":raise ValueError("scheduled_main_only")
    r=run(a.source,a.out);print(json.dumps(r));return 0 if r["status"]=="complete" else 1
if __name__=="__main__":raise SystemExit(main())

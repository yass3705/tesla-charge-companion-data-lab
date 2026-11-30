#!/usr/bin/env python3
"""Fresh two-country collection; retain exactly one tariff payload plus a separate proof."""
import argparse,gzip,json,os,shutil,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,sha
from scripts.v9_global_parent_chains import err
from scripts.v9_verified_renewal_inputs import require
from v9_rebuild import atlante_fr_it
from scripts.atlante.extract_atlante import validate_unified
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/rebuild/v9-20261020" and os.environ.get("GITHUB_EVENT_NAME")=="push","review_branch_only")
    require(not a.out.exists(),"new_atlante_generation");a.out.mkdir()
    proof={"status":"blocked","publication":False,"admitted":False,"source":"FR:atlante_fr_it","freshAcquisition":False}
    try:
        require(bool(os.environ.get("ATLANTE_API_SUBSCRIPTION_KEY")),"approved_runtime_bootstrap_required")
        report=atlante_fr_it.run_unified(a.out/"staged")
        f=a.out/"staged"/atlante_fr_it.UNIFIED_OUTPUT
        data=json.loads(gzip.decompress(f.read_bytes()));validate_unified(data)
        require(set(data["countries"])=={"FR","IT"} and all(q["inventoryStations"]>0 for q in report.values()),"atlante_country_scope")
        # No raw per-request data or country tariff files are retained for admission.
        dest=a.out/"payload";dest.mkdir();shutil.copy2(f,dest/f.name)
        proof.update(status="fresh_unified_payload_pass_cli_parity_pending",freshAcquisition=True,file=f.name,sha256=sha(f.read_bytes()),countries={k:{"stations":q["inventoryStations"],"connectors":q["connectorCount"],"pricedConnectors":q["pricedConnectors"],"unpricedConnectors":q["unpricedConnectors"]} for k,q in report.items()})
    except Exception as e:proof.update(**err(e))
    write(a.out/"proof.json",proof)
    print(json.dumps({k:v for k,v in proof.items() if k!="trace"}))
if __name__=="__main__":main()

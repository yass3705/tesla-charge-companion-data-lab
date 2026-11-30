#!/usr/bin/env python3
"""Bounded provider proof only; never publish or admit manual tariff overrides."""
import argparse,json,os,re,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,sha
from scripts.v9_global_parent_chains import err
from v9_rebuild import bump_tariffs,uk_open_feeds
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",choices=["FR:bump_tariffs","UK:validated_open_feeds"],required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if os.environ.get("GITHUB_REF")!="refs/heads/rebuild/v9-20261020" or os.environ.get("GITHUB_EVENT_NAME")!="push" or a.out.exists():raise ValueError("review_branch_only")
    a.out.mkdir(parents=True)
    env={k:v for k,v in os.environ.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
    def runner(command,**kw):
        child=dict(kw.pop("env",env));child={k:v for k,v in child.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
        return subprocess.run(command,env=child,**kw)
    proof={"source":a.source,"status":"blocked","publication":False,"admitted":False,"providerAcquisitionAttempted":True}
    try:
        if a.source=="FR:bump_tariffs":
            checkpoint=a.out/"checkpoint.json"
            bump_tariffs.run(a.out/"staged",checkpoint=checkpoint,runner=runner)
            p=bump_tariffs.validate_output(a.out/"staged")
            proof.update(status="bounded_live_tariff_collection_pass",counts=p["tcc"]["counts"],directOnly=True,roamingIncluded=False)
        else:
            uk_open_feeds.run(a.out/"staged",runner=runner)
            p=uk_open_feeds.validate_output(a.out/"staged")
            manual=[{"feed":s["name"],"id":t["id"]} for s in p["sources"] for t in s["tariffs"] if t.get("tcc_manual_exact_override") or t.get("tcc_current_direct_tariff")]
            proof.update(status="bounded_live_feed_collection_pass_manual_price_review_pending",feedCount=len(p["sources"]),manualPriceCount=len(manual),manualPriceIds=manual)
    except Exception as e:proof.update(**err(e))
    if (a.out/"checkpoint.json").is_file():proof["checkpointSha256"]=sha((a.out/"checkpoint.json").read_bytes())
    # No raw response or unverified fixed prices leave this diagnostic artifact.
    write(a.out/"proof.json",proof)
    print(json.dumps({k:v for k,v in proof.items() if k not in ("manualPriceIds","trace")}))
if __name__=="__main__":main()

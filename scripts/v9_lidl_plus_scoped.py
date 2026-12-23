#!/usr/bin/env python3
"""One reviewed public Lidl Plus FAQ re-read; no full core or standard collection."""
import argparse,json,os,tempfile
from datetime import datetime,timezone
from pathlib import Path
from scripts import refresh_fixed_tariffs_france_core as tariff
from scripts import v9_fixed_core_scheduled as f
from scripts import v9_fixed_fr_recovery as recovery
from scripts.v9_global_closure import gh,REPO_ID
from v9_rebuild.orchestrator import read_sources
from scripts.v9_verified_renewal_inputs import require,verified_state
PATH=".github/workflows/lidl-plus-reviewed-correction-20261223.yml"
TITLE="Lidl Plus reviewed correction 20261223"
URL="https://www.lidl.fr/c/e-mobilite-faq/s10037617"
def identity(run):
    return (run["head_branch"]=="main" and run["event"]=="workflow_dispatch" and run["path"]==PATH
            and run["display_title"]==TITLE and run["repository"]["id"]==REPO_ID and run["run_attempt"]==1
            and run["status"] in {"queued","in_progress"})
def unique(run,get):
    q=get(f"actions/workflows/{run['workflow_id']}/runs?branch=main&event=workflow_dispatch&per_page=100")
    require(q["total_count"]==len(q["workflow_runs"])==1 and q["workflow_runs"][0]["id"]==run["id"]
            and identity(q["workflow_runs"][0]),"lidl_scope_already_attempted")
def collect(run,out,*,get=gh,fetch=tariff.fetch):
    require(identity(run),"lidl_scope_current_run")
    unique(run,get)
    previous=recovery.validate_failed(get);recovery.no_newer_fixed_schedule(previous,get)
    spec=next(x for x in read_sources() if x["id"]=="FR:fixed_tariff_core")
    with tempfile.TemporaryDirectory() as td:
        prior=f.recovery_core(get);root=Path(td)/"parent"
        proof=f.restore(prior,root,spec,get)
        state=verified_state(root,f.archive_parent_spec(prior,spec))
        rules=json.loads((state/"data/operator_direct/lidl_tariff_rules_france.json").read_text())
        official=json.loads((state/"data/operator_direct/lidl_official_france.json").read_text())
        old=rules["lidlPlusActiveOffer"];old2=official["operatorDirect"]["lidlPlusActiveOffer"]
        prior_rates={mode:old[mode]["eurPerKwh"] for mode in ("AC","DC")}
        require(old["active"] is True and old2["active"] is True and old["source"]==old2["source"]==URL
            and prior_rates=={mode:old2[mode]["eurPerKwh"] for mode in ("AC","DC")},"lidl_prior_promotion_scope")
        # No additional call if a second dispatch or fixed schedule appeared.
        unique(run,get);recovery.no_newer_fixed_schedule(previous,get)
        os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
        visible=fetch(URL,visible=True)
        rates,evidence=tariff.parse_lidl_plus(visible)
        result={"schemaVersion":1,"source":"FR:lidl_plus_scoped","status":"verified_public_scoped_promotion",
           "runId":run["id"],"runHead":run["head_sha"],"providerCalls":1,"sourceUrl":URL,
           "observedAt":datetime.now(timezone.utc).isoformat(),"currency":"EUR","unit":"kWh",
           "channel":"Lidl Plus app","promotionActive":True,"endDate":None,"priorCore":proof,
           "priorRates":prior_rates,"rates":rates,"evidence":evidence,"standardRatesRefreshed":False,"publication":False}
        require(not out.exists(),"lidl_new_output")
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
        return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    require(os.environ["GITHUB_REF"]=="refs/heads/main" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch"
        and os.environ["GITHUB_RUN_ATTEMPT"]=="1","lidl_scope_context")
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    require(event.get("inputs",{}).get("core_recovery")=="51352128081","lidl_scope_review_input")
    run=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
    require(run["head_sha"]==os.environ["GITHUB_SHA"],"lidl_scope_current_head")
    result=collect(run,a.out)
    print(json.dumps({"status":result["status"],"providerCalls":1,"rates":result["rates"],"publication":False}))
if __name__=="__main__":main()

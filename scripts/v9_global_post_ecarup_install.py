#!/usr/bin/env python3
"""Verify four installed contracts and advance remaining global ledger."""
import json,tempfile
from pathlib import Path
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_global_recurring_chains import national
from scripts.v9_global_next_residual import signed
from scripts.v9_ecarup_live_chain import RAW
from scripts.v9_ecarup_scheduled import ROUTES
from scripts.v9_ebs_shared_input import derive
from scripts.v9_uk_manual_price_watch import targets
from scripts.v9_global_final_residual import GATES
def audit(out,plan,git):
    a=plan["postEcarupInstall"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==102 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==33,"prior_count")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        ca=json.loads(z.read("ecarup-schedule-candidate.json"));candidate=z.read("v9-scheduled-ecarup-reviewed.yml")
        need(ca["status"]=="PASS" and set(ca["sources"])==set(ROUTES) and sha(candidate)==ca["candidateSha256"],"ecarup_candidate")
    need(git("show",plan["base"]+":.github/workflows/v9-scheduled.yml").encode()==candidate,"installed_exact")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    for sid in ROUTES:write(out/"installed"/(sid.replace(":","_")+".json"),rows.pop(sid))
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(rows)==29 and len(active)==21 and active==set(GATES)-{"FR:bump_tariffs"}-set(ROUTES),"remaining_scope")
    u=a["ukLiveProof"]
    with archive(u["runId"],u["headSha"],u["artifactId"],u["sha256"],u["bytes"]) as z:
        proof=json.loads(z.read("proof.json"))
        need(proof["manualPriceIds"]==a["manualPriceIds"] and proof["manualPriceCount"]==12,"uk_applied_id_proof")
    t=targets();need(set(t)=={v["id"] for v in proof["manualPriceIds"]},"uk_exact_applied_scope")
    rows["UK:validated_open_feeds"].update(manualWatchQualification={"status":"applied_scope_verified","manualIds":list(t),"distinctOfficialPages":len({u for v in t.values() for u in v["urls"]}),"liveJob":"live-uk-manual-watch","automaticAdmission":0},newExecution=True)
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);n=root/"national";n.mkdir()
        try:
            pin,m=national(n);source=root/"signed";r=signed("CH:ecarup_owner",source)
            q=derive(root/"ebs",pin,m["sha256"],source/RAW)
            q["signedRawArtifact"]=r["artifactId"]
            # Compare actual historical EBS coverage without treating stale proof as current.
            from v9_rebuild.cwd_script import validate_output
            oldstage=root/"ebs-old";e=signed("CH:ebs_ecarup",oldstage);historical=validate_output(oldstage,"swiss_ebs")
            q["historicalCounts"]=historical["counts"];q["historicalArtifact"]=e["artifactId"]
            q["liveCoveragePending"]=True
        except Exception as e:q={"status":"blocked",**err(e)}
    rows["CH:ebs_ecarup"].update(sharedEcarupInputQualification=q,newExecution=True)
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":106,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":29,"activeRemaining":21,"installed":106,"newExecutions":2,"ukScope":rows["UK:validated_open_feeds"]["manualWatchQualification"],"ebs":q,"publication":False})

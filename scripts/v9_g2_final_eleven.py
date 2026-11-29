#!/usr/bin/env python3
"""One residual G2 run; fail closed, exact dependencies, structured evidence only."""
from __future__ import annotations
import argparse
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v9_global_closure import (gh, pages, check_zip, restore, receipt, active_overlap, safe_process, now, write)
from v9_rebuild.orchestrator import read_sources, run_source
from v9_rebuild.failure_diagnostics import process_failure, contract_rows
PLAN = ROOT / "docs/v9-rebuild/evidence/renewal-20261128/g2-global-closure/final-eleven-plan-20261129.json"
REQUEST = ROOT / "migration/v9/g2-final-eleven-request.json"

def load():
    p = json.loads(PLAN.read_bytes())
    req = json.loads(REQUEST.read_bytes())
    registry = {s["id"]: s for s in read_sources()}
    pending = {key for key, row in registry.items() if row["github_handoff"] == "unverified"}
    rows = p["sourceRows"]
    assert len(registry) == req["registered"] == 135 and len(pending) == 13
    assert req["verified"] == 122 and len(rows) == req["blocking"] == 11
    assert len({r["sourceId"] for r in rows}) == 11
    assert {r["sourceId"] for r in rows} == pending - set(req["acceptedNonblocking"])
    assert set(req["acceptedNonblocking"]) == {"ES:reve_stream","ES:reve_national"}
    assert all(p[k] == v for k,v in req.items())
    assert req["attempts"] == 1 and req["maxParallel"] == 2
    assert all(r["module"] == registry[r["sourceId"]]["module"] for r in rows)
    live={r["sourceId"] for r in rows if r["mode"]=="bounded_candidate"}
    holds={r["sourceId"] for r in rows if r["mode"]=="diagnostic_only"}
    assert live == set(p["qualifiedSourceIds"]) == {"FR:shell_recharge_official","GL:suc_tracker"}
    assert holds == set(p["diagnosticOnlySourceIds"]) and len(holds)==9
    assert not live & holds and live | holds == {r["sourceId"] for r in rows}
    assert all(r["priorResidual"]["runId"]==46202294882 for r in rows)
    assert all(not r["dependencies"] and r["holdDetails"] for r in rows if r["mode"]=="diagnostic_only")
    return p, registry

def preflight(out):
    p, registry=load()
    assert gh("branches/main")["commit"]["sha"] == p["mainSha"]
    run=gh("actions/runs/46249137682")
    assert run["head_branch"]=="rebuild/v9-20261020" and run["status"]=="completed" and run["conclusion"]=="success"
    assert run["head_sha"]=="2706a2636acd262864cf22bd569a7b4d25fc3c82"
    jobs=pages("actions/runs/46249137682/jobs","jobs")
    assert any(j["id"]==141303086932 and j["conclusion"]=="success" for j in jobs)
    evidence=json.loads((PLAN.parent/"qualified-final-46202294882.json").read_bytes())
    assert evidence["technicalVerifiedAfter"]==122 and evidence["blockingAfter"]==11 and evidence["publication"] is False
    final=json.loads((out.parent/"combined-offline.json").read_bytes())
    assert final["headSha"]==os.environ["GITHUB_SHA"] and final["networkIsolated"] is True and final["supplierCalls"]==0
    assert final["trackedCheckoutUnchanged"] is True and final["publication"] is False
    assert final["technicalVerifiedUnchanged"]==122 and final["blockingUnchanged"]==11
    assert set(final["sources"])==set(p["qualifiedSourceIds"])
    assert {s["suite"] for s in final["suites"]}==set(p["offlineSuites"])
    assert all(s["status"]=="PASS" and s["exitCode"]==0 and s["skipped"]==0 and s["tests"]>0 for s in final["suites"])
    write(out,{"status":"PASS","verifiedCloseoutRun":46249137682,"combinedTests":sum(s["tests"] for s in final["suites"]),"sources":11,"candidateCount":2,"diagnosticOnly":9,"publication":False,"supplierCalls":0})
    matrix=[{"source":r["sourceId"],"slug":r["sourceId"].replace(":","_"),"mode":r["mode"]} for r in p["sourceRows"]]
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        f.write("matrix="+json.dumps({"include":matrix},separators=(",",":"))+"\n")

def collect(source, out, results):
    p, registry = load()
    entry = next(r for r in p["sourceRows"] if r["sourceId"] == source)
    spec = registry[source]
    out.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    record = {"sourceId":source,"mode":entry["mode"],"reason":entry["reason"],"priorIncidents":entry["historicalIncidents"],"priorResidual":entry["priorResidual"],"qualificationRun":entry["qualificationRun"],"startedAt":now(),"headSha":os.environ.get("GITHUB_SHA"),"runId":os.environ.get("GITHUB_RUN_ID"),"attempts":0,"publication":False,"status":"blocked"}
    stage = "eligibility"
    events = results / "typed-events.jsonl"
    try:
        if entry["mode"] == "diagnostic_only":
            record["status"] = "documented_block_not_retried"
            record["blockReason"] = entry["reason"]
            record["holdDetails"] = entry["holdDetails"]
            return
        if spec.get("renewal_block"):
            record["blockReason"] = "documented_provider_block"
            return
        missing = [n for n in spec["secret_names"] if not os.environ.get(n)]
        if missing:
            record["blockReason"] = "missing_required_secret"
            record["missingSecretNames"] = missing
            return
        if active_overlap(source):
            record["blockReason"] = "concurrent_main_run_no_provider_overlap_proof"
            return
        stage = "dependency_guard"
        for dep in entry["dependencies"]:
            dep_id = dep["id"]
            target = out/"input_dependencies"/dep_id.replace(":","_")
            try:
                assert receipt(registry[dep_id])["artifactId"] == dep["artifactId"]
                proof = restore(registry[dep_id],target)
                record.setdefault("dependencies",[]).append(proof)
            except Exception as exc:
                if dep["required"]:
                    raise
                # Status is not a tariff gate; discard unusable optional input,
                # retaining the attempted artifact and exact typed error.
                import shutil
                if target.exists():
                    shutil.rmtree(target)
                record.setdefault("dependencies",[]).append({"sourceId":dep_id,"artifactId":dep["artifactId"],"status":"optional_input_unavailable_or_invalid","exceptionType":type(exc).__name__})
        os.environ.pop("GH_TOKEN",None)
        os.environ.pop("GITHUB_TOKEN",None)
        os.environ["TCC_G2_DIAGNOSTIC_PATH"] = str(events)
        stage = "collection"
        record["attempts"] = 1
        record["timeoutSeconds"] = entry["timeoutSeconds"]
        item = run_source(spec,out,attempts=1,timeout_s=entry["timeoutSeconds"])
        write(out/"manifest.json",{"schema_version":1,"created_at":now(),"status":"complete" if item["status"]=="ok" else "partial_failure","sources":[item]})
        record["collectorStatus"] = item["status"]
        record["collectorReason"] = item.get("reason")
        record["status"] = "candidate_success_pending_independent_artifact_review" if item["status"]=="ok" else "collection_failed"
        if item["status"]=="ok":
            record["artifactSetSha256"] = item["artifact_set_sha256"]
            record["fileCount"] = len(item["files"])
        else:
            for path in (out/"failures").rglob("process.json") if (out/"failures").exists() else []:
                write(results/"process.json",safe_process(json.loads(path.read_bytes())))
    except Exception as exc:
        record["status"] = "collection_failed" if stage=="collection" else "blocked"
        record["blockReason"] = "collector_exception" if stage=="collection" else "dependency_or_preflight_exception"
        record["exceptionType"] = type(exc).__name__
        write(results/"exception.json",safe_process(process_failure(subprocess.CompletedProcess([],1,"",traceback.format_exc()))))
    finally:
        record["phase"] = stage
        record["finishedAt"] = now()
        if events.exists():
            typed = contract_rows(events.read_text(encoding="utf-8"))
            events.unlink()
            write(results/"typed-events.json",typed)
            record["typedEventCount"] = len(typed)
        write(results/"result.json",record)
        os.environ.pop("TCC_G2_DIAGNOSTIC_PATH",None)
        print(json.dumps({"source":source,"status":record["status"],"attempts":record["attempts"]}))

def summarize(results,out):
    p,_ = load()
    rows=[]
    for entry in p["sourceRows"]:
        sid=entry["sourceId"]
        path=results/("tcc-v9-g2-final-eleven-result-"+sid.replace(":","_"))/"result.json"
        if path.is_file():
            row=json.loads(path.read_bytes())
            assert row["sourceId"]==sid and row["publication"] is False
        else:
            row={"sourceId":sid,"status":"job_not_executed_or_result_unavailable","mode":entry["mode"],"priorIncidents":entry["historicalIncidents"],"priorResidual":entry["priorResidual"],"attempts":0}
        rows.append(row)
    write(out,{"schemaVersion":1,"registered":135,"verifiedBefore":122,"acceptedNonblocking":p["acceptedNonblocking"],"blockingBefore":11,"sourceRows":rows,"historicalIncidentIndex":p["priorHistoricalIncidentIndex"],"unassignedHistoricalIncidents":p["unassignedHistoricalIncidents"],"status":"partial_pending_independent_review","newVerifiedHandoffs":0,"publication":False})
    print(json.dumps({"sources":len(rows),"statusCounts":{s:sum(r["status"]==s for r in rows) for s in sorted({r["status"] for r in rows})}}))

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="action",required=True)
    a=sub.add_parser("preflight");a.add_argument("--out",type=Path,required=True)
    c=sub.add_parser("collect");c.add_argument("--source",required=True);c.add_argument("--out",type=Path,required=True);c.add_argument("--results",type=Path,required=True)
    s=sub.add_parser("summary");s.add_argument("--results",type=Path,required=True);s.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if args.action=="preflight":preflight(args.out)
    elif args.action=="collect":collect(args.source,args.out,args.results)
    else:summarize(args.results,args.out)

if __name__=="__main__":
    main()

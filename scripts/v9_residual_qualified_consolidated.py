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
PLAN = ROOT / "docs/v9-rebuild/evidence/renewal-20261128/g2-global-closure/residual-qualified-consolidated-plan-20261129.json"
REQUEST = ROOT / "migration/v9/g2-residual-qualified-consolidated-request.json"

def load():
    p = json.loads(PLAN.read_bytes())
    req = json.loads(REQUEST.read_bytes())
    registry = {s["id"]: s for s in read_sources()}
    pending = {key for key, row in registry.items() if row["github_handoff"] == "unverified"}
    rows = p["sourceRows"]
    assert len(registry) == req["registered"] == 135 and len(pending) == 21
    assert req["verified"] == 114 and len(rows) == req["blocking"] == 19
    assert len({r["sourceId"] for r in rows}) == 19
    assert {r["sourceId"] for r in rows} == pending - set(req["acceptedNonblocking"])
    assert set(req["acceptedNonblocking"]) == {"ES:reve_stream", "ES:reve_national"}
    assert all(p[k] == v for k,v in req.items())
    assert req["attempts"] == 1 and req["maxParallel"] == 2
    assert all(r["module"] == registry[r["sourceId"]]["module"] for r in rows)
    eligible = {r["sourceId"] for r in rows if r["mode"] == "bounded_candidate"}
    held = {r["sourceId"] for r in rows if r["mode"] == "diagnostic_only"}
    assert eligible == set(p["qualifiedSourceIds"]) and len(eligible) == 10
    assert held == set(p["diagnosticOnlySourceIds"]) and len(held) == 9
    assert not eligible & held and eligible | held == {r["sourceId"] for r in rows}
    assert all(r["mode"] in {"bounded_candidate","diagnostic_only"} for r in rows)
    assert all(r["priorResidual"]["runId"] == 46195606781 for r in rows)
    assert all(not r["dependencies"] and r["holdDetails"] for r in rows if r["mode"]=="diagnostic_only")
    return p, registry

def qualification_receipt(w):
    from scripts.v9_global_closure import REPO_ID
    r = json.loads((ROOT / w["receipt"]).read_bytes())
    assert r["runId"] == w["runId"] and r["tests"] == w["tests"]
    run = gh(f"actions/runs/{r['runId']}")
    assert run["head_sha"] == r["headSha"] and run["status"] == "completed" and run["conclusion"] == "success"
    assert run["head_branch"] == "rebuild/v9-20261020" and run["repository"]["id"] == REPO_ID
    jobs = pages(f"actions/runs/{r['runId']}/jobs", "jobs")
    assert len([j for j in jobs if j["id"] == r["jobId"] and j["conclusion"] == "success"]) == 1
    artifacts = pages(f"actions/runs/{r['runId']}/artifacts", "artifacts")
    a = next(a for a in artifacts if a["id"] == r["artifactId"])
    assert not a["expired"] and a["digest"] == "sha256:" + r["zipSha256"] and a["size_in_bytes"] == r["zipBytes"]
    origin = a["workflow_run"]
    assert origin["id"] == r["runId"] and origin["head_sha"] == r["headSha"] and origin["repository_id"] == REPO_ID
    raw = gh(f"actions/artifacts/{a['id']}/zip", binary=True)
    assert len(raw) == r["zipBytes"]
    with check_zip(raw, r["zipSha256"]) as z:
        assert set(z.namelist()) == set(r["exactEntries"])
        report = json.loads(z.read("qualification.json"))
        if "preflight.json" in z.namelist():
            pf=json.loads(z.read("preflight.json"))
            assert pf["headSha"] == r["headSha"] and pf["pdftotextAvailable"] is True
            assert set(pf["outcomes"].values()) == {"success"} and pf["supplierCalls"] == 0
    assert report["headSha"] == r["headSha"] and report["networkIsolated"] is True and report["supplierCalls"] == 0 and report["trackedCheckoutUnchanged"] is True
    assert report["technicalVerifiedUnchanged"] == 114 and report["blockingUnchanged"] == 19
    assert report["publication"] is False and set(report["sources"]) == set(w["sources"])
    assert {s["suite"] for s in report["suites"]} == set(w["suites"])
    assert all(s["status"]=="PASS" and s["skipped"]==0 and s["exitCode"]==0 for s in report["suites"])
    assert sum(s["tests"] for s in report["suites"]) == w["tests"]
    return report

def preflight(out):
    p, registry = load()
    assert gh("branches/main")["commit"]["sha"] == p["mainSha"]
    assert len(p["qualificationWaves"]) == 6 and {w["runId"] for w in p["qualificationWaves"]} == set(p["qualificationRunIds"])
    reports = [qualification_receipt(w) for w in p["qualificationWaves"]]
    qualified = [source for w in p["qualificationWaves"] for source in w["sources"]]
    assert len(qualified) == len(set(qualified)) == 10 and set(qualified) == set(p["qualifiedSourceIds"])
    assert sum(s["tests"] for r in reports for s in r["suites"]) == 46
    final = json.loads((out.parent / "combined-offline.json").read_bytes())
    assert final["headSha"] == os.environ["GITHUB_SHA"] and final["networkIsolated"] is True and final["supplierCalls"] == 0
    assert final["trackedCheckoutUnchanged"] is True and final["publication"] is False
    assert final["technicalVerifiedUnchanged"] == 114 and final["blockingUnchanged"] == 19
    assert set(final["sources"]) == set(qualified)
    assert {s["suite"] for s in final["suites"]} == set(p["offlineSuites"])
    assert all(s["status"]=="PASS" and s["exitCode"]==0 and s["skipped"]==0 and s["tests"]>0 for s in final["suites"])
    for row in p["sourceRows"]:
        for dep in row["dependencies"]:
            r = receipt(registry[dep["id"]])
            assert r["technicalValidation"] == "PASS" and r["artifactId"] == dep["artifactId"]
    write(out, {"status":"PASS","verifiedQualificationRuns":p["qualificationRunIds"],"priorTests":46,"combinedTests":sum(s["tests"] for s in final["suites"]),"sources":19,"candidateCount":10,"diagnosticOnly":9,"publication":False,"supplierCalls":0})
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
        path=results/("tcc-v9-g2-qualified-result-"+sid.replace(":","_"))/"result.json"
        if path.is_file():
            row=json.loads(path.read_bytes())
            assert row["sourceId"]==sid and row["publication"] is False
        else:
            row={"sourceId":sid,"status":"job_not_executed_or_result_unavailable","mode":entry["mode"],"priorIncidents":entry["historicalIncidents"],"priorResidual":entry["priorResidual"],"attempts":0}
        rows.append(row)
    write(out,{"schemaVersion":1,"registered":135,"verifiedBefore":114,"acceptedNonblocking":p["acceptedNonblocking"],"blockingBefore":19,"sourceRows":rows,"historicalIncidentIndex":p["priorHistoricalIncidentIndex"],"unassignedHistoricalIncidents":p["unassignedHistoricalIncidents"],"status":"partial_pending_independent_review","newVerifiedHandoffs":0,"publication":False})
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

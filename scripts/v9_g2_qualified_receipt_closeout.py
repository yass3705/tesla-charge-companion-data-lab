#!/usr/bin/env python3
"""Materialize eight independently reviewed G2 receipts; GitHub artifacts only."""
import hashlib
import json
import os
import sys
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v9_global_closure import gh, pages, check_zip, write, safe_path, sha, REPO_ID
from v9_rebuild.orchestrator import read_sources

EVIDENCE = ROOT / "docs/v9-rebuild/evidence/renewal-20261128/g2-global-closure"
PLAN = EVIDENCE / "qualified-closeout-plan-46202294882.json"
REQUEST = ROOT / "migration/v9/g2-receipt-closeout-46202294882.json"
REGISTRY = ROOT / "v9_rebuild/sources.json"
RUN = 46202294882
HEAD = "4443ba482143618d81b1da1f982f85a326e576df"
BRANCH = "rebuild/v9-20261020"
SUMMARY_DIGEST = "da1707c329861656c989683e4ed56a32d092c6012bcbc220fb68f922c0f195da"

def main():
    plan = json.loads(PLAN.read_bytes())
    request = json.loads(REQUEST.read_bytes())
    assert request == {"sourceRun": RUN, "sourceHead": HEAD, "operation": "materialize_eight_reviewed_receipts_only"}
    assert os.environ["GITHUB_REF"] == "refs/heads/" + BRANCH
    assert gh("branches/main")["commit"]["sha"] == "9b8182beaf63d4e6e8c0e17c468ec09a3ef695fb"
    run = gh(f"actions/runs/{RUN}")
    assert run["head_sha"] == HEAD and run["head_branch"] == BRANCH
    assert run["repository"]["id"] == REPO_ID and run["workflow_id"] == 434160875
    assert run["status"] == "completed" and run["conclusion"] == "success"
    jobs = {j["id"]: j for j in pages(f"actions/runs/{RUN}/jobs", "jobs")}
    assert len(jobs) == 21 and all(j["conclusion"] == "success" for j in jobs.values())
    artifacts = pages(f"actions/runs/{RUN}/artifacts", "artifacts")
    assert len(artifacts) == 29 and len({a["name"] for a in artifacts}) == 29
    by_name = {a["name"]: a for a in artifacts}
    raw_registry = json.loads(REGISTRY.read_bytes())
    sources = {r["id"]: r for r in raw_registry["sources"]}
    assert len(sources) == 135 and sum(r["github_handoff"] == "unverified" for r in sources.values()) == 21
    candidate_ids = {c["sourceId"] for c in plan["candidates"]}
    original_plan = json.loads((EVIDENCE/"residual-qualified-consolidated-plan-20261129.json").read_bytes())
    pending = {k for k,v in sources.items() if v["github_handoff"] == "unverified"}
    assert len(candidate_ids) == 8
    assert {r["sourceId"] for r in original_plan["sourceRows"]} | set(plan["acceptedNonblocking"]) == pending
    assert candidate_ids <= pending - set(plan["acceptedNonblocking"])
    metadata = []
    results = {}
    receipts = {}
    summary = None
    preflight = None
    for a in artifacts:
        origin = a["workflow_run"]
        assert not a["expired"] and origin["id"] == RUN and origin["head_sha"] == HEAD and origin["repository_id"] == REPO_ID
        digest = a["digest"].removeprefix("sha256:")
        raw = gh(f"actions/artifacts/{a['id']}/zip", binary=True)
        assert len(raw) == a["size_in_bytes"]
        metadata.append({"id": a["id"], "name": a["name"], "bytes": len(raw), "sha256": digest, "crc": "PASS"})
        with check_zip(raw, digest) as z:
            name = a["name"]
            if name == "tcc-v9-g2-qualified-summary":
                assert a["id"] == 15286672006 and digest == SUMMARY_DIGEST and z.namelist() == ["summary.json"]
                summary = json.loads(z.read("summary.json"))
            elif name == "tcc-v9-g2-qualified-preflight":
                assert a["id"] == plan["preflightArtifact"]["id"] and digest == plan["preflightArtifact"]["sha256"]
                assert set(z.namelist()) == {"g0.json","qualification.json","combined-offline.json","final-offline/qualification.json"}
                preflight = {n: json.loads(z.read(n)) for n in z.namelist()}
                assert preflight["g0.json"]["status"] == "PASS"
                q = preflight["qualification.json"]
                assert q["status"] == "PASS" and q["combinedTests"] == 46 and q["supplierCalls"] == 0
                assert q["sources"] == 19 and q["candidateCount"] == 10 and q["diagnosticOnly"] == 9
            elif name.startswith("tcc-v9-g2-qualified-result-"):
                assert "result.json" in z.namelist() and set(z.namelist()) <= {"result.json","process.json","typed-events.json"}
                result = json.loads(z.read("result.json"))
                sid = result["sourceId"]
                assert name.endswith(sid.replace(":","_")) and sid not in results and result["publication"] is False
                results[sid] = {"artifactId": a["id"], **{n: json.loads(z.read(n)) for n in z.namelist()}}
            elif name.startswith("tcc-v9-g2-qualified-collection-"):
                c = next(c for c in plan["candidates"] if c["artifactId"] == a["id"])
                sid = c["sourceId"]
                assert name.endswith(sid.replace(":","_")) and digest == c["zipSha256"]
                j = jobs[c["jobId"]]
                assert j["conclusion"] == "success" and sid in j["name"]
                m = json.loads(z.read("manifest.json"))
                assert m["status"] == "complete" and len(m["sources"]) == 1
                row = m["sources"][0]
                assert row["source"] == sid and row["status"] == "ok" and row["attempts"] == 1
                assert len(row["files"]) == c["fileCount"] and row["artifact_set_sha256"] == c["setSha256"]
                prefix = "objects/" + sid.replace(":","_") + "/" + c["setSha256"] + "/"
                expected = {"manifest.json"} | {prefix + f["path"] for f in row["files"]}
                assert len(expected) == c["fileCount"] + 1 and set(z.namelist()) == expected
                h = hashlib.sha256()
                for f in row["files"]:
                    safe_path(f["path"])
                    b = z.read(prefix + f["path"])
                    assert len(b) == f["bytes"] and sha(b) == f["sha256"]
                    h.update(f["path"].encode() + b"\0" + f["sha256"].encode("ascii") + b"\n")
                assert h.hexdigest() == c["setSha256"]
                assert sha(z.read(row["artifact"])) == row["sha256"]
                import tempfile
                with tempfile.TemporaryDirectory() as tmp:
                    workspace = Path(tmp)
                    for f in row["files"]:
                        target = workspace / f["path"]
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(z.read(prefix + f["path"]))
                    spec = sources[sid]
                    module = spec["module"]
                    if module == "operator_manifest":
                        from v9_rebuild.operator_evidence import validate
                        payload = validate(workspace / row["artifact"].removeprefix(prefix), ROOT / spec["manifest"])
                        assert payload["runtimeAdmission"] == "requires_cli_qualification"
                        direct = payload["operatorDirect"]
                        if sid == "FR:alize_toulouse":
                            assert direct["alizeLibertePublic"]["ultraRapidBelow90Kw"]["eurPerKwh"] is None
                            assert direct["alizeLibertePublic"]["ultraRapidBelow90Kw"]["fromEurPerKwh"] == .49
                            assert direct["preferredSubscription"]["monthlyFeeEur"] is None
                            assert direct["preferredSubscription"]["normalBelow22Kw"]["eurPerKwh"] == .35
                        else:
                            assert [direct[k]["eurPerKwh"] for k in ("normal7Or22Kw","semiRapid24Kw","rapid50Or100Kw")] == [.39,.45,.49]
                            assert direct["reservation"]["eur"] is None
                        content_audit = {"officialSources":len(payload["sourceEvidence"]["sources"]),"runtimeAdmission":"requires_cli_qualification"}
                    elif module == "official_rules":
                        from v9_rebuild.official_rules import validate_output
                        payload = validate_output(workspace,spec["source"])
                        direct = payload["operatorDirect"]
                        if sid == "FR:etotem_official":
                            assert direct["directlyOperatedNetworks"]["badgeCommissionPercent"] is None
                            assert direct["directlyOperatedNetworks"]["badgeMonthlyFeeEur"] is None
                        elif sid == "FR:electric55_official":
                            assert direct["adHocBankCard"]["nationalConsumerEurPerKwh"] is None
                            assert payload["indicativeWholesaleTariffsToMobilityOperators"]["dayEurPerMinuteByPowerKw"] is None
                        else:
                            assert direct["franceReferencePublic"]["upTo50KwEurPerKwh"] is None
                            assert direct["specialFranceGrids"]["alicorne"]["upTo150KwEurPerKwh"] is None
                            assert direct["specialFranceGrids"]["a63"]["above150KwEurPerKwh"] == .575
                        content_audit = {"officialSources":len(payload["sourceEvidence"]["sources"]),"unknownPricesNotInvented":True,"runtimeAdmission":"requires_cli_qualification"}
                    elif module == "france_fixed_core":
                        from v9_rebuild.france_fixed_core import validate_output
                        report=validate_output(workspace)
                        assert [r["status"] for r in report["results"]] == ["unchanged","unchanged","changed","unchanged"]
                        content_audit={"changed":"STATIONS-E","previous":.54,"current":.59,"exactHistoryValidated":True,"runtimeAdmission":"requires_cli_qualification"}
                    elif module == "spain_fixed_core":
                        from v9_rebuild.spain_fixed_core import validate_output
                        report=validate_output(workspace)
                        assert [r["status"] for r in report["results"]] == ["unchanged","unchanged","changed","changed","unchanged"]
                        content_audit={"changed":["Wenea","Zunder"],"exactHistoryValidated":True,"runtimeAdmission":"requires_cli_qualification"}
                    elif module == "uk_ubitricity":
                        from v9_rebuild.uk_ubitricity import validate_output,AUDIT
                        validate_output(workspace)
                        audit=json.loads((workspace/AUDIT).read_bytes())
                        assert (audit["locations"],audit["rawConnectors"],audit["connectors"],audit["pricedConnectors"],audit["unpricedConnectors"],audit["quarantinedConnectors"]) == (12568,14258,14256,11827,2429,2)
                        assert {r["publicEvseId"] for r in audit["quarantinedEvseOccurrences"]} == {"GB*UBI*E10015979"}
                        content_audit = {k:audit[k] for k in ("locations","rawConnectors","connectors","pricedConnectors","unpricedConnectors","quarantinedConnectors","quarantinedEvseOccurrences")}
                        content_audit["runtimeAdmission"]="requires_cli_qualification"
                    else:
                        raise ValueError("unexpected_candidate_module")
                receipts[sid] = {
                    "sourceId":sid,"runId":RUN,"runConclusion":"success","runHeadSha":HEAD,"runBranch":BRANCH,"workflowId":run["workflow_id"],"event":run["event"],
                    "acquisitionKind":"source_execution",
                    "jobId":c["jobId"],"jobStatus":j["status"],"jobConclusion":j["conclusion"],"jobStartedAt":j.get("started_at"),"jobCompletedAt":j.get("completed_at"),
                    "artifactId":a["id"],"artifactCreatedAt":a["created_at"],"artifactZipSha256":digest,"artifactZipBytes":len(raw),"artifactSetSha256":c["setSha256"],"files":row["files"],
                    "technicalValidation":"PASS","scope":"Independent ZIP SHA256/CRC, exact entry set, every file SHA and size, set SHA, functional content audit; no price admission or Production import/promotion.",
                    "contentAudit":content_audit,"reviewedBy":"ChatGPT independent review; GitHub-only exact receipt materialization"
                }
            else:
                raise ValueError("unexpected_artifact")
    assert summary is not None and preflight is not None and set(receipts) == candidate_ids
    rows = {r["sourceId"]:r for r in summary["sourceRows"]}
    assert len(rows) == len(results) == 19 and set(rows) == set(results)
    assert Counter(r["status"] for r in rows.values()) == {"collection_failed":2,"documented_block_not_retried":9,"candidate_success_pending_independent_artifact_review":8}
    for sid, entry in results.items():
        result = entry["result.json"]
        assert result["status"] == rows[sid]["status"] and result["attempts"] == rows[sid]["attempts"]
        if sid in receipts:
            assert result["artifactSetSha256"] == receipts[sid]["artifactSetSha256"] and result["fileCount"] == len(receipts[sid]["files"])
    assert sum(len(r["files"]) for r in receipts.values()) == 31
    for f in plan["failureDiagnostics"]:
        entry=results[f["sourceId"]]
        assert entry["artifactId"] == f["artifactId"]
        code = "shell_contract_rule" if f["sourceId"] == "FR:shell_recharge_official" else "suc_contract_rule"
        assert {"code":code,"ruleIndex":f["ruleIndex"],"matched":False} in entry["process.json"]["contractDiagnostics"]
    # All checks before any repository writes. Only exact receipt and journal files are written.
    for sid,r in receipts.items():
        path = EVIDENCE.parent / (sid.replace(":","_") + ".json")
        assert not path.exists()
        write(path,r)
        row = sources[sid]
        tag = f"verified_source_job_{RUN}_{r['jobId']}"
        assert row["github_handoff"] == "unverified" and row["live"] == "pending"
        row["github_handoff"] = row["live"] = tag
        row["evidence"] = path.relative_to(ROOT).as_posix()
    assert sum(r["github_handoff"] != "unverified" for r in sources.values()) == 122
    # Preserve the registry's existing indentation/key order.
    REGISTRY.write_text(json.dumps(raw_registry,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    assert len(read_sources()) == 135
    write(EVIDENCE / "qualified-final-46202294882.json",{"runId":RUN,"runHeadSha":HEAD,"technicalVerifiedAfter":122,"acceptedNonblocking":plan["acceptedNonblocking"],"blockingAfter":11,"g2":"OPEN","publication":False,"artifacts":metadata,"summary":summary,"preflight":preflight,"individualResults":results,"nextPlan":PLAN.relative_to(ROOT).as_posix()})
    entry = """## 2026-11-29 — Eight additional G2 receipts confirmed; 122/135 technical, 11 blocking

Run [46202294882](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/46202294882) success, 21 jobs, 29 ZIPs independently rechecked; 46/46 final regression tests, 19 individual outcomes, eight exact successful receipts (31 files), 2 failures and 9 diagnostic holds. Registered: Alize Toulouse, SIGEIF, e-Totem, Electric55, Zunder France, Ubitricity, Fixed Core FR and ES. Ubitricity 12568 locations, 14258 raw connectors, 2 quarantined (same ambiguous EVSE), 14256 retained, 11827 priced, 2429 unpriced; no inferred price. Fixed Core exact histories validated. All changed tariff structures and incomplete price semantics require CLI runtime qualification; no automatic admission. [Proofs and individual results](../docs/v9-rebuild/evidence/renewal-20261128/g2-global-closure/qualified-final-46202294882.json). Shell failed rule 7 (representative price differs from archived, exact observed amount not retained); SuC failed rule 10 (invalid JSON response, HTTP status not observed). Nine other holds unchanged; no blind retries. 122 technical + 2 REVE nonblocking = 124/135 steering, 11 blocking. No supplier calls in closeout, no main/Production/Netlify/cadence change. Parent closeout: """ + os.environ["GITHUB_SHA"] + """. Rollback: revert receipt commit only, preserve source run proof. Next: qualify remaining diagnostics and hand off changed structures to CLI; no G2 completion claim.

"""
    for path in (ROOT/"memory/CURRENT.md",ROOT/"memory/V9_REBUILD_PROGRESS.md",ROOT/"memory/HISTORY.md"):
        path.write_text(entry + path.read_text(encoding="utf-8"),encoding="utf-8")
    print("PASS: 29 archives; eight exact receipts; registry 122/135; 11 blocking; no supplier calls.")

if __name__ == "__main__":
    main()

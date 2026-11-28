#!/usr/bin/env python3
"""Materialize two independently reviewed G2 receipts; GitHub artifacts only."""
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
PLAN = EVIDENCE / "residual-next-plan-46195606781.json"
REQUEST = ROOT / "migration/v9/g2-receipt-closeout-46195606781.json"
REGISTRY = ROOT / "v9_rebuild/sources.json"
RUN = 46195606781
HEAD = "2f3346d6a4d4602d80a95f5f8e817917c7dedbb5"
BRANCH = "rebuild/v9-20261020"
SUMMARY_DIGEST = "678855ed5b358c07fc42a8f53ed576849a84c4df452ad6872da98c4c3aaaadbf"

def main():
    plan = json.loads(PLAN.read_bytes())
    request = json.loads(REQUEST.read_bytes())
    assert request == {"sourceRun": RUN, "sourceHead": HEAD, "operation": "materialize_two_reviewed_receipts_only"}
    assert os.environ["GITHUB_REF"] == "refs/heads/" + BRANCH
    assert gh("branches/main")["commit"]["sha"] == "9b8182beaf63d4e6e8c0e17c468ec09a3ef695fb"
    run = gh(f"actions/runs/{RUN}")
    assert run["head_sha"] == HEAD and run["head_branch"] == BRANCH
    assert run["repository"]["id"] == REPO_ID and run["workflow_id"] == 434117082
    assert run["status"] == "completed" and run["conclusion"] == "success"
    jobs = {j["id"]: j for j in pages(f"actions/runs/{RUN}/jobs", "jobs")}
    assert len(jobs) == 23 and all(j["conclusion"] == "success" for j in jobs.values())
    artifacts = pages(f"actions/runs/{RUN}/artifacts", "artifacts")
    assert len(artifacts) == 25 and len({a["name"] for a in artifacts}) == 25
    by_name = {a["name"]: a for a in artifacts}
    raw_registry = json.loads(REGISTRY.read_bytes())
    sources = {r["id"]: r for r in raw_registry["sources"]}
    assert len(sources) == 135 and sum(r["github_handoff"] == "unverified" for r in sources.values()) == 23
    candidate_ids = {c["sourceId"] for c in plan["candidates"]}
    assert candidate_ids == {"FR:electroverse_overlay", "FR:plenitude_official"}
    assert set(r["sourceId"] for r in plan["remaining"]) | candidate_ids | set(plan["acceptedNonblocking"]) == {k for k,v in sources.items() if v["github_handoff"] == "unverified"}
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
            if name == "tcc-v9-g2-residual-summary":
                assert a["id"] == 15283154860 and digest == SUMMARY_DIGEST and z.namelist() == ["summary.json"]
                summary = json.loads(z.read("summary.json"))
            elif name == "tcc-v9-g2-residual-preflight":
                assert set(z.namelist()) == {"g0.json","qualification.json"}
                preflight = {n: json.loads(z.read(n)) for n in z.namelist()}
                assert preflight["g0.json"]["status"] == "PASS"
                q = preflight["qualification.json"]
                assert q["status"] == "PASS" and q["uniqueTests"] == 103 and q["supplierCalls"] == 0
            elif name.startswith("tcc-v9-g2-residual-result-"):
                assert "result.json" in z.namelist() and set(z.namelist()) <= {"result.json","process.json","typed-events.json"}
                result = json.loads(z.read("result.json"))
                sid = result["sourceId"]
                assert name.endswith(sid.replace(":","_")) and sid not in results and result["publication"] is False
                results[sid] = {"artifactId": a["id"], **{n: json.loads(z.read(n)) for n in z.namelist()}}
            elif name.startswith("tcc-v9-g2-residual-collection-"):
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
                payload = json.loads(z.read(row["artifact"]))
                if sid == "FR:electroverse_overlay":
                    audit = json.loads(z.read(prefix + "reports/electroverse/status-gate-postbuild.json"))
                    selection = json.loads(z.read(prefix + "reports/electroverse/overlay-status-input-selection.json"))
                    assert payload["country"] == "FR" and payload["tileCount"] == len(payload["tiles"]) == 318
                    assert payload["stats"]["publishedOffers"] == audit["offers"] == audit["offersWithExplicitSourcePks"] == 84309
                    assert all(audit[k] == 0 for k in ("confirmedFaultsStillPublished","missingProvenanceOffers","duplicateOfferIdentities"))
                    assert selection == {"reason":"optional_status_provenance_mismatch","selected":False}
                    tilebase = prefix + "data/platforms/electroverse/france-evse/"
                    for tile in payload["tiles"]:
                        data = z.read(tilebase + tile["file"])
                        assert len(data) == tile["bytes"] and sha(data) == tile["sha256"]
                    content_audit = {"offers":84309,"tiles":318,"missingProvenanceOffers":0,"duplicateOfferIdentities":0,"optionalStatusSelection":selection,"supplierCalls":0}
                else:
                    t = payload["operatorDirect"]["payPerUseFranceOwnedNetwork"]
                    f = payload["fees"]["blockingFee"]
                    assert payload["country"] == "FR" and payload["sourceEvidence"]["officialOnly"] is True
                    assert t["quickAcUpTo22KwEurPerKwh"] == .45 and t["fastDcUpTo75KwEurPerKwh"] == t["fastPlusUltraFastDcFrom75KwEurPerKwh"] == .55
                    assert f["graceMinutesAfterEndOfCharge"] == 60 and f["quickAcUpTo22Kw"]["eurPerMin"] == .12 and f["fastDcUpTo75Kw"]["eurPerMin"] == .2 and f["fastPlusUltraFastDcOver75Kw"]["eurPerMin"] == .3
                    assert payload["roaming"]["operatorDirect"] is False and payload["b2bInteroperability"]["consumerTariff"] is False
                    assert payload["temporaryPromotions"]["AUGUST26"]["activeAsOfGeneratedDate"] is False
                    assert all(s["httpStatus"] == 200 for s in payload["sourceEvidence"]["sources"])
                    content_audit = {"ownedAcEurPerKwh":.45,"ownedDcEurPerKwh":.55,"graceMinutes":60,"promotionExcluded":True,"officialSources":4}
                receipts[sid] = {
                    "sourceId":sid,"runId":RUN,"runConclusion":"success","runHeadSha":HEAD,"runBranch":BRANCH,"workflowId":run["workflow_id"],"event":run["event"],
                    "acquisitionKind":"verified_dependency_offline_build" if sid == "FR:electroverse_overlay" else "source_execution",
                    "jobId":c["jobId"],"jobStatus":j["status"],"jobConclusion":j["conclusion"],"jobStartedAt":j.get("started_at"),"jobCompletedAt":j.get("completed_at"),
                    "artifactId":a["id"],"artifactCreatedAt":a["created_at"],"artifactZipSha256":digest,"artifactZipBytes":len(raw),"artifactSetSha256":c["setSha256"],"files":row["files"],
                    "technicalValidation":"PASS","scope":"Independent ZIP SHA256/CRC, exact entry set, every file SHA and size, set SHA, functional content audit; no price admission or Production import/promotion.",
                    "contentAudit":content_audit,"reviewedBy":"ChatGPT independent review; GitHub-only exact receipt materialization"
                }
            else:
                raise ValueError("unexpected_artifact")
    assert summary is not None and preflight is not None and set(receipts) == candidate_ids
    rows = {r["sourceId"]:r for r in summary["sourceRows"]}
    assert len(rows) == len(results) == 21 and set(rows) == set(results)
    assert Counter(r["status"] for r in rows.values()) == {"collection_failed":14,"documented_block_not_retried":4,"candidate_success_pending_independent_artifact_review":2,"blocked":1}
    for sid, entry in results.items():
        result = entry["result.json"]
        assert result["status"] == rows[sid]["status"] and result["attempts"] == rows[sid]["attempts"]
        if sid in receipts:
            assert result["artifactSetSha256"] == receipts[sid]["artifactSetSha256"] and result["fileCount"] == len(receipts[sid]["files"])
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
    assert sum(r["github_handoff"] != "unverified" for r in sources.values()) == 114
    # Preserve the registry's existing indentation/key order.
    REGISTRY.write_text(json.dumps(raw_registry,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    assert len(read_sources()) == 135
    write(EVIDENCE / "residual-final-46195606781.json",{"runId":RUN,"runHeadSha":HEAD,"technicalVerifiedAfter":114,"acceptedNonblocking":plan["acceptedNonblocking"],"blockingAfter":19,"g2":"OPEN","publication":False,"artifacts":metadata,"summary":summary,"preflight":preflight,"individualResults":results,"nextPlan":PLAN.relative_to(ROOT).as_posix()})
    entry = """## 2026-11-28 — Run résiduel clôturé : 114/135 transferts techniques, 19 bloquants

[Run 46195606781](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/46195606781) success, 23/23 jobs. Revue indépendante des 25 ZIP (SHA/CRC), 21 résultats, 103 tests préflight; deux reçus exacts vérifiés et inscrits: FR:electroverse_overlay (489 fichiers, 84 309 offres, 318 tuiles, aucun doublon/provenance manquante, statut optionnel rejeté provenance) et FR:plenitude_official (2 fichiers, AC 0,45/DC 0,55 EUR/kWh, séparation roaming/B2B, promotion expirée). Registre 114/135 + 2 REVE non bloquants = 116/135 pour pilotage. 19 dossiers restent ouverts. [Preuves détaillées et diagnostics](../docs/v9-rebuild/evidence/renewal-20261128/g2-global-closure/residual-final-46195606781.json) · [Plan des 19](../docs/v9-rebuild/evidence/renewal-20261128/g2-global-closure/residual-next-plan-46195606781.json). Atlante: décision historique utilisateur du 26/09, aucun secret GitHub manuel; erreur interne d'éligibilité, 0 tentative. Le bootstrap historique extrait une configuration depuis un APK tiers: ne pas exécuter tant que canal d'accès fournisseur autorisé n'est pas confirmé. Aucun secret sollicité, aucun contournement. ChargeBack non confirmé jamais appliqué. Quatre blocages externes inchangés; autres corrections/qualification nécessaires avant run consolidé. Aucun appel fournisseur dans cette clôture, aucune promotion, aucun changement main/Production/Netlify/cadences. Parent de clôture: """ + os.environ["GITHUB_SHA"] + """. Rollback : réverter uniquement le commit de clôture, préserver le plan et les preuves du run initial. Prochaine action: qualification ciblée des causes, puis collecte unique des seules sources éligibles.

"""
    for path in (ROOT/"memory/CURRENT.md",ROOT/"memory/V9_REBUILD_PROGRESS.md",ROOT/"memory/HISTORY.md"):
        path.write_text(entry + path.read_text(encoding="utf-8"),encoding="utf-8")
    print("PASS: 25 archives; two exact receipts; registry 114/135; 19 blocking; no supplier calls.")

if __name__ == "__main__":
    main()

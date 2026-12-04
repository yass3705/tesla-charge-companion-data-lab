"""Resolve specific legacy G2 flags without altering live data or raw receipts."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

EVIDENCE = Path("docs/v9-rebuild/evidence/renewal-20261128")
PINS = {
    "g2-global-closure/receipt-byte-audit-20261204.json": "20781485428c6f9bbc329d6ea52358a5ae28901ceda7955fb01f202bf18039b2",
    "g2-global-closure/residual-resolution-20261128.json": "d99e50afdaca23a1aea17cc60021f33905b5d4991b216abdf40981358696c7c0",
    "FR_electroverse_overlay.json": "46a5be720482bf942cbdc7a87437f89fc87039a66e09ab7ded9f9e36ef87ae72",
    "FR_atlante_direct-dependency-projection.json": "2f2443edd2500cd66502d07e5627ffd1a2d2601cb724250490e5de72c053f188",
    "g2-final-four-handoff-46306409124.json": "ee7e7cef0164c54c1432e0692ccac42b66393ee75d52c4c9ef0e46fd00a50c37",
    "g2-final-four-user-dispositions.json": "7bf9c08161f780fb206067c363e6f9e87eda87159fd73307ba2124287f78822a",
    "g2-avia-shell-user-acceptance-46296338051.json": "14dd81f975d3a4ac17c32336f01c0de1dcc0c4e5b6f638c598b8544da4eaee03",
}
OVERLAY = "FR:electroverse_overlay"
ATLANTE = "FR:atlante_direct"


def evidence(root: Path, name: str) -> dict:
    raw = (root / EVIDENCE / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != PINS[name]:
        raise ValueError(f"G2 evidence pin changed: {name}")
    return json.loads(raw)


def require(condition, reason):
    if not condition:
        raise ValueError(f"G2 evidence does not establish {reason}")


def resolve(root: Path, raw_sources: list[dict]) -> dict[str, dict]:
    """Report only two historical technical transfers and seven explicit exceptions.

    The stored registry is not rewritten. In particular these dispositions neither
    return a fresh supplier status nor authorize runtime admission.
    """
    sources = {spec["id"]: spec for spec in raw_sources}
    results = {}

    name = "FR_electroverse_overlay.json"
    overlay = evidence(root, name)
    audit = evidence(root, "g2-global-closure/receipt-byte-audit-20261204.json")["bytesVerified"][OVERLAY]
    columns = ("runId", "jobId", "runHeadSha", "artifactId", "artifactZipSha256", "artifactZipBytes", "artifactSetSha256", "acquisitionKind")
    require(
        sources[OVERLAY].get("evidence") == str(EVIDENCE / name)
        and sources[OVERLAY].get("github_handoff") == f"verified_source_job_{overlay['runId']}_{overlay['jobId']}"
        and overlay["sourceId"] == OVERLAY and overlay["technicalValidation"] == "PASS"
        and overlay["acquisitionKind"] == "verified_dependency_offline_build"
        and overlay["contentAudit"]["supplierCalls"] == 0
        and len(overlay["files"]) == audit["fileCount"]
        and audit["evidenceSha256"] == PINS[name]
        and all(overlay[key] == audit[key] for key in columns),
        "the exact archived Electroverse overlay build",
    )
    results[OVERLAY] = {"disposition": "technical_archived_dependency_build", "artifactIds": [audit["artifactId"]],
                        "freshAcquisition": False}

    projection = evidence(root, "FR_atlante_direct-dependency-projection.json")
    handoff = evidence(root, "g2-final-four-handoff-46306409124.json")
    combined = [row for row in handoff["sources"] if row["id"] == ATLANTE]
    require(
        len(combined) == 1 and handoff["publication"] is False
        and combined[0]["status"] == "data_lab_verified_cli_runtime_pending"
        and projection["sourceId"] == ATLANTE and projection["sourceDependency"] == "FR:atlante_fr_it"
        and projection["compatibilityTransfer"] == "PASS" and projection["semanticEquality"] is True
        and projection["liveRenewalQualified"] is False and projection["publication"] is False
        and projection["stations"] == combined[0]["frStations"]
        and projection["connectors"] == combined[0]["frConnectors"],
        "the exact FR/IT transfer and FR compatibility projection",
    )
    results[ATLANTE] = {"disposition": "technical_unified_fr_it_compatibility_transfer",
                       "artifactIds": [combined[0]["artifactId"], projection["artifactId"]],
                       "freshAcquisition": False}

    additional = evidence(root, "g2-final-four-user-dispositions.json")
    accepted = {row["id"]: row["scope"] for row in additional["acceptedAdditional"]}
    require(additional["publication"] is False and len(additional["acceptedAdditional"]) == 3
            and set(accepted) == {"GB:connected_kerb_app", "GL:suc_tracker", "GB:evyve_pcpr"},
            "the three historical/provider exceptions")
    for sid, scope in accepted.items():
        results[sid] = {"disposition": "accepted_nonblocking_exception", "scope": scope, "freshAcquisition": False}

    reve = evidence(root, "g2-global-closure/residual-resolution-20261128.json")
    require(reve["decision"] == "user_accepts_REVE_as_non_blocking"
            and reve["acceptedNonblocking"] == 2 and reve["latestObserved"]["completeCollection"] is False,
            "the nonblocking REVE stream/national exception")
    for sid in ("ES:reve_stream", "ES:reve_national"):
        results[sid] = {"disposition": "accepted_nonblocking_exception", "scope": reve["policy"], "freshAcquisition": False}

    scoped = evidence(root, "g2-avia-shell-user-acceptance-46296338051.json")
    scoped_by_id = {row["sourceId"]: row for row in scoped["accepted"]}
    require(scoped["publication"] is False and len(scoped["accepted"]) == 2
            and set(scoped_by_id) == {"CH:avia_guest", "FR:shell_recharge_official"}
            and all(row["strictRenewalQualified"] is False for row in scoped["accepted"])
            and scoped_by_id["FR:shell_recharge_official"]["sessionFeeEur"] is None
            and scoped_by_id["CH:avia_guest"]["nationalEvse"] == scoped_by_id["CH:avia_guest"]["matched"],
            "the two exact scoped exceptions")
    for sid, row in scoped_by_id.items():
        results[sid] = {"disposition": "accepted_nonblocking_exception", "scope": row["decision"],
                        "artifactIds": [row["artifactId"]], "freshAcquisition": False}

    require(len(results) == 9 and set(results) <= set(sources), "the registered legacy flag scope")
    return results

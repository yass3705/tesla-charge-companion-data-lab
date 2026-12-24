#!/usr/bin/env python3
"""Isolated preserved Ze-Watt static/dynamic/company extraction and compilation."""

from __future__ import annotations

import argparse
import gzip
import json
import re
import hashlib
import shutil
import subprocess
from pathlib import Path

from v9_rebuild.electroverse import ROOT

EXTRACT = Path("scripts/zewatt/extract_zewatt_france.mjs")
COMPILE = Path("scripts/zewatt/compile_zewatt_v9_offers.mjs")
DATA = Path("data/zewatt/france/current/zewatt.json.gz")
SUMMARY = Path("data/zewatt/france/current/summary.json")
OFFERS = Path("v9-production-runtime/data/v9/france-zewatt-offers.json")


def validate_output(out: Path) -> dict:
    with gzip.open(out / DATA, "rt", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    summary = json.loads((out / SUMMARY).read_text(encoding="utf-8"))
    offers = json.loads((out / OFFERS).read_text(encoding="utf-8"))
    stations = snapshot.get("stations")
    rows = offers.get("directOffers")
    if (snapshot.get("schemaVersion") != 1 or snapshot.get("country") != "FR"
            or snapshot.get("network") != "Ze-Watt" or snapshot.get("summary") != summary
            or not isinstance(stations, list) or summary.get("uniqueSerials") != len(stations)
            or summary.get("companyErrors") or any(row.get("ok") is not True for row in stations)
            or offers.get("country") != "FR" or offers.get("mode") != "verified_zewatt_direct"
            or not isinstance(rows, list)):
        raise ValueError("Ze-Watt source or technical collection invalid")
    serials = [row.get("serial") for row in stations]
    if len(serials) != len(set(serials)) or any(not serial for serial in serials):
        raise ValueError("Ze-Watt station serial collision")
    eligible = {evse.get("idPdcItinerance") for row in stations
                if row.get("visitorStripe") is True and row.get("hasPositivePrice") is True
                for evse in ((row.get("static") or {}).get("evses") or []) if evse.get("idPdcItinerance")}
    ids = [evse for offer in rows for evse in offer.get("evseIds", [])]
    if (set(ids) != eligible or len(ids) != len(set(ids))
            or any(offer.get("verifiedScope") != "exact_evse" or offer.get("directOperatorOnly") is not True
                   or offer.get("metadata", {}).get("visitorStripeRequired") is not True
                   or not offer.get("pricing") for offer in rows)
            or (offers.get("sourceEvidence") or {}).get("exactEvseIds") != len(eligible)):
        raise ValueError("Ze-Watt exact EVSE compilation mismatch")
    return offers


def retain_diagnostic(out: Path, result=None, failure_kind="collection_validation"):
    # Only business-normalized successful station rows, never raw failure body.
    d={"source":"FR:zewatt","mode":"review_only","publication":False,"failureKind":failure_kind}
    if result is not None:
        stops=re.findall(r"^TCC_ZEWATT_STOP=(\d+):(\d+|unknown)$",getattr(result,"stdout","") or "",re.M)
        if len(stops)==1:
            d["providerStop"]={"status":int(stops[0][0]),"retryAfterSeconds":None if stops[0][1]=="unknown" else int(stops[0][1])}
    try:
        snap=json.loads(gzip.decompress((out/DATA).read_bytes()))
        s=snap["summary"];rows=snap["stations"]
        if snap["schemaVersion"]!=1 or snap["country"]!="FR" or snap["network"]!="Ze-Watt" or not isinstance(rows,list):raise ValueError("partial shape")
        d["counts"]={k:s.get(k) for k in ("uniqueSerials","companyOk","companyErrors","companyNotAttempted","directGuestStations","unresolvedStaticRows")}
        d["companyErrorStatuses"]=s.get("companyErrorStatuses") or {}
        if s.get("providerStop"):d["providerStop"]=s["providerStop"]
        ids=[r.get("serial") for r in rows];good=[r for r in rows if r.get("ok") is True]
        if len(ids)!=len(set(ids)) or not all(ids):raise ValueError("partial serial collision")
        # Use explicit allowlist; no raw provider response or unresolved source rows.
        clean=[]
        for r in good:
            clean.append({k:r[k] for k in ("serial","ok","http","name","visitorStripe","visitorGireve","priceTtcText","priceMinEur","normalizedPrice","hasPositivePrice","static","dynamic","connectors") if k in r})
        data={"mode":"review_only","publication":False,"country":"FR","generatedAt":snap["generatedAt"],"complete":False,"stations":clean}
        target=out/"zewatt-partial-review.json.gz";target.write_bytes(gzip.compress(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode(),mtime=0))
        d["checkpointSha256"]=hashlib.sha256(target.read_bytes()).hexdigest();d["verifiedObservationRows"]=len(clean)
    except (OSError,ValueError,KeyError,TypeError):
        pass
    (out/"zewatt-diagnostic.json").write_text(json.dumps(d,sort_keys=True)+"\n")

def run(out: Path, *, runner=subprocess.run) -> None:
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("Ze-Watt workspace must be off checkout")
    for script in (EXTRACT, COMPILE):
        target = out / script
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / script, target)
    commands = (["node", str(out / EXTRACT), "--concurrency", "4", "--out", str(out / DATA),
                 "--summary", str(out / SUMMARY)],
                ["node", str(out / COMPILE), "--snapshot", str(out / DATA), "--out", str(out / OFFERS)])
    for command in commands:
        result = runner(command, cwd=out, capture_output=True, text=True, timeout=3600, check=False)
        if result.returncode:
            retain_diagnostic(out,result,"collector_exit_nonzero")
            raise RuntimeError("Historical Ze-Watt method failed")
    try:
        validate_output(out)
    except (ValueError,OSError,KeyError,TypeError):
        retain_diagnostic(out,result,"collection_validation")
        raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.out)


if __name__ == "__main__":
    main()

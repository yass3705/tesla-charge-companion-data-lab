#!/usr/bin/env python3
"""Run the preserved France Electra platform builder in an isolated directory."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from v9_rebuild.electroverse import ROOT

OUTPUT = Path("data/platforms/electra/france")
NATIONAL = Path("data/national/france-irve-static-v9/all.json.gz")
ASSOCIATIONS = Path("data/platforms/electra/irve-associations-batch-01.json")
ASSOCIATION_DIR = Path("data/platforms/electra/irve-association-batches")
VERIFIED = Path("data/platforms/electra/verified-app-evse-tariff-map.json")
SCRIPT = Path("scripts/electra_france_platform_snapshot.mjs")


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_review_checkpoint(path: Path) -> dict:
    """Check a provisional acquisition checkpoint, never an import candidate."""
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        data = json.load(stream)
    coverage = data.get("coverage") or {}
    locations = data.get("locations")
    offsets = coverage.get("completedOffsets")
    read, expected = coverage.get("pagesRead"), coverage.get("pagesExpected")
    if (data.get("schemaVersion") != 1 or data.get("country") != "FR"
            or data.get("mode") != "partial_non_publishable"
            or not isinstance(locations, list)
            or not isinstance(offsets, list)
            or type(read) is not int or type(expected) is not int
            or expected < read or not read or len(offsets) != read
            or any(type(x) is not int or x < 0 or x % 100 for x in offsets)
            or len(set(offsets)) != read):
        raise ValueError("Invalid Electra provisional checkpoint")
    seen = set()
    for location in locations:
        identity = location.get("id")
        key = str(identity).strip() if isinstance(identity, (str, int)) and not isinstance(identity, bool) else ""
        if (not key or key in seen or location.get("country") != "FR"
                or not any(re.search(r"combo|ccs|type.?2|schuko", str(v), re.I) for v in location.get("connectorTypes") or [])):
            raise ValueError("Invalid location in Electra provisional checkpoint")
        seen.add(key)
    fields = ("initialTotal", "minObserved", "maxObserved", "terminalTotal", "uniqueLocations", "duplicates")
    values = [coverage.get(k) for k in fields]
    small = False
    if all(type(v) is int and v >= 0 for v in values):
        initial, low, high, terminal, unique, duplicates = values
        drift = max(2, (initial + 999) // 1000)
        small = (data.get("checkpointReason") == "identity_drift_partial"
                 and read == expected == max(1, (high+99)//100)
                 and sorted(offsets) == list(range(0, expected*100, 100))
                 and low <= initial <= high and low <= terminal <= high
                 and abs(low-initial) <= drift and abs(high-initial) <= drift
                 and duplicates <= drift and abs(unique-terminal) <= drift
                 and (duplicates > 0 or unique != terminal))
    return {"sha256": _digest(path), "locationCount": len(locations), "pagesRead": read,
            "pagesExpected": expected, "smallIdentityDrift": small,
            "checkpointReason": data.get("checkpointReason") if data.get("checkpointReason") in {
                "in_progress", "collection_deadline", "coverage_incomplete", "identity_drift_partial",
                "provider_refusal", "collection_finished_unvalidated"} else "unknown"}


def validate_output(out: Path) -> dict:
    folder = out / OUTPUT
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("schemaVersion") != 1
            or manifest.get("dataset") != "electra-france-platform-national-evse-overlay"
            or manifest.get("country") != "FR"):
        raise ValueError("Electra France manifest contract invalid")
    from v9_rebuild.electra_quarantine import verify
    verify(folder, manifest)
    source = manifest.get("source") or {}
    total = source.get("globalTotalCount")
    pages = source.get("totalPages")
    if (not isinstance(total, int) or total < 0 or not isinstance(pages, int)
            or pages != (total + 99) // 100):
        raise ValueError("Electra France pagination contract invalid")
    coverage = source.get("coverage")
    if coverage is not None:
        values = [coverage.get(k) for k in ("initialTotal", "minObserved", "maxObserved", "terminalTotal", "uniqueLocations", "pagesRead", "maxDrift")]
        if not all(type(v) is int and v >= 0 for v in values):
            raise ValueError("Electra France coverage proof missing counts")
        initial, low, high, terminal, unique, read, drift = values
        if not (low <= initial <= high and low <= terminal <= high
                and terminal == unique == total
                and read == max(1, (high + 99) // 100)
                and drift == max(2, (initial + 999) // 1000)
                and abs(high - initial) <= drift and abs(low - initial) <= drift
                and coverage.get("mode") == ("stable" if low == high else "reconciled")):
            raise ValueError("Electra France coverage proof invalid")
    tiles = manifest.get("tiles")
    archive = manifest.get("sourceArchive") or {}
    stats = manifest.get("stats") or {}
    if (not isinstance(tiles, list) or manifest.get("tileCount") != len(tiles)
            or archive.get("file") != "source-locations.json.gz"):
        raise ValueError("Electra France output files missing")
    with gzip.open(folder / archive["file"], "rt", encoding="utf-8") as stream:
        raw = json.load(stream)
    if (_digest(folder / archive["file"]) != archive.get("sha256")
            or not isinstance(raw.get("locations"), list)
            or raw.get("country") != "FR"
            or len(raw["locations"]) != archive.get("locationCount")
            or sum(len(loc.get("evses") or []) for loc in raw["locations"]) != archive.get("evseCount")
            or stats.get("sourceLocationCount") != len(raw["locations"])):
        raise ValueError("Electra France source archive invalid")
    seen_tiles, seen_offers = set(), set()
    for tile in tiles:
        name = tile.get("file")
        if not isinstance(name, str) or Path(name).name != name or name in seen_tiles:
            raise ValueError("Electra France duplicate or unsafe tile")
        seen_tiles.add(name)
        path = folder / name
        if path.stat().st_size != tile.get("bytes") or _digest(path) != tile.get("sha256"):
            raise ValueError("Electra France tile digest invalid")
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            payload = json.load(stream)
        offers = payload.get("emspOffers")
        if payload.get("country") != "FR" or not isinstance(offers, list) or len(offers) != tile.get("count"):
            raise ValueError("Electra France tile count invalid")
        for offer in offers:
            identity = offer.get("id")
            evse_ids = offer.get("evseIds")
            if (not identity or identity in seen_offers or not isinstance(evse_ids, list)
                    or len(evse_ids) != 1 or offer.get("provider") != "Electra"
                    or offer.get("metadata", {}).get("verifiedScope") != "exact_evse"):
                raise ValueError("Electra France offer scope invalid")
            seen_offers.add(identity)
    if stats.get("publishedOffers") != len(seen_offers):
        raise ValueError("Electra France offer count mismatch")
    with gzip.open(folder / "residuals.json.gz", "rt", encoding="utf-8") as stream:
        residuals = json.load(stream)
    if residuals.get("country") != "FR" or not isinstance(residuals.get("locations"), list):
        raise ValueError("Electra France residual archive invalid")
    return manifest


def run(out: Path, *, runner=subprocess.run) -> None:
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("Electra France builder must run outside checkout")
    for relative in (NATIONAL, ASSOCIATIONS, VERIFIED, SCRIPT):
        target = out / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    if (ROOT / ASSOCIATION_DIR).is_dir():
        shutil.copytree(ROOT / ASSOCIATION_DIR, out / ASSOCIATION_DIR, dirs_exist_ok=True)
    checkpoint = out / OUTPUT / "partial-source-locations.json.gz"
    target = out / "electra-diagnostic.json"
    try:
        result = runner(["node", str(out / SCRIPT), str(out / OUTPUT), str(out / NATIONAL),
                         str(out / ASSOCIATIONS), str(out / ASSOCIATION_DIR), str(out / VERIFIED)],
                        cwd=out, capture_output=True, text=True, timeout=4620, check=False)
    except subprocess.TimeoutExpired as exc:
        # The acquisition deadline should fire first. Keep a safe independent
        # diagnostic and the last atomic checkpoint if the child is forcibly killed.
        diagnostic = {"source": "FR:electra_platform", "status": "failed",
                      "phase": "historical_builder", "failureCategory": "electra_wrapper_deadline"}
        try:
            diagnostic["provisionalCheckpoint"] = validate_review_checkpoint(checkpoint)
        except (ValueError, KeyError, TypeError, OSError, AttributeError):
            pass
        target.write_text(json.dumps(diagnostic) + "\n")
        print("TCC_ELECTRA_FAILURE=electra_wrapper_deadline", file=sys.stderr, flush=True)
        raise RuntimeError("Electra process timeout; sanitized diagnostic retained") from exc
    diagnostic = {"source": "FR:electra_platform", "returncode": result.returncode,
                  "status": "unvalidated", "phase": "historical_builder"}
    # Only known numeric diagnostics leave the subprocess. Never serialize a
    # response body, URL query, environment or arbitrary provider error text.
    stderr = getattr(result, "stderr", "") or ""
    for label, pattern in [("failedPages", r"Electra extraction has (\d+) failed pages"),
                           ("incompletePageOffset", r"Incomplete Electra page at (\d+)")]:
        found = re.search(pattern, stderr)
        if found: diagnostic[label] = int(found.group(1))
    retry = re.search(r"^TCC_ELECTRA_RETRY_AFTER_SECONDS=([0-9]{1,15})$", stderr, re.MULTILINE)
    if retry:
        diagnostic["retryAfterSeconds"] = int(retry.group(1))
    categories = "(electra_rate_limited|electra_access_denied|electra_transport_error|electra_transport_timeout|electra_pagination_total|electra_page_incomplete|electra_page_failed|electra_source_shape|electra_invalid_json|electra_graphql_error|electra_duplicate_offset|electra_invalid_identity|electra_duplicate_location|electra_coverage_gap|electra_collection_deadline|electra_wrapper_deadline|electra_identity_drift_partial)"
    census = {}
    for category, status, count in re.findall(
            rf"^TCC_ELECTRA_CENSUS={categories}:(0|[1-5][0-9][0-9]):([1-9][0-9]{{0,8}})$",
            stderr, re.MULTILINE):
        key = f"{category}:{status}"
        if key in census:
            census = {}
            break
        census[key] = int(count)
    if census:
        diagnostic["failureCensus"] = census
    coverage = re.findall(r"^TCC_ELECTRA_COVERAGE=([0-9]{1,12}):([0-9]{1,12}):([0-9]{1,12}):([0-9]{1,12}):([0-9]{1,12}):([0-9]{1,12}):([0-9]{1,12})$", stderr, re.MULTILINE)
    if len(coverage) == 1:
        diagnostic["coverageCounts"] = dict(zip(
            ("initialTotal", "minObserved", "maxObserved", "terminalTotal", "uniqueLocations", "pagesRead", "pagesExpected"),
            map(int, coverage[0])))
    terminal = re.findall(rf"^TCC_ELECTRA_FAILURE={categories}$", stderr, re.MULTILINE)
    if len(terminal) == 1:
        diagnostic["failureCategory"] = terminal[0]
        print("TCC_ELECTRA_FAILURE=" + terminal[0], file=sys.stderr, flush=True)
    refusal = re.search(r"^TCC_ELECTRA_FAILURE=(electra_rate_limited|electra_access_denied)$", stderr, re.MULTILINE)
    if refusal:
        diagnostic["providerRefusal"] = refusal.group(1)
    progress = re.findall(r"Electra (\d+)/(\d+), FR=(\d+), failures=(\d+)", getattr(result, "stdout", "") or "")
    if progress: diagnostic["lastProgress"] = list(map(int, progress[-1]))
    try:
        diagnostic["provisionalCheckpoint"] = validate_review_checkpoint(checkpoint)
    except (ValueError, KeyError, TypeError, OSError, AttributeError):
        pass
    target.write_text(json.dumps(diagnostic) + "\n")
    if result.returncode:
        raise RuntimeError("Historical Electra France builder failed; sanitized diagnostic retained")
    from v9_rebuild.electra_quarantine import isolate
    try:
        isolate(out / OUTPUT)
        validate_output(out)
    except (ValueError, OSError, KeyError, TypeError):
        diagnostic.update(phase="technical_validation", status="failed")
        target.write_text(json.dumps(diagnostic) + "\n")
        raise
    checkpoint.unlink(missing_ok=True)
    diagnostic.pop("provisionalCheckpoint", None)
    diagnostic.update(phase="technical_validation", status="validated")
    target.write_text(json.dumps(diagnostic) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    run(parser.parse_args().out)


if __name__ == "__main__":
    main()

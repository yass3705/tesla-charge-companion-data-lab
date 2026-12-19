#!/usr/bin/env python3
"""Read-only Electra IRVE residual audit. Never emits runtime offers."""
import argparse
import collections
import gzip
import json
import math
import re
import unicodedata
import zipfile
from pathlib import Path


def pdc(value):
    v = unicodedata.normalize("NFKC", value or "").upper()
    return re.sub(r"[ *-]", "", v) if re.fullmatch(r"[A-Z0-9 *-]+", v) else ""


def grid(row):
    tariffs = row.get("chargeTariffs") or []
    if len(tariffs) != 1 or tariffs[0].get("currency") != "EUR":
        return False
    elements = tariffs[0].get("elements") or []
    if len(elements) != 1 or elements[0].get("restrictions") not in (None, {}):
        return False
    parts = elements[0].get("priceComponents") or []
    if len(parts) != 1 or parts[0].get("type") != "ENERGY":
        return False
    price = parts[0].get("price")
    return type(price) in (int, float) and math.isfinite(price) and price > 0


def audit(national, locations, residuals):
    stations = collections.defaultdict(set)
    for row in national:
        for lane in row[8] or []:
            if len(lane) > 6 and isinstance(lane[6], list):
                for actual in lane[6]:
                    if code := pdc(actual):
                        stations[code].add(row[0])
    raw = collections.defaultdict(list)
    by_code = collections.defaultdict(list)
    for row in locations:
        if row.get("country") != "FR":
            continue
        raw[row["id"]].append(row)
        for evse in row.get("evses", []):
            if code := pdc(evse.get("evseId")):
                by_code[code].append((row["id"], evse.get("evseId")))
    counts = collections.Counter()
    report = []
    seen = set()
    for row in residuals:
        if row.get("reason") != "no_national_evse":
            continue
        lid = row["electraLocationId"]
        for evse in row.get("evses", []):
            code = pdc(evse.get("evseId"))
            if not code or (lid, code) in seen:
                continue
            seen.add((lid, code))
            targets = stations[code]
            if not targets:
                state = "not_in_current_irve"
            elif len(targets) > 1:
                state = "ambiguous_irve_station"
            elif len(raw[lid]) != 1 or by_code[code] != [(lid, evse.get("evseId"))]:
                state = "ambiguous_raw_identity"
            elif not grid(raw[lid][0]):
                state = "tariff_not_qualified"
            else:
                state = "candidate_requires_site_and_connector_proof"
            counts[state] += 1
            if state.startswith("candidate_"):
                report.append({"pdc": code, "station": next(iter(targets)), "electraLocationId": lid})
    return {"publicationAllowed": False, "countsByLocationAndPdc": dict(counts),
            "candidates": sorted(report, key=lambda x: (x["pdc"], x["electraLocationId"]))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("irve", type=Path, help="Verified current France runtime all.json.gz")
    args = parser.parse_args()
    with zipfile.ZipFile(args.archive) as z:
        def read(name):
            entry, = [p for p in z.namelist() if p.endswith("/" + name)]
            with z.open(entry) as archive_member, gzip.open(archive_member) as source:
                return json.load(source)["locations"]
        with gzip.open(args.irve) as irve:
            result = audit(json.load(irve), read("source-locations.json.gz"), read("residuals.json.gz"))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

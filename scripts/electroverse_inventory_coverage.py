#!/usr/bin/env python3
"""Measure observable provider coverage, independently of IRVE and tariff admission."""
from argparse import ArgumentParser
from collections import Counter
import hashlib
import json
from pathlib import Path
import zipfile


def id_set(values):
    rows = [str(x) for x in values]
    if len(set(rows)) != len(rows) or any(not x or x == "None" for x in rows):
        raise ValueError("invalid or duplicate provider identity")
    return set(rows)


def coverage(inventory, mapped, cache, failures=(), witnesses=()):
    by_tile = set().union(*(id_set(t["ids"]) for t in inventory["tiles"].values()))
    inv = id_set(inventory["allIds"])
    if inv != by_tile or len(inventory["tiles"]) != inventory["tileCount"]:
        raise ValueError("inventory index disagrees with tile IDs")
    mapped = id_set(m["electroverseLocationPk"] for m in mapped)
    if any(str(row.get("electroverseLocationPk")) != k for k, row in cache.items()):
        raise ValueError("cache entry key and provider identity disagree")
    failure_ids = {str(r["pk"]) for r in failures}
    overlap = inv & cache.keys()
    variants = Counter()
    physical_refs = set()
    for pk in overlap:
        points = (cache[pk].get("tariff") or {}).get("evses") or []
        if not points:
            variants["locations_without_evse"] += 1
        for e in points:
            variants["evse_rows"] += 1
            r = e.get("physicalReference")
            if r:
                variants["evse_rows_with_reference"] += 1
                physical_refs.add(r)
            if e.get("connectors"):
                variants["evse_rows_with_connectors"] += 1
            variants["connector_rows"] += len(e.get("connectors") or [])
    def state(pk):
        if pk in overlap:
            return "detail_cached"
        if pk in failure_ids:
            return "attempt_failed_or_deferred"
        if pk in mapped:
            return "mapped_without_cached_detail"
        return "raw_only_without_cached_detail"
    steps = Counter(state(pk) for pk in inv)
    treatments = {k: {"in_inventory": k in inv, "in_existing_match_list": k in mapped,
                      "in_detail_cache": k in cache, "detail_state": state(k) if k in inv else "not_in_inventory"}
                  for k in witnesses}
    return {
        "inventory_generated_at": inventory["generatedAt"],
        "tile_count": inventory["tileCount"],
        "tiles_carried_forward": sum(t.get("carriedForward") is True for t in inventory["tiles"].values()),
        "inventory_location_ids": len(inv),
        "cached_locations_not_in_inventory": len(cache.keys() - inv),
        "inventory_not_in_match_list": len(inv - mapped),
        "inventory_by_detail_stage": dict(steps),
        "cached_detail_stats_in_inventory": dict(variants),
        "distinct_physical_reference_strings_in_cache_overlap": len(physical_refs),
        "raw_reference_witnesses": treatments,
        "labeled_full_tariff_collection": False,
        "publication_or_tariff_admission": False,
    }


def audit(archive, expected, witnesses=()):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError("unverified archive")
    with zipfile.ZipFile(archive) as z:
        def get(suffix):
            (item,) = (m for m in z.namelist() if m.endswith(suffix))
            return json.loads(z.read(item))
        inv = get("/inventory/france-current.json")
        mapping = get("/irve_location_mapping.json")["mappings"]
        manifest = get("/tariff_cache/manifest.json")
        shards = manifest["shards"]
        if len(shards) != 128 or len({s["file"] for s in shards}) != 128:
            raise ValueError("cache manifest must list 128 unique shards")
        cache = {}
        for record in shards:
            rows = get("/tariff_cache/" + record["file"])["stations"]
            if len(rows) != record["count"] or cache.keys() & rows.keys():
                raise ValueError("shard count or identity mismatch")
            cache.update(rows)
        if len(cache) != manifest["totalStations"]:
            raise ValueError("cache total disagrees with manifest")
        failures = get("/electroverse/hybrid-refresh-failures.json")["failures"]
        return coverage(inv, mapping, cache, failures, witnesses)


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("sha256")
    p.add_argument("--witness", action="append", default=[])
    a = p.parse_args()
    print(json.dumps(audit(a.archive, a.sha256, a.witness), sort_keys=True))

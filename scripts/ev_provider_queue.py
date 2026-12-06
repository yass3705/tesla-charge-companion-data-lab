"""Offline construction of the provider-first Electroverse inventory queue."""
import argparse
import hashlib
import json
import re
from pathlib import Path

PROVIDER_ID = re.compile(r"[0-9]{1,20}\Z")
TILE_ID = re.compile(r"[0-9]+/[0-9]+/[0-9]+\Z")


def require(ok, code):
    if not ok:
        raise ValueError(code)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def build(inventory, expected_tiles, size=100):
    require(inventory.get("version") == 2 and inventory.get("scope") == "provider_inventory_before_irve",
            "provider_inventory_v2_required")
    require(isinstance(size, int) and not isinstance(size, bool) and 1 <= size <= 1000, "queue_partition_size")
    require(isinstance(expected_tiles, list) and bool(expected_tiles)
            and all(isinstance(k, str) and TILE_ID.fullmatch(k) for k in expected_tiles)
            and len(set(expected_tiles)) == len(expected_tiles), "expected_tile_contract")
    tiles = inventory.get("tiles")
    require(isinstance(tiles, dict) and set(tiles) == set(expected_tiles)
            and inventory.get("tileCount") == len(tiles), "inventory_tile_coverage")
    positions = {}
    for key, tile in sorted(tiles.items()):
        require(isinstance(tile, dict) and not tile.get("carriedForward"), "unverified_tile")
        require("/".join(str(tile.get(k)) for k in ("z", "x", "y")) == key, "tile_identity")
        ids, points = tile.get("ids"), tile.get("pointFeatures")
        require(isinstance(ids, list) and all(isinstance(i, str) and PROVIDER_ID.fullmatch(i) for i in ids)
                and len(set(ids)) == len(ids), "invalid_or_duplicate_tile_id")
        require(isinstance(points, list) and len(ids) == len(points), "tile_point_coverage")
        for pk, point in zip(ids, points):
            require(isinstance(point, list) and len(point) == 3 and pk == point[0], "tile_point_identity")
            lat, lon = point[1:]
            require((lat is None and lon is None)
                    or (type(lat) in (float, int) and type(lon) in (float, int)
                        and -90 <= lat <= 90 and -180 <= lon <= 180), "tile_point_coordinates")
            coords = positions.setdefault(pk, set())
            if lat is not None:
                coords.add((lat, lon))
    supplied = inventory.get("allIds")
    require(isinstance(supplied, list) and all(isinstance(i, str) and PROVIDER_ID.fullmatch(i) for i in supplied)
            and len(set(supplied)) == len(supplied) and set(supplied) == set(positions), "inventory_id_coverage")
    require(isinstance(inventory.get("generatedAt"), str) and bool(inventory["generatedAt"]), "inventory_generation_missing")
    ordered = sorted(positions)
    shards = [ordered[i:i + size] for i in range(0, len(ordered), size)]
    batches = [{"index": j, "count": len(ids), "sha256": digest(canonical(ids))} for j, ids in enumerate(shards)]
    summary = {
        "scope": "provider_candidates_before_irve",
        "generatedAt": inventory["generatedAt"],
        "tileCount": len(tiles),
        "providerCandidates": len(ordered),
        "coordinatesUnknown": sum(not p for p in positions.values()),
        "coordinatesConflicting": sum(len(p) > 1 for p in positions.values()),
        "nationalCoverageValidated": False,
        "detailsVerifiedByPlan": 0,
        "publication": False,
        "inventorySha256": digest(canonical(inventory)),
        "tilesSha256": digest(canonical(sorted(tiles))),
        "batches": batches,
    }
    return summary, shards


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--expected-tiles", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    summary, shards = build(json.loads(args.inventory.read_bytes()), json.loads(args.expected_tiles.read_bytes()))
    args.out.mkdir(parents=True, exist_ok=False)
    for i, ids in enumerate(shards):
        (args.out / f"part-{i:06}.json").write_bytes(canonical(ids))
    (args.out / "manifest.json").write_bytes(canonical(summary) + b"\n")


if __name__ == "__main__":
    main()

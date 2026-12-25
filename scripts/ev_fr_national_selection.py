"""Supplier sites strictly inside metropolitan France, Corsica included, from one complete inventory.

Same rule and same Etalab 2024 contour as the first national generation (41,280 sites). Sites within 0.005 degree of the
simplified border, without one certain position, or outside, are left out. usage: selection.py RAW_JSON REGIONS_GEOJSON
"""
import hashlib, json, math, sys
from shapely import unary_union, make_valid
from shapely.geometry import shape, Point
from shapely.prepared import prep

GEOMETRY = "4a9c47a3c13173113d2dd690fb3df22f22057d6363fb9aad9147e0973ee90fe6"
REGIONS = {"11", "24", "27", "28", "32", "44", "52", "53", "75", "76", "84", "93", "94"}


def interior(regions):
    found = {str(f["properties"]["code"]): f for f in regions["features"] if str(f["properties"]["code"]) in REGIONS}
    if set(found) != REGIONS:
        raise ValueError("regions")
    inner = prep(unary_union([make_valid(shape(f["geometry"])) for f in found.values()]).buffer(-.005))
    if not (inner.covers(Point(2.35, 48.85)) and inner.covers(Point(9.15, 42.31))) or inner.covers(Point(4.35, 50.85)) or inner.covers(Point(6.14, 46.2)):
        raise ValueError("contour")
    return inner


def positions(inventory):
    known, unsure = {}, set()
    for tile in inventory["tiles"].values():
        seen = set()
        for ident, lat, lon in tile["pointFeatures"]:
            seen.add(ident)
            if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (lat, lon)) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                unsure.add(ident)
                continue
            if known.setdefault(ident, (lon, lat)) != (lon, lat):
                unsure.add(ident)
        unsure.update(set(tile["ids"]) - seen)
        if tile["positionConflictCount"]:
            unsure.update(tile["ids"])
    return {i: p for i, p in known.items() if i not in unsure}


def select(inventory, regions):
    inner, offered = interior(regions), set(inventory["allIds"])
    return sorted(i for i, p in positions(inventory).items() if i in offered and inner.covers(Point(p)))


if __name__ == "__main__":
    raw, contour = sys.argv[1:]
    body = open(contour, "rb").read()
    if hashlib.sha256(body).hexdigest() != GEOMETRY:
        raise SystemExit("contour changed")
    print(json.dumps({"selected": select(json.load(open(raw))["inventory"], json.loads(body)), "geometryPin": GEOMETRY}))

#!/usr/bin/env python3
"""Build the compact TCC France static IRVE bundle from the current national CSV."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

SOURCE_URL = "https://proxy.transport.data.gouv.fr/resource/consolidation-transport-irve-statique"
TILE_DEGREES = 0.5
YES = {"1", "true", "t", "yes", "oui", "vrai", "x"}

ALLOWED_CONNECTORS = (
    ("prise_type_ef", "EF"),
    ("prise_type_2", "Type 2"),
    ("prise_type_combo_ccs", "CCS"),
)


def supported_connectors(row):
    """Strict TCC scope: domestic E/F, Type 2, CCS only.

    Deliberately excludes CHAdeMO, Type 3C, other and unknown connectors.
    If a PDC offers CCS + CHAdeMO, preserve the CCS part only.
    """
    return [label for col, label in ALLOWED_CONNECTORS if enabled(get(row, col))]



def key(value):
    value = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", value)


def get(row, *names):
    for name in names:
        value = row.get(key(name))
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def number(value):
    if value is None:
        return None
    raw = re.sub(r"[^0-9,.-]", "", str(value).replace("\u00a0", ""))
    if not raw:
        return None
    if "," in raw and "." not in raw:
        raw = raw.replace(",", ".")
    try:
        result = float(raw)
        return result if math.isfinite(result) else None
    except ValueError:
        return None


def enabled(value):
    return str(value or "").strip().lower() in YES


# Metropolitan France, Antilles, Guyane, Réunion, Mayotte, Saint-Pierre-et-Miquelon, New Caledonia, Polynesia: latitudes, then longitudes.
FRENCH_AREAS = ((41, 51.6, -5.6, 9.8), (14.3, 18.2, -63.2, -60.7), (2, 6, -55, -51), (-21.5, -20.8, 55.1, 55.9), (-13.1, -12.5, 44.9, 45.4),
                (46.6, 47.2, -56.6, -56.1), (-23, -19, 163, 168.5), (-28, -7, -155, -134))


def coordinates(row):
    """Some operators declare the latitude in place of the longitude: turned round only when that alone gives a place in France."""
    found = declared_coordinates(row)
    french = lambda lat, lon: any(a <= lat <= b and c <= lon <= d for a, b, c, d in FRENCH_AREAS)
    return found[::-1] if found and not french(*found) and french(*found[::-1]) else found


def declared_coordinates(row):
    lat = number(get(row, "latitude"))
    lon = number(get(row, "longitude"))
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
        return round(lat, 6), round(lon, 6)
    raw = get(row, "coordonneesXY", "coordonnees", "coordinates")
    if not raw:
        return None
    # Support GeoJSON-like objects, POINT(lon lat), and comma/semicolon separated pairs.
    low = raw.lower()
    mlat = re.search(r'"lat(?:itude)?"\s*:\s*(-?\d+(?:[.,]\d+)?)', low)
    mlon = re.search(r'"(?:lon|lng|longitude)"\s*:\s*(-?\d+(?:[.,]\d+)?)', low)
    if mlat and mlon:
        a, b = number(mlat.group(1)), number(mlon.group(1))
        if a is not None and b is not None:
            return round(a, 6), round(b, 6)
    nums = [number(x) for x in re.findall(r"-?\d+(?:[.,]\d+)?", raw)]
    nums = [x for x in nums if x is not None]
    if len(nums) < 2:
        return None
    a, b = nums[0], nums[1]
    # Metropolitan France and overseas France conventions; prefer the plausible lat/lon order.
    if -90 <= b <= 90 and -180 <= a <= 180 and (abs(a) > 20 or abs(b) > 20):
        lat, lon = b, a
    elif -90 <= a <= 90 and -180 <= b <= 180:
        lat, lon = a, b
    else:
        return None
    return round(lat, 6), round(lon, 6)


def power_label(value):
    return str(int(value)) if float(value).is_integer() else str(value).rstrip("0").rstrip(".")


DAYS = {name: day for day, names in enumerate(("su sun di dim dimanche", "mo mon lu lun lundi", "tu tue ma mar mardi", "we wed me mer mercredi",
                                               "th thu je jeu jeudi", "fr fri ve ven vendredi", "sa sat sam samedi")) for name in names.split()}
DAY = r"(?:" + "|".join(sorted(DAYS, key=len, reverse=True)) + r")\b\.?"
SPAN = re.compile(r"(\d{1,2})[:h](\d{2})\s*-\s*(\d{1,2})[:h](\d{2})")
WHOLE_WEEK = [[day, "00:00", "24:00"] for day in range(7)]


def hours_value(raw):
    """Opening hours as [[day, from, to], ...], Sunday = 0. 0: not said, or not said clearly; nothing is guessed."""
    text = re.sub(r"\s+", " ", str(raw or "")).strip().lower()
    if not text:
        return 0
    if any(token in text for token in ("24/7", "24h/24", "24 h/24", "24/24")):
        return [list(x) for x in WHOLE_WEEK]
    week, current, waiting = {day: [] for day in range(7)}, None, []
    for part in re.split(r"\s*[,;]\s*", text.strip(" ,;")):
        if re.fullmatch(r"ph(?: off)?", part):
            continue  # Public holidays: no day of the week says anything about them.
        named = re.match(rf"({DAY})(?:\s*-\s*({DAY}))?\s*", part)
        if named:
            first, last = (DAYS[d.rstrip(".")] if d else None for d in named.groups())
            days = [first] if last is None else [(first + n) % 7 for n in range((last - first) % 7 + 1)]
            current, part = waiting + days, part[named.end():]
            if not part:
                waiting = current  # "Mo, Tu 08:00-12:00"
                continue
            waiting = []
        elif waiting:
            return 0
        if part in ("off", "closed", "fermé") and named:
            continue
        span = SPAN.fullmatch(part)
        if not span:
            return 0
        a, b, c, d = map(int, span.groups())
        start, end = a * 60 + b, c * 60 + d
        # "00:00-00:00" is written for closed days as well as for whole ones.
        if start == end or start >= 1440 or end > 1440 or b > 59 or d > 59:
            return 0
        end = 1440 if end == 0 or end >= 1435 else end
        for day in range(7) if current is None else current:
            if end > start:
                week[day].append((start, end))
            else:
                week[day].append((start, 1440))
                week[(day + 1) % 7].append((0, end))
    if waiting:
        return 0
    rows = []
    for day, spans in week.items():
        joined = []
        for start, end in sorted(spans):
            if joined and start <= joined[-1][1]:
                joined[-1][1] = max(joined[-1][1], end)
            else:
                joined.append([start, end])
        rows += [[day, *(f"{m // 60:02d}:{m % 60:02d}" for m in span)] for span in joined]
    return rows or 0


def lidl_week(station_id, hours):
    """Lidl's own days. Its register rows of November 2026 are written one day late: the Sunday morning on Monday, a whole
    Sunday, a closed Sunday on Monday. Only that shape is moved back; the older rows, short on Sunday, are right."""
    if not station_id.startswith("FRLDL") or not hours:
        return hours
    days = {day: [span[1:] for span in hours if span[0] == day] for day in range(7)}
    ordinary = days[2]
    if ordinary and all(days[day] == ordinary for day in (0, 3, 4, 5, 6)) and (not days[1] or (len(days[1]) == 1 == len(ordinary)
            and days[1][0][0] == ordinary[0][0] and days[1][0][1] <= "13:00" < ordinary[0][1])):
        return [[day, *span] for day in range(7) for span in days[(day + 1) % 7]]
    return hours


def stable_gzip(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with path.open("wb") as fh:
        with gzip.GzipFile(filename="", mode="wb", fileobj=fh, compresslevel=9, mtime=0) as gz:
            gz.write(raw)
    return len(raw), path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest()


def tile_part(value):
    return str(value) if value >= 0 else "m" + str(abs(value))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--source-sha256", required=True)
    ap.add_argument("--source-bytes", required=True, type=int)
    ap.add_argument("--source-last-modified", default="")
    ap.add_argument("--source-retrieved-at", required=True)
    args = ap.parse_args()
    out = Path(args.out_dir)
    tiles_dir = out / "tiles"
    out.mkdir(parents=True, exist_ok=True)
    stations = {}
    source_rows = 0
    with open(args.input, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
        sample = fh.read(65536)
        fh.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(fh, dialect=dialect)
        if not reader.fieldnames:
            raise SystemExit("Static CSV has no header")
        normalized_headers = {key(name) for name in reader.fieldnames}
        if "idpd c itinerance".replace(" ", "") not in normalized_headers and "idpdcitinerance" not in normalized_headers:
            raise SystemExit(f"Static CSV does not contain id_pdc_itinerance; headers={reader.fieldnames[:20]}")
        for raw_row in reader:
            row = {key(name): value for name, value in raw_row.items() if name}
            source_rows += 1
            evse = get(row, "id_pdc_itinerance")
            if not evse:
                continue
            station_id = get(row, "id_station_itinerance", "id_station_local") or evse
            pos = coordinates(row)
            if pos is None:
                continue
            plug_types = supported_connectors(row)
            if not plug_types:
                continue  # Exclude unsupported CHAdeMO/Type 3C/unknown-only rows.
            station = stations.setdefault(station_id, {
                "id": station_id, "name": "", "address": "", "lat": pos[0], "lon": pos[1],
                "operator": "", "amenageur": "", "hours": [], "date": "", "declaredCount": 0,
                "evses": set(), "groups": {}
            })
            station["evses"].add(evse)
            station["name"] = station["name"] or get(row, "nom_station", "nom_enseigne") or station_id
            address = get(row, "adresse_station", "adresse")
            postal = get(row, "code_postal", "code_postal_station")
            city = get(row, "nom_commune", "commune")
            insee = get(row, "code_insee_commune", "code_insee")
            station["address"] = station["address"] or ", ".join(x for x in (address, " ".join(x for x in (postal, city) if x), insee) if x)
            station["operator"] = station["operator"] or get(row, "nom_operateur", "operateur", "nom_amenageur") or "AUTRE"
            station["amenageur"] = station["amenageur"] or get(row, "nom_amenageur", "nom_enseigne")
            opening = get(row, "horaires", "horaires_station")
            if opening not in station["hours"]:
                station["hours"].append(opening)
            station["date"] = max(station["date"], get(row, "date_maj", "date_mise_a_jour")[:10])
            count = number(get(row, "nbre_pdc", "nombre_pdc"))
            if count is not None:
                station["declaredCount"] = max(station["declaredCount"], int(count))
            kw = number(get(row, "puissance_nominale", "puissance"))
            if kw is None:
                kw = 0.0
            elif kw > 1000:
                kw /= 1000.0
            kw = round(kw, 1)
            for plug in plug_types:
                kind = "DC" if plug == "CCS" else "AC"
                group_key = (kind, kw, plug)
                group = station["groups"].setdefault(group_key, set())
                group.add(evse)
    valid_stations = []
    opening_counts, unread = Counter(), Counter()
    all_evse = set()
    tiled = defaultdict(list)
    for station in stations.values():
        if not station["evses"]:
            continue
        all_evse.update(station["evses"])
        groups = []
        for ordinal, (gkey, ids) in enumerate(sorted(station["groups"].items(), key=lambda item: (item[0][0], item[0][1], item[0][2]))):
            kind, kw, plug = gkey
            kw_text = power_label(kw)
            suffix = kw_text.replace(".", "_")
            label = f"IRVE · {kind} {kw_text} kW" if plug == "INCONNU" else f"IRVE · {plug} {kw_text} kW"
            groups.append([f"irve-{ordinal}-{kind.lower()}-{suffix}", label, kind, kw, len(ids), [], sorted(ids)])
        # Plugs of one station with different hours: the station has no hours of its own.
        read = [hours_value(text) for text in station["hours"] if text]
        hours = lidl_week(station["id"], read[0]) if read and all(h == read[0] for h in read) else 0
        opening_counts["24/7" if hours == WHOLE_WEEK else "limited" if hours else "not read" if read else "not said"] += 1
        if read and not hours:
            unread.update(text for text in station["hours"] if text and not hours_value(text))
        # Declared total may include unsupported sockets, unlike retained PDCs.
        pdc_count = len(station["evses"])
        row = [station["id"], station["name"], station["address"], station["lat"], station["lon"],
               station["operator"].upper(), pdc_count, hours, groups,
               station["date"], station["amenageur"] or station["operator"]]
        valid_stations.append(row)
    valid_stations.sort(key=lambda row: str(row[0]))
    for row in valid_stations:
        lat_ix = math.floor(row[3] / TILE_DEGREES)
        lon_ix = math.floor(row[4] / TILE_DEGREES)
        tile_id = f"t_{tile_part(lat_ix)}_{tile_part(lon_ix)}"
        tiled[tile_id].append(row)
    if source_rows < 120000 or len(valid_stations) < 35000 or len(all_evse) < 120000:
        raise SystemExit(f"Refusing suspiciously small static build: rows={source_rows}, stations={len(valid_stations)}, pdc={len(all_evse)}")
    _, all_bytes, all_sha = stable_gzip(out / "all.json.gz", valid_stations)
    tile_meta = []
    for tile_id, rows in sorted(tiled.items()):
        _, size, sha = stable_gzip(tiles_dir / f"{tile_id}.json.gz", rows)
        latpart, lonpart = tile_id.split("_")[1:]
        def index(part):
            return int(part[1:]) * -1 if part.startswith("m") else int(part)
        lat_ix, lon_ix = index(latpart), index(lonpart)
        tile_meta.append({
            "id": tile_id, "file": f"tiles/{tile_id}.json.gz",
            "minLat": lat_ix * TILE_DEGREES, "maxLat": (lat_ix + 1) * TILE_DEGREES,
            "minLon": lon_ix * TILE_DEGREES, "maxLon": (lon_ix + 1) * TILE_DEGREES,
            "count": len(rows), "bytes": size, "sha256": sha
        })
    manifest = {
        "schemaVersion": 2, "dataset": "france-irve-static-v9",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "sourceUrl": SOURCE_URL,
        "sourceRetrievedAt": args.source_retrieved_at,
        "sourceLastModified": args.source_last_modified or None,
        "sourceSha256": args.source_sha256,
        "builderSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "supportedConnectors": ["EF", "Type 2", "CCS"],
        "sourceBytes": args.source_bytes,
        "sourceRows": source_rows, "stationCount": len(valid_stations),
        "pdcCount": len(all_evse), "skippedRows": source_rows - len(all_evse),
        "tileSizeDegrees": TILE_DEGREES, "tileCount": len(tile_meta),
        "allFile": "all.json.gz", "allBytes": all_bytes, "allSha256": all_sha,
        "tiles": tile_meta
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("sourceRows", "stationCount", "pdcCount", "skippedRows", "tileCount", "sourceSha256", "allSha256")} | {
        "openingHours": dict(opening_counts), "hoursNotRead": [f"{n} {text[:120]}" for text, n in unread.most_common(40)]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

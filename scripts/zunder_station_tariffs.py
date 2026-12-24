#!/usr/bin/env python3
"""Zunder direct tariffs, station by station, from the operator's public price page API.

One bounded sequential pass over the published station list (ES, FR, PT). Prices are copied, never inferred:
a station without a valid answer is reported in `held` and gets no price. A refusal (401, 403, 429) stops the pass.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SOURCE = "EU:zunder_stations"
API = "https://www.zunder.com/_landings/tarifas-por-tramos/api.php"
PAGE = "https://www.zunder.com/_landings/tarifas-por-tramos/"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140 Safari/537.36"
OUTPUT = "data/operator_direct/zunder_station_tariffs.json"
RAW = "raw/zunder-station-responses.json"
ZONES = {"ES": {"Europe/Madrid", "Atlantic/Canary"}, "FR": {"Europe/Paris"}, "PT": {"Europe/Lisbon"}}
PLANS = ("easy", "pro")
GAP_SECONDS = 1.0
MIN_STATIONS = 200
MIN_VALID_SHARE = 0.95
REFUSALS = {401, 403, 429}
TIME = re.compile(r"([01]\d|2[0-4]):([0-5]\d)")


class Refused(RuntimeError):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", "Referer": PAGE})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read(2 * 1024**2)
    except urllib.error.HTTPError as error:
        if error.code in REFUSALS:
            raise Refused(f"http_{error.code}") from None
        raise RuntimeError(f"http_{error.code}") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        raise RuntimeError("transport") from None


def stations(raw: bytes) -> list[dict]:
    rows = json.loads(raw)
    if not isinstance(rows, list) or len(rows) < MIN_STATIONS:
        raise ValueError("station_list_incomplete")
    out, seen = [], set()
    for row in rows:
        ident, name, country = row.get("id"), row.get("nombre"), row.get("pais")
        if type(ident) is not int or ident <= 0 or ident in seen or not isinstance(name, str) or not name.strip() or country not in ZONES:
            raise ValueError("station_list_identity")
        seen.add(ident)
        out.append({"id": ident, "name": name.strip(), "city": (row.get("ciudad") or "").strip(),
                    "province": (row.get("provincia") or "").strip(), "country": country})
    return out


def minutes(value) -> int:
    match = TIME.fullmatch(value) if isinstance(value, str) else None
    total = int(match[1]) * 60 + int(match[2]) if match else -1
    if not 0 <= total <= 1440:
        raise ValueError("band_time")
    return total


def price(value) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or not 0.05 <= value <= 1.5:
        raise ValueError("price_out_of_range")
    return value


def tariff(raw: bytes, country: str) -> dict:
    row = json.loads(raw)
    if not isinstance(row, dict) or row.get("moneda") != "EUR" or row.get("ivaIncluido") is not True:
        raise ValueError("currency_or_vat")
    if row.get("zonaHoraria") not in ZONES[country]:
        raise ValueError("time_zone")
    if not re.fullmatch(r"20\d\d-\d\d-\d\d", row.get("fecha") or ""):
        raise ValueError("date")
    plans = {}
    for name, plan in (row.get("planes") or {}).items():
        fee, credit = plan.get("cuota"), plan.get("cashback") or {}
        if name not in PLANS or type(fee) not in (int, float) or not 0 < fee < 100 or credit.get("tipo") not in (None, "porcentaje"):
            raise ValueError("plan")
        plans[name] = {"monthlyFeeEur": fee, "futureChargeCreditPercent": credit.get("valor")}
    bands, cursor = [], 0
    for band in row.get("tramos") or []:
        start, end = minutes(band.get("desde")), minutes(band.get("hasta"))
        if start != cursor or end <= start:
            raise ValueError("band_gap_or_overlap")
        cursor = end
        prices = band.get("precios") or {}
        # A plan price without its published plan (municipal or truck sites) is never kept.
        bands.append({"start": band["desde"], "end": band["hasta"], "noPlan": price(prices.get("sin_plan")),
                      **{name: price(prices.get(name)) for name in PLANS if name in plans}})
    if cursor != 1440:
        raise ValueError("band_day_incomplete")
    return {"currency": "EUR", "vatIncluded": True, "timeZone": row["zonaHoraria"], "sourceDate": row["fecha"],
            "powerClasses": row.get("potencias") or [], "plans": plans, "bands": bands}


def collect(getter=fetch, pause=time.sleep) -> tuple[dict, dict]:
    listing = getter(API)
    rows = stations(listing)
    raw, valid, held = {"list": listing.decode("utf-8"), "stations": {}}, [], []
    for row in rows:
        reason = None
        for attempt in range(2):
            pause(GAP_SECONDS * (1 + 4 * attempt))
            try:
                body = getter(f"{API}?id={row['id']}")
                valid.append({**row, **tariff(body, row["country"]), "retrievedAt": now(), "responseSha256": digest(body)})
                raw["stations"][str(row["id"])] = body.decode("utf-8")
                reason = None
                break
            except Refused:
                raise
            except (ValueError, KeyError, AttributeError, TypeError) as error:
                known = str(error)
                reason = known if re.fullmatch(r"[a-z_]+", known) else "unexpected_response"
                break
            except RuntimeError as error:
                reason = str(error)
        if reason:
            held.append({"id": row["id"], "country": row["country"], "reason": reason})
    if len(valid) < MIN_VALID_SHARE * len(rows):
        raise RuntimeError(f"too_many_invalid_stations {len(rows) - len(valid)}/{len(rows)}")
    counts = {c: sum(r["country"] == c for r in valid) for c in sorted(ZONES)}
    payload = {"schemaVersion": 1, "dataset": "zunder-station-tariffs", "operator": "Zunder", "generatedAt": now(),
               "source": {"official": True, "page": PAGE, "api": API, "listSha256": digest(listing)},
               "publicationStatus": "candidate_validated_source",
               "counts": {"listed": len(rows), "valid": len(valid), "held": len(held), "byCountry": counts},
               "notes": ["Prices are those of the published day, VAT included, identical for every power class of a station.",
                         "The plan credit (3 % or 5 %) is a future-charge credit and is never deducted from the price.",
                         "Prices apply to Zunder's own sites only, never to roaming on another operator."],
               "stations": valid, "held": held}
    return payload, raw


def package(out: Path, payload: dict, raw: dict) -> dict:
    """Same archive layout as the other verified collections, so Production reuses its strict reader."""
    members = {OUTPUT: payload, RAW: raw}
    encoded = {name: json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode() + b"\n" for name, value in members.items()}
    total = hashlib.sha256()
    for name in sorted(encoded):
        total.update(name.encode() + b"\0" + digest(encoded[name]).encode() + b"\n")
    prefix = f"objects/{SOURCE.replace(':', '_')}/{total.hexdigest()}"
    for name, value in encoded.items():
        target = out / prefix / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(value)
    manifest = {"schema_version": 1, "created_at": now(), "status": "complete",
                "sources": [{"source": SOURCE, "status": "ok", "attempts": 1, "module": "zunder_station_tariffs",
                             "artifact": f"{prefix}/{OUTPUT}", "sha256": digest(encoded[OUTPUT]), "artifact_set_sha256": total.hexdigest(),
                             "files": [{"path": n, "sha256": digest(encoded[n]), "bytes": len(encoded[n])} for n in sorted(encoded)]}]}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        payload, raw = collect()
    except (Refused, RuntimeError, ValueError) as error:
        # Fixed codes only: no response body and no header in public logs.
        print(json.dumps({"status": "failed", "refused": isinstance(error, Refused), "reason": str(error)[:80]}))
        return 1
    package(args.out, payload, raw)
    print(json.dumps({"status": "complete", "counts": payload["counts"], "held": payload["held"][:20]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

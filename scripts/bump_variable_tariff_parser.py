#!/usr/bin/env python3
"""Parse Bump-generated time-varying tariff descriptions into deterministic TCC-ready rules.

The parser intentionally accepts only text shapes observed in the current Bump public API dataset.
Any new/changed wording is rejected and quarantined rather than guessed.
"""
from __future__ import annotations

import gzip
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

SRC = Path("data/national/bump_direct_tariffs_graphql_france.json.gz")
OUT = Path("reports/bump/variable_tariff_parse_latest.json")
OUT_MD = Path("reports/bump/variable_tariff_parse_latest.md")

MONEY = r"([0-9]+(?:[.,][0-9]+)?)"


def num(s: str) -> float:
    return round(float(s.replace(",", ".")), 6)


def parse_clock(s: str) -> str:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})\s*([AP]M)", s.strip(), re.I)
    if not m:
        raise ValueError(f"unsupported clock: {s!r}")
    h, minute, ap = int(m.group(1)), int(m.group(2)), m.group(3).upper()
    if h == 12:
        h = 0
    if ap == "PM":
        h += 12
    return f"{h:02d}:{minute:02d}"


def parse_duration_minutes(s: str) -> int:
    text = s.strip().casefold().replace(" ", "")
    # Bump emits compact forms such as 1h15 as well as 2h / 4h.
    mh = re.fullmatch(r"(\d+)h(?:(\d+))?", text)
    if mh:
        hours = int(mh.group(1))
        minutes = int(mh.group(2) or 0)
        if minutes >= 60:
            raise ValueError(f"invalid compact duration: {s!r}")
        return hours * 60 + minutes
    mm = re.fullmatch(r"(\d+)minutes?", text)
    if mm:
        return int(mm.group(1))
    raise ValueError(f"unsupported duration: {s!r}")


CLOCK = r"\d{1,2}:\d{2} [AP]M"
SPAN = r"\d+h(?:\d+)?|\d+ minutes?"
# Wording served since mid-December 2026. Each line maps to the one previously
# served for the same tariff ID, components and conditions.
CURRENT_LINES = [(re.compile(a), b) for a, b in (
    (rf"Consumption: {MONEY} € Inc\. VAT / kWh( between {CLOCK} and {CLOCK})?",
     lambda m: f"Energy consumption: {m[1]} €/kWh{m[2] or ''}"),
    (rf"Then {MONEY} € Inc\. VAT / kWh( between {CLOCK} and {CLOCK})",
     lambda m: f"Then {m[1]} €/kWh{m[2]}"),
    (rf"Duration: {MONEY} € Inc\. VAT / minute( after (?:{SPAN}) of usage| between {CLOCK} and {CLOCK})?",
     lambda m: f"Duration: {m[1]} €/minute{m[2] or ''}"),
    (rf"Then {MONEY} € Inc\. VAT / minute( after (?:{SPAN}) of usage and between {CLOCK} and {CLOCK})",
     lambda m: f"Then {m[1]} €/minute{m[2]}"),
    (rf"Charging access fee: \+?{MONEY} € Inc\. VAT / session(?: of more than {MONEY} kWh consumed(?: and after ({SPAN}) of usage)?)?",
     lambda m: f"Fixed price: {m[1]} €" + (f" above {m[2]}kWh consumed" if m[2] else "")
               + (f" and after {m[3]} of usage" if m[3] else "")),
    (rf"Minimum billing amount: {MONEY} € Inc\. VAT / session",
     lambda m: f"Minimum {m[1]} € Inc. VAT"),
    (r"While charging:|While parking \(no energy delivered\):", lambda m: m[0]),
)]


def previous_wording(text: str) -> str:
    """Translate the current wording; one unknown line rejects the whole tariff."""
    if "Inc. VAT / " not in text:
        return text
    out = []
    for line in text.split("\n"):
        if line.strip():
            for pattern, render in CURRENT_LINES:
                m = pattern.fullmatch(line)
                if m:
                    line = render(m)
                    break
            else:
                raise ValueError(f"unsupported current wording: {line!r}")
        out.append(line)
    return "\n".join(out)


def parse_tariff(t: dict[str, Any]) -> dict[str, Any]:
    source_long = str(t.get("long") or "").replace("\u202f", " ")
    source_parking = str(t.get("parkingText") or "").replace("\u202f", " ")
    long, parking = previous_wording(source_long), previous_wording(source_parking)
    rules: list[dict[str, Any]] = []
    charging_section = long.split("While charging:", 1)[-1].split("While parking (no energy delivered):", 1)[0]

    m = re.search(rf"Minimum\s+{MONEY}\s*€\s*Inc\.\s*VAT", long, re.I)
    if m:
        rules.append({"kind": "minimum_total", "amountEur": num(m.group(1))})

    fixed_re = re.compile(
        rf"Fixed price:\s*{MONEY}\s*€"
        rf"(?:\s+above\s+([0-9]+(?:[.,][0-9]+)?)kWh\s+consumed)?"
        rf"(?:\s+and\s+after\s+([^\n]+?)\s+of\s+usage)?(?=\n|$)",
        re.I,
    )
    for fm in fixed_re.finditer(long):
        rule: dict[str, Any] = {"kind": "flat_fee", "amountEur": num(fm.group(1)), "conditions": []}
        if fm.group(2):
            rule["conditions"].append({"kind": "energy_above_kwh", "value": num(fm.group(2))})
        if fm.group(3):
            rule["conditions"].append({"kind": "session_duration_after_minutes", "value": parse_duration_minutes(fm.group(3))})
        rules.append(rule)

    energy_band_re = re.compile(
        rf"Energy consumption:\s*{MONEY}\s*€/kWh\s+between\s+([^\n]+?)\s+and\s+([^\n]+?)\n"
        rf"Then\s+{MONEY}\s*€/kWh\s+between\s+([^\n]+?)\s+and\s+([^\n]+?)(?=\n|$)",
        re.I,
    )
    band_match = energy_band_re.search(long)
    if band_match:
        rules.append({
            "kind": "energy_time_bands",
            "bands": [
                {"start": parse_clock(band_match.group(2)), "end": parse_clock(band_match.group(3)), "eurPerKwh": num(band_match.group(1))},
                {"start": parse_clock(band_match.group(5)), "end": parse_clock(band_match.group(6)), "eurPerKwh": num(band_match.group(4))},
            ],
        })
    else:
        em = re.search(rf"Energy consumption:\s*{MONEY}\s*€/kWh", long, re.I)
        if em:
            rules.append({"kind": "energy", "eurPerKwh": num(em.group(1))})

    # A duration line before the parking heading is charged only while energy is delivered.
    # Keep it separate from the parking minute rate; both can occur in one tariff.
    for line in re.findall(r"^Duration:[^\n]+", charging_section, re.M):
        dm = re.fullmatch(rf"Duration:\s*{MONEY}\s*€/minute(?:\s+after\s+(.+?)\s+of\s+usage)?", line, re.I)
        if not dm:
            raise ValueError(f"unsupported charging duration rule: {line!r}")
        rules.append({
            "kind": "charging_duration_surcharge",
            "eurPerMinute": num(dm.group(1)),
            "afterMinutes": parse_duration_minutes(dm.group(2)) if dm.group(2) else 0,
        })

    if "While parking (no energy delivered):" in long:
        if not parking:
            raise ValueError("parking section without parkingText")
        parking_clean = parking.replace("\u202f", " ")
        pm = re.fullmatch(
            rf"Duration:\s*{MONEY}\s*€/minute\s+between\s+(.+?)\s+and\s+(.+?)\n"
            rf"Then\s+{MONEY}\s*€/minute\s+after\s+(.+?)\s+of\s+usage\s+and\s+between\s+(.+?)\s+and\s+(.+?)",
            parking_clean,
            re.I,
        )
        if pm:
            rules.append({
                "kind": "post_charge_occupancy_time_bands",
                "bands": [
                    {"start": parse_clock(pm.group(2)), "end": parse_clock(pm.group(3)), "eurPerMinute": num(pm.group(1)), "graceMinutes": 0},
                    {"start": parse_clock(pm.group(6)), "end": parse_clock(pm.group(7)), "eurPerMinute": num(pm.group(4)), "graceMinutes": parse_duration_minutes(pm.group(5))},
                ],
            })
        else:
            pm = re.fullmatch(rf"Duration:\s*{MONEY}\s*€/minute\s+after\s+(.+?)\s+of\s+usage", parking_clean, re.I)
            if not pm:
                pm = re.fullmatch(rf"Duration:\s*{MONEY}\s*€/minute", parking_clean, re.I)
                if not pm:
                    raise ValueError(f"unsupported parking rule: {parking!r}")
                grace_minutes = 0
            else:
                grace_minutes = parse_duration_minutes(pm.group(2))
            if num(pm.group(1)) > 0:
                rules.append({"kind": "post_charge_occupancy", "eurPerMinute": num(pm.group(1)), "graceMinutes": grace_minutes})

    if not rules:
        raise ValueError("no supported rules parsed")

    api_energy = t.get("energyEurPerKwh")
    parsed_energy = []
    for r in rules:
        if r["kind"] == "energy":
            parsed_energy.append(r["eurPerKwh"])
        elif r["kind"] == "energy_time_bands":
            parsed_energy.extend(b["eurPerKwh"] for b in r["bands"])
    if isinstance(api_energy, (int, float)) and parsed_energy:
        if min(abs(float(api_energy) - x) for x in parsed_energy) > 0.001:
            raise ValueError(f"headline energy mismatch {api_energy} vs {parsed_energy}")

    if long != source_long:
        # Every translated line must have produced its rule: never drop a component.
        kinds = Counter(r["kind"] for r in rules)
        zero_parking = "While parking (no energy delivered):" in long and not any(k.startswith("post_charge") for k in kinds)
        expected = len(re.findall(r"^(?:Fixed price|Energy consumption|Duration|Minimum)\b", long, re.M))
        if sum(kinds.values()) + int(zero_parking) != expected:
            raise ValueError(f"current wording not fully represented: {source_long!r}")
        flat = t.get("flatFeeEur")
        fees = [r["amountEur"] for r in rules if r["kind"] == "flat_fee"]
        if isinstance(flat, (int, float)) != bool(fees) or any(abs(float(flat) - f) > 0.001 for f in fees):
            raise ValueError(f"headline fixed fee mismatch {flat} vs {fees}")

    return {"rules": rules, "sourceLong": source_long, "sourceParking": source_parking or None}


def main() -> None:
    # Unit guards for the exact duration syntaxes observed in Bump output.
    assert parse_duration_minutes("1h15") == 75
    assert parse_duration_minutes("2h") == 120
    assert parse_duration_minutes("4h") == 240
    assert parse_duration_minutes("30 minutes") == 30
    assert parse_duration_minutes("1 minutes") == 1

    src = json.loads(gzip.decompress(SRC.read_bytes()))
    parsed_points = 0
    failures = []
    pattern_counts = Counter()
    pattern_payload: dict[str, Any] = {}

    for station in src.get("stations") or []:
        for point in (station.get("match") or {}).get("points") or []:
            t = point.get("tariff")
            if not isinstance(t, dict) or not t.get("isTariffChangingInTime"):
                continue
            key = json.dumps({"long": t.get("long"), "parking": t.get("parkingText")}, ensure_ascii=False, sort_keys=True)
            try:
                parsed = parse_tariff(t)
                parsed_points += 1
                pattern_counts[key] += 1
                pattern_payload.setdefault(key, parsed)
            except Exception as exc:
                failures.append({
                    "stationId": station.get("idStationItinerance"),
                    "stationName": station.get("name"),
                    "pdc": point.get("idPdcItinerance"),
                    "long": t.get("long"),
                    "parking": t.get("parkingText"),
                    "error": f"{type(exc).__name__}: {exc}",
                })

    patterns = [{"pointCount": count, **pattern_payload[key]} for key, count in pattern_counts.most_common()]
    out = {
        "schemaVersion": "1.0.1",
        "sourceGeneratedAt": src.get("generatedAt"),
        "variablePointsExpected": src.get("counts", {}).get("timeChangingPricedPoints"),
        "parsedPoints": parsed_points,
        "failedPoints": len(failures),
        "parsedPatternCount": len(patterns),
        "durationUnitTests": {"1h15": 75, "2h": 120, "4h": 240, "30 minutes": 30, "1 minutes": 1},
        "patterns": patterns,
        "failures": failures,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Bump variable tariff parser",
        "",
        f"- Expected variable points: **{out['variablePointsExpected']}**",
        f"- Parsed points: **{parsed_points}**",
        f"- Failed points: **{len(failures)}**",
        f"- Parsed distinct patterns: **{len(patterns)}**",
        "- Duration guards: **1h15=75, 2h=120, 4h=240 minutes**",
        "",
    ]
    for p in patterns:
        lines += [f"## {p['pointCount']} points", "", "```json", json.dumps(p["rules"], ensure_ascii=False, indent=2), "```", ""]
    if failures:
        lines += ["## Failures", ""] + [f"- {x['stationId']} / {x['pdc']}: {x['error']}" for x in failures[:50]] + [""]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"expected": out["variablePointsExpected"], "parsed": parsed_points, "failed": len(failures), "patterns": len(patterns), "durationUnitTests": out["durationUnitTests"]}, indent=2))
    if failures:
        raise SystemExit(2)


if __name__ == "__main__":
    main()

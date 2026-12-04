#!/usr/bin/env python3
"""Replay pinned international pilot reports; never produce aliases or offers."""
import argparse
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import re

PINS = {
    "electroverse-uk-gps-group.json": "37cc8f4f9ca111f13468be6ee77fdefd5f8ea20d888954b88abf173c77369c6f",
    "electroverse-uk-allowed-validation.json": "ab81a9f2b6b74763d7ea75e3adf589c65dc127ad27365dc9b1d7af9d1610010a",
    "electra-nl-allowed-validation.json": "291f5eb3c14934cd11753cc5dc3f6a3d34c2893f81b7fd027f08b8a1716e8704",
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def norm_id(value):
    return re.sub(r"[\s*-]", "", value).upper() if isinstance(value, str) else ""


def distinct_ids(values, size):
    ids = list(map(norm_id, values))
    return size > 0 and len(ids) == size and all(ids) and len(ids) == len(set(ids))


def read_pinned(root, filename, digest):
    raw = (root / filename).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, f"Unexpected archived bytes: {filename}")
    return json.loads(raw)


def pounds_energy(components):
    vals = [row.get("formattedValue", "") for row in components
            if row.get("__typename") == "ConsumptionRate"]
    if len(vals) != 1:
        return None
    match = re.fullmatch(r"Consumption rate: £([0-9]+(?:\.[0-9]+)?) kWh", vals[0])
    return Decimal(match[1]) if match else None


def qualified_group_geometry(group):
    distance = group["distanceM"]
    power = group["powerKw"]
    return (type(distance) in (float, int) and math.isfinite(distance) and 0 <= distance <= 10
            and type(power) in (float, int) and math.isfinite(power) and power > 0
            and group["kind"] in {"NORMAL", "TYPE2", "CCS"}
            and group["uniqueNearbyGroup"] is True)


def group_disposition(group, *, reviewed_operator=False, complete_site_inventory=False):
    """Classify one candidate, never create an individual EVSE alias.

    The two keyword flags are results of separate, independent evidence review,
    not fields read from the pilot. The archive replay has neither proof.
    A qualified group still has no billing result.
    """
    count = group["electroverseConnectorCount"]
    ids_s = group["electroverseEvseIds"]
    ids_n = group["cpoEvseIds"]
    unique_both = (count == group["cpoConnectorCount"] and distinct_ids(ids_s, count)
                   and distinct_ids(ids_n, count))
    # No per-EVSE fallback for a partly exact group. A fully exact site must
    # still be checked in the exact path, not remapped through geography.
    id_overlap = (set(map(norm_id, ids_s)) & set(map(norm_id, ids_n))) - {""}
    exact = len(id_overlap)
    require(group["exactIds"] == exact or not unique_both, "Exact identity count differs from the pilot")
    record = group.get("electroversePricing") or {}
    detail = record.get("complexPricingDetail") or {}
    periods = detail.get("restrictions") or []
    general = pounds_energy(record.get("priceComponents") or [])
    detailed = pounds_energy(periods[0].get("priceComponents") or []) if len(periods) == 1 else None
    price_conflict = general is not None and detailed is not None and general != detailed
    price_ok = (general is not None and detailed is not None and general == detailed
                and detail.get("currency") == "GBP"
                and group["priceLayersAgree"] is True
                and group["identicalElectroversePricing"] is True)
    checks = {
        "geometryAndGroupUniqueness": "PASS" if qualified_group_geometry(group) else "FAIL",
        "equalAndDistinctInventories": "PASS" if unique_both else "FAIL",
        "individualExactTakesPriority": "PASS" if exact else "NOT_APPLICABLE",
        "supplierTariffLayers": "FAIL" if price_conflict else "PASS" if price_ok else "MISSING",
        "independentOperatorEvidence": "PASS" if reviewed_operator is True else "MISSING",
        "comprehensiveSiteCompetition": "PASS" if complete_site_inventory is True else "NOT_EVALUATED",
        "payableAmountG6": "NOT_EVALUATED",
    }
    if not unique_both or not qualified_group_geometry(group):
        status = "REJECTED_GROUP_INVENTORY_OR_GEOMETRY"
    elif exact:
        status = "EXACT_PATH_ONLY" if exact == count else "HOLD_PARTIAL_EXACT_GROUP"
    elif price_conflict:
        status = "REJECTED_CONFLICTING_SUPPLIER_TARIFF_LAYERS"
    elif price_ok and reviewed_operator is True and complete_site_inventory is True:
        status = "REVIEWED_GROUP_SCOPE_ONLY_NO_INDIVIDUAL_ALIAS_OR_PRICE"
    elif price_ok and reviewed_operator is True:
        status = "HOLD_UNPROVEN_SITE_COMPETITION"
    elif price_ok:
        status = "TECHNICAL_GROUP_ONLY_OPERATOR_EVIDENCE_MISSING"
    else:
        status = "HOLD_INCOMPLETE_TARIFF_SCOPE"
    return {"electroverseLocation": group["electroversePk"], "count": count, "type": group["kind"],
            "powerKw": group["powerKw"], "distanceM": group["distanceM"], "checks": checks,
            "disposition": status, "aliasesCreated": 0, "offersCreated": 0}


def scope_matrix(registry_path):
    registry = read_pinned(registry_path.parent, registry_path.name,
                           "3d139d50129a289a27c2742b5407f99c9c1315eb8ba891c57f8a8aa4b0ff55fb")
    expected = {"france-electra-platform": "Electra", "france-electroverse-r8": "Electroverse"}
    active = [s for s in registry["sources"] if s.get("active") is True]
    emsp = [s for s in active if "/platforms/" in s.get("root", "") or s["id"] in expected]
    require({s["id"] for s in emsp} == set(expected) and len(emsp) == len(expected)
            and all(s["countries"] == ["FR"] for s in emsp), "Pinned registry does not match the admitted scope")
    result = {country: {c: "NO_QUALIFIED_NATIONAL_EMSP_GENERATION_IN_THIS_PIN" for c in expected.values()}
              for country in ("BE", "CH", "DE", "ES", "FR", "GB", "IT", "MA", "NL")}
    result["FR"] = {c: "SERVED" for c in expected.values()}
    result["GB"]["Electroverse"] = "BOUNDED_CPO_PILOT_NOT_SERVED"
    result["NL"]["Electra"] = "BOUNDED_DOT_NL_PILOT_NOT_SERVED"
    result["MA"] = {c: "EXCLUDED_BY_USER_SCOPE" for c in expected.values()}
    return result


def nl_identity_sample(report):
    rows = report["validatedSample"]
    evses = [r["evseId"] for r in rows]
    require(distinct_ids(evses, 2), "Missing or duplicate Dutch identity witness")
    same_site = {(r["electraLocationId"], r["dotnlStationId"]) for r in rows}
    require(len(same_site) == 1 and all(same_site.pop()), "Dutch pilot station identity mismatch")
    for r in rows:
        k = r["connector"]
        require(r["distanceM"] == 0 and k["kind"] == "TYPE2" and k["powerKw"] == 22.08
                and r["electraTariff"]["currency"] == "EUR" and r["directTariffs"]
                and r["sourceStatus"] == r["nationalStatus"] == "AVAILABLE", "Dutch witness not reconciled")
    return [{"evse": r["evseId"], "station": r["dotnlStationId"], "connector": r["connector"],
             "disposition": "EXACT_IDENTITY_PILOT_PAYABLE_AMOUNT_NOT_PROVED", "offersCreated": 0} for r in rows]


def replay(root, registry_path):
    data = {n: read_pinned(root, n, sha) for n, sha in PINS.items()}
    old = data["electroverse-uk-gps-group.json"]
    fresh = data["electroverse-uk-allowed-validation.json"]
    require(fresh["requests"] == 35 and not fresh["errors"], "Pilot completion not proved")
    old_groups = {row["electroversePk"]: row for row in old["groups"]}
    gb = {}
    for site in fresh["targets"]:
        for group in site["gpsGroups"]:
            row = group_disposition(group)
            pk = row["electroverseLocation"]
            require(pk not in gb, "Duplicate pilot location")
            if pk in old_groups:
                prev = old_groups.pop(pk)
                require(prev["emspConnectorCount"] == row["count"] == group["cpoConnectorCount"]
                        and prev["priceLayersAgree"] is group["priceLayersAgree"]
                        and prev["distanceM"] == row["distanceM"] and prev["powerKw"] == row["powerKw"],
                        "Historical group evidence does not reconcile")
            gb[pk] = {"cpoPilotLabel": site["cpo"], **row}
    require(not old_groups and len(gb) == 3, "Missing GB target")
    nl = nl_identity_sample(data["electra-nl-allowed-validation.json"])
    return {"scope": "archived_pilots_only_not_country_coverage", "archiveSha256": PINS,
            "gb": gb, "nlArchivedIdentitySample": nl, "scopeMatrix": scope_matrix(registry_path), "supplierCalls": 0, "publication": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, default=Path("reports/emsp-pilots"))
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    opt = parser.parse_args()
    result = replay(opt.reports, opt.registry)
    with opt.out.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, sort_keys=True, ensure_ascii=False)
        file.write("\n")


if __name__ == "__main__":
    main()

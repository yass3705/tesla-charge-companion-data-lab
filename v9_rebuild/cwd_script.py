#!/usr/bin/env python3
"""Run preserved scripts that write relative paths in an isolated directory."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import urllib.request
import shutil
import subprocess
import sys
from pathlib import Path

from scripts.swiss_national_input import URL as SWISS_NATIONAL_URL, open_national, operator_records
from v9_rebuild.electroverse import ROOT
from v9_rebuild.failure_diagnostics import historical_failure

METHODS = {
    "etotem_inventory": ("scripts/etotem_direct_station_inventory.py", "data/national/etotem_direct_stations_france.json.gz"),
    "qwello_saone_et_loire": ("scripts/qwello_saone_et_loire_official.py", "data/operator_direct/qwello_saone_et_loire_official.json"),
    "reveo_official": ("scripts/reveo_official.py", "data/operator_direct/reveo_official_france.json"),
    "avia_picoty_inventory": ("scripts/avia_picoty_national.py", "data/national/avia_picoty_direct_stations_france.json.gz"),
    "waat_inventory": ("scripts/waat_national.py", "data/national/waat_direct_stations_france.json.gz"),
    "swiss_fastned": ("scripts/finalize_swiss_fastned_official.py", "data/switzerland/fastned-official-direct-tariffs.json"),
    "swiss_lidl": ("scripts/finalize_swiss_lidl_official.py", "data/switzerland/lidl-official-direct-tariffs.json"),
    "swiss_ionity": ("scripts/finalize_swiss_ionity_national.py", "data/switzerland/ionity-official-national-direct-tariffs.json"),
    "swiss_plenitude": ("scripts/finalize_swiss_plenitude_official.py", "data/switzerland/plenitude-official-direct-tariffs.json"),
    "swiss_ail": ("scripts/finalize_swiss_ail_emoti.py", "data/switzerland/ail-emoti-official-direct-tariffs.json"),
    "swiss_ebs": ("scripts/finalize_swiss_ebs_ecarup.py", "data/switzerland/ebs-ecarup-direct-tariffs.json"),
    "swiss_ewd": ("scripts/finalize_swiss_ewd_official.py", "data/switzerland/ewd-official-direct-tariffs.json"),
    "swiss_migrol": ("scripts/finalize_swiss_migrol_official.py", "data/switzerland/migrol-official-direct-tariffs.json"),
    "swiss_autosense": ("scripts/finalize_swiss_autosense_amag.py", "data/switzerland/autosense-amag-direct-tariffs.json"),
    "swiss_chevp": ("scripts/finalize_swiss_chevp_evpass.py", "data/switzerland/chevp-evpass-official-direct-tariffs.json"),
    "swiss_shell_evpass": ("scripts/finalize_swiss_shell_evpass_official.py", "data/switzerland/shell-evpass-official-direct-tariffs.json"),
    "swiss_saascharge": ("scripts/finalize_swiss_saascharge_official.py", "data/switzerland/saascharge-official-direct-tariffs.json"),
    "swiss_partino": ("scripts/finalize_swiss_par_partino.py", "data/switzerland/par-partino-restricted-direct-classification.json"),
    "swiss_iwb": ("scripts/finalize_swiss_iwb_official_basel.py", "data/switzerland/iwb-official-basel-overlay.json"),
    "swiss_tae": ("scripts/finalize_swiss_tae.py", "data/switzerland/tae-matterhorn-terminal-direct-tariffs.json"),
    "swiss_ewo": ("scripts/finalize_swiss_ewo_ecarup.py", "data/switzerland/ewo-ecarup-direct-tariffs.json"),
    "swiss_ecarup_coordinate": ("scripts/reconcile_swiss_ecarup_coordinate_safe.py", "data/switzerland/ecarup-owner-coordinate-safe-overlay.json"),
    "swiss_ecarup_owner": ("scripts/reconcile_swiss_ecarup_owner.py", "data/switzerland/ecarup-owner-direct-tariffs.json"),
}


def swiss_owner_scope(ids, operator, quarantined=()):
    """The OICP operator owns its explicit records, even with a different EVSE prefix."""
    if not (os.environ.get("TCC_CH_OICP_FILE") or os.environ.get("TCC_CH_OICP_SHA256")):
        return all(isinstance(key, str) and key.startswith(operator + "*E") for key in ids)
    with open_national(urllib.request.Request(SWISS_NATIONAL_URL), timeout=90) as stream:
        groups = json.load(stream)["EVSEData"]
    records, ambiguous = operator_records(groups, operator)
    return set(ids) == set(records) and set(quarantined) == ambiguous


def validate_output(out: Path, method: str) -> dict:
    if method not in METHODS:
        raise ValueError("Unsupported relative-output method")
    if method == "swiss_ecarup_owner":
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / "docs/switzerland-ecarup-owner-reconciliation-2026-09-28.json").read_text(encoding="utf-8"))
        rows, unresolved = payload.get("evses"), payload.get("unresolved")
        if not isinstance(rows, list) or not isinstance(unresolved, list):
            raise ValueError("Swiss eCarUp exact owner lists missing")
        ids = [row.get("evseId") for row in rows + unresolved]
        counts = payload.get("counts") or {}
        priced = [row for row in rows if row.get("classification") == "priced_public_direct"]
        restricted = [row for row in rows if row.get("classification") in
                      {"restricted_or_nonpublic_connector", "restricted_no_public_direct_tariff"}]
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("operatorId") != "CH*ECU"
                or not swiss_owner_scope(ids, "CH*ECU", [row["evseId"] for row in unresolved
                    if row.get("reason") == "ambiguous_national_owner"])
                or len(ids) != len(set(ids))
                or counts.get("nationalEvseCount") != len(ids)
                or counts.get("pricedEvseCount") != len(priced)
                or counts.get("classifiedNoPublicDirectTariffCount") != len(restricted)
                or counts.get("unresolvedEvseCount") != len(unresolved)
                or len(rows) != len(priced) + len(restricted)
                or report.get("status") != ("complete" if not unresolved else "partial")
                or report.get("productionSource") != str(METHODS[method][1])
                or any(report.get(key) != value for key, value in counts.items())
                or any(row.get("ecarup", {}).get("accessType") != 0
                       or not isinstance(row.get("ecarup", {}).get("price"), dict)
                       or not row["ecarup"].get("hubjectId") for row in priced)):
            raise ValueError("Swiss eCarUp exact owner contract invalid")
        return payload
    if method == "swiss_ecarup_coordinate":
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / "docs/switzerland-ecarup-owner-coordinate-safe-overlay-2026-09-28.json").read_text(encoding="utf-8"))
        exact = json.loads((out / "data/switzerland/ecarup-owner-direct-tariffs.json").read_text(encoding="utf-8"))
        rows = payload.get("evses")
        ambiguous = payload.get("ambiguous")
        missing = payload.get("noCandidate")
        if not all(isinstance(item, list) for item in (rows, ambiguous, missing)):
            raise ValueError("Swiss eCarUp coordinate result lists missing")
        ids = [row.get("evseId") for group in (rows, ambiguous, missing) for row in group]
        already = {row.get("evseId") for row in exact.get("evses", [])}
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("operatorId") != "CH*ECU"
                or set(ids) != {row["evseId"] for row in exact["unresolved"]}
                or {row["evseId"] for row in ambiguous if row.get("reason") == "ambiguous_national_owner"}
                    != {row["evseId"] for row in exact["unresolved"] if row.get("reason") == "ambiguous_national_owner"}
                or not swiss_owner_scope(set(ids) | already, "CH*ECU", [row["evseId"] for row in ambiguous
                    if row.get("reason") == "ambiguous_national_owner"])
                or len(ids) != len(set(ids)) or any(value in already for value in ids)
                or payload.get("alreadyExactPricedCount") != len(already)
                or payload.get("safeCoordinateOverlayCount") != len(rows)
                or payload.get("ambiguousCount") != len(ambiguous)
                or payload.get("noCandidateCount") != len(missing)
                or not isinstance(payload.get("nationalEvseCount"), int)
                or payload["nationalEvseCount"] != len(ids) + len(already)
                or report != {key: value for key, value in payload.items()
                              if key not in ("evses", "ambiguous", "noCandidate")}
                or any(not row.get("connectors") or not isinstance(row.get("priceTuple"), list)
                       or len(row["priceTuple"]) != 6
                       or any(point.get("distanceMeters", 1000) > 3
                              or point.get("price") is None
                              or [point["price"].get("EnergyPrice"), point["price"].get("ParkingPrice"),
                                  point["price"].get("PenaltyGracePeriodMinutes"),
                                  point["price"].get("PenaltyPricePerMinute"),
                                  point["price"].get("PenaltyMaxFee"),
                                  str(point["price"].get("Currency") or "").upper()] != row["priceTuple"]
                              for point in row["connectors"])
                       for row in rows)):
            raise ValueError("Swiss eCarUp coordinate evidence invalid")
        return payload
    if method == "swiss_ewo":
        archive = "data/switzerland/ecarup-public-stations.json"
        source = json.loads((out / archive).read_text(encoding="utf-8"))
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / "docs/switzerland-ewo-finalization-2026-09-28.json").read_text(encoding="utf-8"))
        rows = payload.get("evses")
        unresolved = payload.get("unresolved")
        if not isinstance(rows, list) or not isinstance(unresolved, list):
            raise ValueError("Swiss EWO EVSE lists missing")
        ids = [row.get("evseId") for row in rows + unresolved]
        owned = {station.get("ID") for station in source.get("stations", [])
                 if (station.get("ContactDetails") or {}).get("OperatorName") == "Elektrizitätswerk Obwalden"}
        counts = payload.get("counts") or {}
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("operatorId") != "CH*EWO"
                or not swiss_owner_scope(ids, "CH*EWO")
                or len(ids) != len(set(ids))
                or counts.get("nationalEvseCount") != len(ids)
                or counts.get("resolvedEvseCount") != len(rows)
                or counts.get("unresolvedEvseCount") != len(unresolved)
                or report.get("productionSource") != str(METHODS[method][1])
                or report.get("status") != ("complete" if ids and not unresolved else "partial")
                or any(row.get("ecarupStationId") not in owned or row.get("distanceMeters", 1000) > 50
                       or not row.get("publicConnectors")
                       or any(connector.get("accessType") != 0 or connector.get("energyPrice") is None
                              for connector in row["publicConnectors"]) for row in rows)):
            raise ValueError("Swiss EWO exact public connector contract invalid")
        return payload
    if method == "swiss_tae":
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / "docs/switzerland-tae-finalization-2026-09-28.json").read_text(encoding="utf-8"))
        rows = payload.get("evses")
        unresolved = payload.get("unresolved")
        if not isinstance(rows, list) or not isinstance(unresolved, list):
            raise ValueError("Swiss TAE EVSE lists missing")
        ids = [row.get("evseId") for row in rows]
        unresolved_ids = [row.get("evseId") for row in unresolved]
        counts = payload.get("counts") or {}
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("operatorId") != "CH*TAE"
                or not swiss_owner_scope(ids, "CH*TAE")
                or len(ids) != len(set(ids)) or not set(unresolved_ids).issubset(set(ids))
                or counts.get("nationalEvseCount") != len(rows)
                or counts.get("pricedEvseCount") != len(rows) - len(unresolved_ids)
                or counts.get("unresolvedEvseCount") != len(unresolved_ids)
                or report.get("productionSource") != str(METHODS[method][1])
                or report.get("status") != ("complete" if rows and not unresolved else "partial")
                or any(row.get("maxPowerKw") is None or row.get("maxPowerKw") > 22.0001
                       for row in rows if row["evseId"] not in unresolved_ids)):
            raise ValueError("Swiss TAE exact terminal scope invalid")
        return payload
    if method == "swiss_iwb":
        archive = "docs/switzerland-iwb-owner-reconciliation-2026-09-28.json"
        source = json.loads((out / archive).read_text(encoding="utf-8"))
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / "docs/switzerland-iwb-finalization-2026-09-28.json").read_text(encoding="utf-8"))
        rows = payload.get("evses")
        if not isinstance(rows, list):
            raise ValueError("Swiss IWB overlay list missing")
        ids = [row.get("evseId") for row in rows]
        eligible = {row.get("evseId") for key in ("public_unpriced", "owner_not_seen_in_atlas")
                    for row in source.get("classes", {}).get(key, [])}
        if (source.get("operatorId") != "CH*IWB" or payload.get("operatorId") != "CH*IWB"
                or report.get("operatorId") != "CH*IWB"
                or any(not value or not value.startswith("CH*IWB*E") for value in ids)
                or len(ids) != len(set(ids)) or not set(ids).issubset(eligible)
                or payload.get("overlayCount") != len(rows)
                or report.get("officialBaselOverlayCount") != len(rows)
                or report.get("productionSources") != ["data/switzerland/iwb-direct-tariffs-second-pass.json", str(METHODS[method][1])]
                or any(row.get("city") not in {"Basel", "Riehen"} or row.get("currency") != "CHF"
                       or row.get("energyType") not in {"AC", "DC"} for row in rows)):
            raise ValueError("Swiss IWB exact Basel overlay contract invalid")
        return payload
    if method in {"swiss_saascharge", "swiss_partino"}:
        operator, label = (("CH*SCH", "saascharge") if method == "swiss_saascharge" else ("CH*PAR", "par"))
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / f"docs/switzerland-{label}-finalization-2026-09-28.json").read_text(encoding="utf-8"))
        rows = payload.get("evses")
        unresolved = payload.get("unresolved")
        if not isinstance(rows, list) or not isinstance(unresolved, list):
            raise ValueError(f"Swiss {label} EVSE lists missing")
        ids = [row.get("evseId") for row in rows]
        unresolved_ids = [row.get("evseId") for row in unresolved]
        all_ids = ids if method == "swiss_partino" else ids + unresolved_ids
        counts = payload.get("counts") or {}
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("operatorId") != operator
                or (not swiss_owner_scope(all_ids, operator) if method == "swiss_partino" else
                    any(not value or not value.startswith(operator + "*E") for value in all_ids))
                or len(all_ids) != len(set(all_ids))
                or counts.get("nationalEvseCount") != len(all_ids)
                or counts.get("unresolvedEvseCount") != len(unresolved_ids)
                or report.get("productionSource") != str(METHODS[method][1])
                or report.get("status") != ("complete" if all_ids and not unresolved else "partial")):
            raise ValueError(f"Swiss {label} exact EVSE contract invalid")
        if method == "swiss_saascharge":
            if (counts.get("pricedEvseCount") != len(rows)
                    or any(row.get("currency") != "CHF" or row.get("tariffCategory") not in {"AC_CH_Max_AC", "DC_CH_Max_DC"} for row in rows)):
                raise ValueError("Swiss Saascharge exact tariff band invalid")
        elif (not set(unresolved_ids).issubset(set(ids)) or report.get("pricedEvseCount") != 0
              or counts.get("classifiedNoPublicDirectTariffCount") != sum(row.get("classification") == "no_public_direct_tariff" for row in rows)
              or any(row.get("classification") not in {"no_public_direct_tariff", "unresolved"} for row in rows)):
            raise ValueError("Swiss Partino restricted-access classification invalid")
        return payload
    if method in {"swiss_autosense", "swiss_chevp", "swiss_shell_evpass"}:
        operator, label = {
            "swiss_autosense": ("CH*AUTOSENSE", "autosense"),
            "swiss_chevp": ("CHEVP", "chevp"),
            "swiss_shell_evpass": ("CH*SHE", "shell"),
        }[method]
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / f"docs/switzerland-{label}-finalization-2026-09-28.json").read_text(encoding="utf-8"))
        rows = payload.get("evses")
        unresolved = payload.get("unresolved")
        if not isinstance(rows, list) or not isinstance(unresolved, list):
            raise ValueError(f"Swiss {label} output lists missing")
        ids = [row.get("evseId") for row in rows]
        unresolved_ids = [row.get("evseId") for row in unresolved]
        all_ids = ids if method == "swiss_shell_evpass" else ids + unresolved_ids
        counts = payload.get("counts") or {}
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("operatorId") != operator
                or (not swiss_owner_scope(all_ids, operator) if method == "swiss_autosense" else
                    any(not value or not value.startswith(operator + ("*E" if operator != "CHEVP" else "E")) for value in all_ids))
                or len(all_ids) != len(set(all_ids))
                or any(row.get("currency") != "CHF" for row in rows)
                or counts.get("nationalEvseCount") != len(all_ids)
                or counts.get("pricedEvseCount") != len(all_ids) - len(unresolved_ids)
                or counts.get("unresolvedEvseCount") != len(unresolved_ids)
                or report.get("productionSource") != str(METHODS[method][1])
                or report.get("status") != ("complete" if all_ids and not unresolved else "partial")
                or any(report.get(key) != counts.get(key) for key in ("nationalEvseCount", "pricedEvseCount", "unresolvedEvseCount"))):
            raise ValueError(f"Swiss {label} exact EVSE contract invalid")
        if method == "swiss_shell_evpass":
            if (not set(unresolved_ids).issubset(set(ids))
                    or any((row.get("pricePerKwh") is None) != (row["evseId"] in unresolved_ids) for row in rows)):
                raise ValueError("Swiss Shell/evpass missing-price policy invalid")
        elif method == "swiss_autosense":
            if any(not row.get("stationName", "").startswith("AMAG Charging Station")
                   or row.get("conditionalEligibleBrandPricePerKwh") is None for row in rows):
                raise ValueError("Swiss autoSense AMAG scope or conditional tariff invalid")
        elif any(row.get("maxPowerKw") is None or row.get("parkingPenalty") != "excluded; station-specific if applicable" for row in rows):
            raise ValueError("Swiss CHEVP exact power or parking scope invalid")
        return payload
    if method in {"swiss_ewd", "swiss_migrol"}:
        operator = "CH*EWD" if method == "swiss_ewd" else "CH*MIG"
        label = "ewd" if method == "swiss_ewd" else "migrol"
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / f"docs/switzerland-{label}-finalization-2026-09-28.json").read_text(encoding="utf-8"))
        rows = payload.get("evses")
        if not isinstance(rows, list):
            raise ValueError(f"Swiss {label.upper()} EVSE list missing")
        ids = [row.get("evseId") for row in rows]
        unresolved = payload.get("unresolved", [])
        if not isinstance(unresolved, list):
            raise ValueError(f"Swiss {label.upper()} unresolved list invalid")
        unresolved_ids = {row.get("evseId") for row in unresolved}
        counts = payload.get("counts") or {}
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("operatorId") != operator
                or any(not value or not value.startswith(operator + "*E") for value in ids)
                or len(ids) != len(set(ids)) or not unresolved_ids.issubset(set(ids))
                or any(row.get("currency") != "CHF" for row in rows)
                or any((row.get("pricePerKwh") is None) != (row["evseId"] in unresolved_ids) for row in rows)
                or counts.get("nationalEvseCount") != len(rows)
                or counts.get("pricedEvseCount") != len(rows) - len(unresolved_ids)
                or counts.get("unresolvedEvseCount") != len(unresolved_ids)
                or report.get("productionSource") != str(METHODS[method][1])
                or report.get("status") != ("complete" if rows and not unresolved else "partial")
                or report.get("nationalEvseCount") != len(rows)
                or report.get("pricedEvseCount") != len(rows) - len(unresolved_ids)
                or report.get("unresolvedEvseCount") != ((0 if rows else 1) if method == "swiss_ewd" else len(unresolved_ids))):
            raise ValueError(f"Swiss {label.upper()} exact EVSE contract invalid")
        return payload
    if method in {"swiss_ail", "swiss_ebs"}:
        operator = "CH*AIL" if method == "swiss_ail" else "CH*EBS"
        prefix = "ail" if method == "swiss_ail" else "ebs"
        archive = ("docs/switzerland-small-cpo-national-context-2026-09-28.json" if method == "swiss_ail" else
                   "docs/switzerland-ecarup-targeted-national-queries-2026-09-28.json")
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / f"docs/switzerland-{prefix}-finalization-2026-09-28.json").read_text(encoding="utf-8"))
        source = json.loads((out / archive).read_text(encoding="utf-8"))
        input_rows = source.get("operators", {}).get(operator)
        rows = payload.get("evses")
        unresolved = payload.get("unresolved")
        if not all(isinstance(value, list) for value in (input_rows, rows, unresolved)):
            raise ValueError(f"Swiss {prefix.upper()} source or output lists missing")
        input_ids = [row.get("evseId") for row in input_rows]
        output_ids = [row.get("evseId") for row in rows + unresolved]
        counts = payload.get("counts") or {}
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("operatorId") != operator
                or any(not value or not value.startswith(operator + "*E") for value in input_ids)
                or len(input_ids) != len(set(input_ids))
                or sorted(input_ids) != sorted(output_ids)
                or len(output_ids) != len(set(output_ids))
                or counts.get("nationalEvseCount") != len(input_rows)
                or counts.get("pricedEvseCount") != len(rows)
                or counts.get("unresolvedEvseCount") != len(unresolved)
                or report.get("productionSource") != str(METHODS[method][1])
                or report.get("status") != ("complete" if input_rows and not unresolved else "partial")
                or any(report.get(key) != counts.get(key) for key in ("nationalEvseCount", "pricedEvseCount", "unresolvedEvseCount"))):
            raise ValueError(f"Swiss {prefix.upper()} exact EVSE contract invalid")
        if method == "swiss_ail" and any(row.get("currency") != "CHF" or row.get("powerKw", 1000) > 22 for row in rows):
            raise ValueError("Swiss AIL <=22 kW tariff scope invalid")
        if method == "swiss_ebs" and any(row.get("tariff", {}).get("currency") != "CHF" or
                                         not row.get("matchedPublicConnectors") or
                                         any(point.get("distanceMeters", 1000) > 50 for point in row["matchedPublicConnectors"])
                                         for row in rows):
            raise ValueError("Swiss EBS exact public connector scope invalid")
        return payload
    if method == "swiss_plenitude":
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / "docs/switzerland-plenitude-finalization-2026-09-28.json").read_text(encoding="utf-8"))
        atlas = json.loads((out / "data/switzerland/pln-direct-tariffs.json").read_text(encoding="utf-8"))
        rows = payload.get("evses")
        unresolved = payload.get("unresolved")
        if not isinstance(rows, list) or not isinstance(unresolved, list):
            raise ValueError("Swiss Plenitude output lists missing")
        ids = [row.get("evseId") for row in rows + unresolved]
        counts = payload.get("counts") or {}
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("cpo") != "Plenitude On The Road" or payload.get("operatorId") != "CH*PLN"
                or atlas.get("country") != "CH" or atlas.get("operatorId") != "CH*PLN"
                or not isinstance(atlas.get("stations"), list)
                or any(not value or not value.startswith("CH*PLN*E") for value in ids)
                or len(ids) != len(set(ids))
                or any(row.get("currency") != "CHF" or not isinstance(row.get("pricePerKwh"), (int, float)) for row in rows)
                or any(row.get("category") not in {"Quick", "Fast", "Fast+/Ultra Fast"} for row in rows)
                or counts.get("nationalEvseCount") != len(ids)
                or counts.get("pricedEvseCount") != len(rows)
                or counts.get("unresolvedEvseCount") != len(unresolved)
                or report.get("productionSource") != str(METHODS[method][1])
                or report.get("status") != ("complete" if ids and not unresolved else "partial")
                or any(report.get(key) != counts.get(key) for key in ("nationalEvseCount", "pricedEvseCount", "unresolvedEvseCount"))):
            raise ValueError("Swiss Plenitude exact connector and output contract invalid")
        return payload
    if method == "swiss_ionity":
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / "docs/switzerland-ionity-national-finalization-2026-09-28.json").read_text(encoding="utf-8"))
        official = json.loads((out / "data/switzerland/ionity-official-direct-tariffs.json").read_text(encoding="utf-8"))
        rows = payload.get("evses")
        unresolved = payload.get("unresolved")
        if not isinstance(rows, list) or not isinstance(unresolved, list):
            raise ValueError("Swiss IONITY output lists missing")
        ids = [row.get("evseId") for row in rows + unresolved]
        counts = payload.get("counts") or {}
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("cpo") != "IONITY" or payload.get("operatorId") != "CH*IOY"
                or official.get("country") != "CH" or official.get("operatorId") != "CH*IOY"
                or not isinstance(official.get("locations"), list)
                or any(not value or not value.startswith("CH*IOY*E") for value in ids)
                or len(ids) != len(set(ids))
                or any(row.get("currency") != "CHF" or not isinstance(row.get("pricePerKwh"), (int, float)) for row in rows)
                or any(not any(loc.get("uuid") == row.get("officialLocationUuid") for loc in official["locations"]) for row in rows)
                or counts.get("nationalEvseCount") != len(ids)
                or counts.get("pricedEvseCount") != len(rows)
                or counts.get("unresolvedEvseCount") != len(unresolved)
                or report.get("productionSource") != str(METHODS[method][1])
                or report.get("status") != ("complete" if ids and not unresolved else "partial")
                or any(report.get(key) != counts.get(key) for key in ("nationalEvseCount", "pricedEvseCount", "unresolvedEvseCount"))):
            raise ValueError("Swiss IONITY exact connector and output contract invalid")
        return payload
    if method == "swiss_lidl":
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / "docs/switzerland-lidl-finalization-2026-09-28.json").read_text(encoding="utf-8"))
        rows = payload.get("evses")
        unresolved = payload.get("unresolved")
        ids = [row.get("evseId") for row in rows] if isinstance(rows, list) else []
        unresolved_ids = {row.get("evseId") for row in unresolved} if isinstance(unresolved, list) else set()
        counts = payload.get("counts") or {}
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("cpo") != "Lidl" or payload.get("operatorId") != "CH*LDL"
                or not isinstance(rows, list) or not isinstance(unresolved, list)
                or any(not value or not value.startswith("CH*LDL*E") for value in ids)
                or len(ids) != len(set(ids)) or not unresolved_ids.issubset(set(ids))
                or any(row.get("currency") != "CHF" for row in rows)
                or any((row.get("directWebPricePerKwh") is None) != (row["evseId"] in unresolved_ids) for row in rows)
                or counts.get("nationalEvseCount") != len(rows)
                or counts.get("pricedEvseCount") != len(rows) - len(unresolved_ids)
                or counts.get("unresolvedEvseCount") != len(unresolved_ids)
                or report.get("productionSource") != str(METHODS[method][1])
                or report.get("nationalEvseCount") != len(rows)
                or report.get("status") != ("complete" if rows and not unresolved else "partial")):
            raise ValueError("Swiss Lidl exact EVSE and output contract invalid")
        return payload
    if method == "swiss_fastned":
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        report = json.loads((out / "docs/switzerland-fastned-finalization-2026-09-28.json").read_text(encoding="utf-8"))
        rows = payload.get("evses")
        ids = [row.get("evseId") for row in rows] if isinstance(rows, list) else []
        if (payload.get("schemaVersion") != 1 or payload.get("country") != "CH"
                or payload.get("cpo") != "Fastned" or payload.get("operatorId") != "CH*FASTNED"
                or not isinstance(rows, list) or not swiss_owner_scope(ids, "CH*FASTNED")
                or len(ids) != len(set(ids))
                or any(row.get("currency") != "CHF" for row in rows)
                or any(row.get("source") != payload.get("sources", {}).get("officialPricing") for row in rows)
                or payload.get("counts", {}).get("nationalEvseCount") != len(rows)
                or payload.get("counts", {}).get("pricedEvseCount") != len(rows)
                or report.get("productionSource") != str(METHODS[method][1])
                or report.get("nationalEvseCount") != len(rows)
                or report.get("status") != ("complete" if rows else "partial")):
            raise ValueError("Swiss Fastned exact owner and output contract invalid")
        return payload
    if method == "qwello_saone_et_loire":
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        evidence = payload.get("sourceEvidence") or {}
        sources = evidence.get("sources") or []
        fingerprint = evidence.get("relevantTariffFingerprintSha256")
        summary = out / "reports/qwello_saone_et_loire/latest_summary.md"
        if (payload.get("schemaVersion") != "1.0.0" or payload.get("dataset") != "qwello-saone-et-loire-official-france"
                or payload.get("operator") != "Qwello" or payload.get("country") != "FR"
                or payload.get("classification", {}).get("sydeslIsCurrentCpo") is not False
                or payload.get("classification", {}).get("exactCurrentStationTariffLookupRequired") is not True
                or payload.get("operatorDirect", {}).get("currentTariffModel", {}).get("exactCurrentPriceMachineVerified") is not False
                or payload.get("roaming", {}).get("mustRemainSeparateFromDirectTariff") is not True
                or evidence.get("officialOnly") is not True or len(sources) != 2
                or any(row.get("httpStatus") != 200 or len(row.get("rawSha256", "")) != 64 for row in sources)
                or not isinstance(fingerprint, str) or len(fingerprint) != 64
                or not summary.is_file() or not summary.read_text(encoding="utf-8").strip()):
            raise ValueError("Qwello official relative-output contract invalid")
        return payload
    if method == "reveo_official":
        payload = json.loads((out / METHODS[method][1]).read_text(encoding="utf-8"))
        evidence = payload.get("sourceEvidence") or {}
        technical = payload.get("technicalTariffEvidence") or {}
        sources = evidence.get("sources") or []
        fingerprint = evidence.get("relevantTariffFingerprintSha256")
        report = out / "reports/reveo/latest_summary.md"
        if (payload.get("schemaVersion") != "1.0.0" or payload.get("dataset") != "reveo-official-france"
                or payload.get("operator") != "Révéo" or payload.get("country") != "FR"
                or payload.get("directTariffModel", {}).get("exactStationTariffLookupRequired") is not True
                or payload.get("roaming", {}).get("separateFromDirectRetail") is not True
                or not isinstance(technical.get("activeTariffs"), list)
                or any(row.get("classification") != "cpo_ocpi_tariff_transmitted_to_roaming_via_gireve" for row in technical["activeTariffs"])
                or len(technical.get("feedSha256", "")) != 64
                or evidence.get("officialOnly") is not True or len(sources) != 4
                or any(row.get("httpStatus") != 200 or len(row.get("rawSha256", "")) != 64 for row in sources)
                or not isinstance(fingerprint, str) or len(fingerprint) != 64
                or not report.is_file() or not report.read_text(encoding="utf-8").strip()):
            raise ValueError("Révéo official relative-output contract invalid")
        return payload
    if method == "avia_picoty_inventory":
        with gzip.open(out / METHODS[method][1], "rt", encoding="utf-8") as handle:
            payload = json.load(handle)
        report = json.loads((out / "data/reports/avia_picoty_station_inventory_report.json").read_text(encoding="utf-8"))
        stations = payload.get("stations")
        counts = payload.get("counts") or {}
        if (payload.get("schemaVersion") != "1.0.0"
                or payload.get("dataset") != "avia-volt-picoty-direct-stations-france"
                or payload.get("country") != "FR" or payload.get("operator") != "Picoty"
                or payload.get("scope", {}).get("operatorPrefix") != "FR*PY2"
                or payload.get("scope", {}).get("operatorDirectOnly") is not True
                or payload.get("scope", {}).get("roamingIncluded") is not False
                or not isinstance(stations, list) or counts.get("franceStationCount") != len(stations)
                or counts.get("franceEvseCount") != sum(len(row.get("evseIds") or []) for row in stations)
                or report.get("generatedAt") != payload.get("generatedAt")
                or report.get("counts") != counts
                or report.get("stationIds") != [row.get("stationIdNormalized") for row in stations]):
            raise ValueError("AVIA Picoty inventory technical contract invalid")
        ids = set()
        for station in stations:
            sid = station.get("stationIdNormalized")
            if (not sid or not sid.startswith("FRPY2") or sid in ids
                    or not isinstance(station.get("evseIds"), list)
                    or len(station["evseIds"]) != len(set(station["evseIds"]))
                    or station.get("directEurPerKwh") is not None
                    or station.get("rankableDirect") is not False):
                raise ValueError("AVIA Picoty exact scope or unpriced policy invalid")
            ids.add(sid)
        return payload
    if method == "waat_inventory":
        with gzip.open(out / METHODS[method][1], "rt", encoding="utf-8") as handle:
            payload = json.load(handle)
        report = json.loads((out / "data/reports/waat_station_inventory_report.json").read_text(encoding="utf-8"))
        stations = payload.get("stations")
        counts = payload.get("counts") or {}
        if (payload.get("schemaVersion") != "1.0.0"
                or payload.get("dataset") != "waat-direct-stations-france"
                or payload.get("country") != "FR"
                or payload.get("scope", {}).get("operatorPrefix") != "FR*WA2"
                or payload.get("scope", {}).get("operatorDirectOnly") is not True
                or payload.get("scope", {}).get("roamingIncluded") is not False
                or not isinstance(stations, list)
                or counts.get("franceStationCount") != len(stations)
                or counts.get("franceEvseCount") != sum(len(row.get("evses") or []) for row in stations)
                or report.get("counts") != counts):
            raise ValueError("WAAT inventory technical contract invalid")
        ids = set()
        evses = set()
        for station in stations:
            sid = station.get("stationIdNormalized")
            if (not sid or not sid.startswith("FRWA2") or sid in ids
                    or station.get("rankableDirect") is not False
                    or station.get("directEurPerKwh") is not None):
                raise ValueError("WAAT station scope or unpriced policy invalid")
            ids.add(sid)
            for point in station.get("evses") or []:
                eid = point.get("evseIdNormalized")
                if not eid or eid in evses:
                    raise ValueError("WAAT EVSE identity invalid")
                evses.add(eid)
        return payload
    with gzip.open(out / METHODS[method][1], "rt", encoding="utf-8") as handle:
        payload = json.load(handle)
    stations = payload.get("stations") or []
    ids = [row.get("stationId") for row in stations]
    if (payload.get("schemaVersion") != "1.0.0" or payload.get("operator") != "e-Totem"
            or payload.get("country") != "FR"
            or payload.get("scope", {}).get("physicalCpoDirectOnly") is not True
            or payload.get("scope", {}).get("roamingIncluded") is not False
            or not isinstance(payload.get("sourceDatasets"), list)
            or payload.get("counts", {}).get("stationCount") != len(stations)
            or any(not x for x in ids) or len(ids) != len(set(ids))
            or payload.get("counts", {}).get("pdcCount") != sum(len(row.get("pdcs") or []) for row in stations)
            or any(row.get("pdcCount") != len(row.get("pdcs") or []) for row in stations)):
        raise ValueError("e-Totem technical contract invalid")
    return payload


def run(out: Path, method: str, *, runner=subprocess.run, source: Path | None = None) -> None:
    if method not in METHODS:
        raise ValueError("Unsupported relative-output method")
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("Relative-output method must run outside checkout")
    out.mkdir(parents=True, exist_ok=True)
    archive_name = ("ionity-official-direct-tariffs.json" if method == "swiss_ionity" else
                    "pln-direct-tariffs.json" if method == "swiss_plenitude" else None)
    if archive_name:
        archive = ROOT / "data/switzerland" / archive_name
        destination = out / "data/switzerland" / archive_name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(archive, destination)
    if method in {"swiss_ail", "swiss_ebs"}:
        archive_name = ("switzerland-small-cpo-national-context-2026-09-28.json" if method == "swiss_ail" else
                        "switzerland-ecarup-targeted-national-queries-2026-09-28.json")
        destination = out / "docs" / archive_name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "docs" / archive_name, destination)
    if method in {"swiss_ecarup_owner", "swiss_ecarup_coordinate"}:
        archives = (("ecarup-public-stations.json",) if method == "swiss_ecarup_owner" else
                    ("ecarup-public-stations.json", "ecarup-owner-direct-tariffs.json"))
        for archive_name in archives:
            destination = out / "data/switzerland" / archive_name
            destination.parent.mkdir(parents=True, exist_ok=True)
            original = (source / "data/switzerland" / archive_name
                        if method == "swiss_ecarup_coordinate" and archive_name == "ecarup-owner-direct-tariffs.json" and source
                        else ROOT / "data/switzerland" / archive_name)
            shutil.copy2(original, destination)
        (out / "docs").mkdir(parents=True, exist_ok=True)
    if method == "swiss_ewo":
        archive_name = "ecarup-public-stations.json"
        destination = out / "data/switzerland" / archive_name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "data/switzerland" / archive_name, destination)
    if method == "swiss_iwb":
        archive_name = "switzerland-iwb-owner-reconciliation-2026-09-28.json"
        destination = out / "docs" / archive_name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "docs" / archive_name, destination)
    result = runner([sys.executable, str(ROOT / METHODS[method][0])],
                    cwd=out, capture_output=True, text=True, timeout=1200, check=False)
    if result.returncode:
        raise historical_failure(f"Historical {method} method failed", result)
    if method == "qwello_saone_et_loire":
        generated = out / "out/qwello_saone_et_loire"
        output = out / METHODS[method][1]
        summary = out / "reports/qwello_saone_et_loire/latest_summary.md"
        output.parent.mkdir(parents=True, exist_ok=True)
        summary.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(generated / "qwello_saone_et_loire_official.json", output)
        shutil.copy2(generated / "SUMMARY.md", summary)
        shutil.rmtree(out / "out")
    elif method == "reveo_official":
        generated = out / "out/reveo"
        output = out / METHODS[method][1]
        summary = out / "reports/reveo/latest_summary.md"
        output.parent.mkdir(parents=True, exist_ok=True)
        summary.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(generated / "reveo_official_france.json", output)
        shutil.copy2(generated / "SUMMARY.md", summary)
        shutil.rmtree(out / "out")
    validate_output(out, method)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--method", choices=sorted(METHODS), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    run(args.out, args.method, source=args.source)


if __name__ == "__main__":
    main()

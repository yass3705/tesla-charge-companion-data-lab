#!/usr/bin/env python3
"""Run the existing IONITY Direct FR/IT/DE/GB methods as one isolated family."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import shutil
from datetime import datetime,timezone,timedelta
import json
import re
import subprocess
import sys
from pathlib import Path

from v9_rebuild.electroverse import ROOT


COUNTRIES = {"FR": "france", "IT": "italy", "DE": "germany", "GB": "uk"}
# Keep the marker boundary strict. Only public, fixed-shape fields are allowed.
SHAPE_REASONS={"location_uuid_mismatch","invalid_coordinates","no_usable_direct_price","missing_static_uuid","detail_shape_invalid","connector_container_invalid","connector_row_shape_invalid","country_candidates_absent","country_priced_locations_absent","unclassified_shape"}
PUBLIC_UUID=re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


def output_path(country: str) -> Path:
    return Path(f"data/national/ionity_direct_stations_{COUNTRIES[country]}.json.gz")


def validate_country(out: Path, country: str) -> dict:
    with gzip.open(out / output_path(country), "rt", encoding="utf-8") as handle:
        data = json.load(handle)
    scope = data.get("scope") or {}
    locations = data.get("locations")
    count_field = "ukLocationCount" if country == "GB" else "countryLocationCount"
    connector_field = "ukConnectorCount" if country == "GB" else "countryConnectorCount"
    if (data.get("dataset") != f"ionity-direct-operated-stations-{country.lower()}"
            or data.get("operator") != "IONITY" or data.get("country") != country
            or scope.get("requiredCpoIdentifier") != "IONITY_CPO"
            or scope.get("subscriberTariffsIncluded") is not False
            or scope.get("roamingTariffsIncluded") is not False
            or not isinstance(locations, list)
            or data.get("counts", {}).get(count_field) != len(locations)):
        raise ValueError(f"IONITY {country} output contract failed")
    if country == "GB" and scope.get("currency") != "GBP":
        raise ValueError("IONITY GB currency mismatch")
    ids: set[str] = set()
    connector_count = 0
    for location in locations:
        uid = location.get("uuid")
        connectors = location.get("connectors")
        if (not uid or uid in ids or location.get("country") != country
                or location.get("cpoIdentifier") != "IONITY_CPO" or not isinstance(connectors, list)
                or location.get("pricedConnectorCount") != len(connectors)):
            raise ValueError(f"IONITY {country} location identity invalid")
        ids.add(uid)
        connector_count += len(connectors)
        for connector in connectors:
            if (not connector.get("uuid") or not isinstance(connector.get("powerKw"), (float, int))
                    or connector["powerKw"] <= 0):
                raise ValueError(f"IONITY {country} connector invalid")
            price = connector.get("pricePerKwhGbp" if country == "GB" else "pricePerKwhEur")
            if not isinstance(price, (float, int)) or price <= 0:
                raise ValueError(f"IONITY {country} direct price field invalid")
    if data["counts"].get(connector_field) != connector_count:
        raise ValueError(f"IONITY {country} connector relation mismatch")
    return data


def validate_output(out: Path) -> dict[str, dict]:
    return {country: validate_country(out, country) for country in COUNTRIES}


def failure_marker(result,country):
    lines=getattr(result,"stdout","") or ""
    if not isinstance(lines,str):return {"reason":"unknown"}
    values=[line.removeprefix("TCC_IONITY_RESULT ") for line in lines.splitlines() if line.startswith("TCC_IONITY_RESULT ")]
    if len(values)!=1:return {"reason":"unknown"}
    try:
        p=json.loads(values[0])
        required={"country","reason","httpStatus","retryAfterSeconds","requestsStarted"}
        if not isinstance(p,dict) or not required<=set(p) or set(p)-required-{"shapeReason","locationUuid"} or p["country"]!=country:
            return {"reason":"unknown"}
        if p["reason"] not in {"country_data_shape","transport","response_unparseable","provider_http_error","provider_refused","provider_rate_limited","provider_retry_after"}:
            return {"reason":"unknown"}
        if set(p)-required:
            if p["reason"]!="country_data_shape" or not isinstance(p.get("shapeReason"),str) or p["shapeReason"] not in SHAPE_REASONS:
                return {"reason":"unknown"}
            if "locationUuid" in p and (not isinstance(p["locationUuid"],str) or not PUBLIC_UUID.fullmatch(p["locationUuid"])):
                return {"reason":"unknown"}
        if type(p["requestsStarted"]) is not int or not 0<=p["requestsStarted"]<=100000:return {"reason":"unknown"}
        if p["httpStatus"] is not None and (type(p["httpStatus"]) is not int or not 100<=p["httpStatus"]<=599):return {"reason":"unknown"}
        if p["retryAfterSeconds"] is not None and (type(p["retryAfterSeconds"]) is not int or p["retryAfterSeconds"]<0):return {"reason":"unknown"}
        p.pop("country")
        return p
    except (ValueError,TypeError,KeyError):return {"reason":"unknown"}

def run(out: Path, *, runner=subprocess.run) -> None:
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("IONITY output must be outside checkout")
    out.mkdir(parents=True, exist_ok=True)
    records=[];first_failure=None;blocked=False
    for country in COUNTRIES:
        if blocked:
            records.append({"country":country,"status":"not_attempted_shared_provider_stop"})
            continue
        command = ([sys.executable, str(ROOT / "scripts/ionity_station_tariffs_uk.py")]
                   if country == "GB" else [sys.executable, str(ROOT / "scripts/ionity_station_tariffs.py"),
                                             "--country", country, "--out", str(out / output_path(country))])
        result = runner(command, cwd=out, capture_output=True, text=True, timeout=1800, check=False)
        error=None
        if result.returncode:
            error=failure_marker(result,country)
        else:
            try:payload=validate_country(out,country)
            except (ValueError,OSError,KeyError,TypeError):
                error={"reason":"country_data_shape"}
            else:
                key="ukLocationCount" if country=="GB" else "countryLocationCount"
                con="ukConnectorCount" if country=="GB" else "countryConnectorCount"
                if payload["counts"][key]<=0 or payload["counts"][con]<=0:error={"reason":"country_data_shape"}
                else:
                    records.append({"country":country,"status":"verified_independent_country",
                       "observedAt":payload["generatedAt"],"locations":payload["counts"][key],"connectors":payload["counts"][con],
                       "sha256":hashlib.sha256((out/output_path(country)).read_bytes()).hexdigest()})
        if error is not None:
            if first_failure is None:first_failure=country
            if error.get("retryAfterSeconds") is not None:
                seconds=error["retryAfterSeconds"]
                try:error["retryAfterUntil"]=(datetime.now(timezone.utc)+timedelta(seconds=seconds)).isoformat()
                except OverflowError:error["retryAfterUntil"]="unbounded_review_required"
            records.append({"country":country,"status":"failed",**error})
            # The same provider may reject all country contexts. Only a typed
            # independent data-shape failure permits moving to another country.
            blocked=error["reason"]!="country_data_shape"
    if first_failure is not None:
        partial=out/"ionity-partial";partial.mkdir()
        for r in records:
            if r["status"]=="verified_independent_country":
                p=out/output_path(r["country"])
                target=partial/"verified"/p.name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(p,target)
                r["path"]="verified/"+p.name
        (partial/"receipt.json").write_text(json.dumps({"schemaVersion":1,"source":"FR:ionity_direct_family",
            "status":"partial_review_only","publication":False,"checkedAt":datetime.now(timezone.utc).isoformat(),"countries":records},indent=2)+"\n")
        raise RuntimeError(f"Historical IONITY {first_failure} extraction failed; independent evidence retained for review")
    validate_output(out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.out)


if __name__ == "__main__":
    main()

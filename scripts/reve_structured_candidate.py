"""Offline qualification for the REVE national builder's structured shards."""
from __future__ import annotations

import math
import re

from v9_rebuild.canonical import SCHEMA_VERSION, key, validate
from v9_rebuild.canonical_spain_reve import OFFICIAL_EVSE, SOURCE_ID


def identifier(value):
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError("Invalid REVE source identity")
    return value


def normalize(shards: list[dict], *, artifact_sha256: str) -> dict:
    """Preserve proven identities only; the caller must verify the archive bytes."""
    if not shards or not re.fullmatch(r"[a-f0-9]{64}", artifact_sha256):
        raise ValueError("REVE structured archive or SHA missing")
    header = tuple(shards[0].get(k) for k in ("generatedAt", "snapshot"))
    for value in header:
        identifier(value)
    result = {"schemaVersion": SCHEMA_VERSION, "source": {"id": SOURCE_ID,
              "artifactSha256": artifact_sha256, "generatedAt": header[0]},
              "countries": [{"code": "ES"}], "cpos": [], "stations": [],
              "evses": [], "connectors": [], "offers": []}
    by_operator, station_ids, physical_ids = {}, set(), set()
    for i, shard in enumerate(shards, 1):
        info = shard.get("shard") or {}
        rows = shard.get("stations")
        if (shard.get("schemaVersion") != 1 or shard.get("country") != "ES"
                or shard.get("source") != "REVE" or shard.get("policy") != "REVE-only"
                or tuple(shard.get(k) for k in ("generatedAt", "snapshot")) != header
                or info != {"index": i, "size": 500, "total": len(shards)}
                or not isinstance(rows, list) or not 1 <= len(rows) <= 500
                or (i < len(shards) and len(rows) != 500)):
            raise ValueError("REVE structured shard missing or incompatible")
        for station in rows:
            loc = identifier(station.get("id"))
            if loc in station_ids:
                raise ValueError("Duplicate REVE station")
            station_ids.add(loc)
            owner = identifier((station.get("owner") or {}).get("name"))
            coord = station.get("coordinates") or {}
            lat, lon = (float(coord[k]) for k in ("latitude", "longitude"))
            if not math.isfinite(lat) or not math.isfinite(lon) or abs(lat) > 90 or abs(lon) > 180:
                raise ValueError("Invalid REVE coordinates")
            ck = key("ES", SOURCE_ID, "cpo", owner)
            sk = key("ES", SOURCE_ID, "station", loc)
            by_operator[ck] = {"id": ck, "country": "ES", "sourceOperatorId": owner, "name": owner}
            result["stations"].append({"id": sk, "country": "ES", "cpoId": ck, "sourceStationId": loc,
                                       "name": station.get("name"), "address": station.get("address"),
                                       "latitude": lat, "longitude": lon})
            evse_ids = set()
            for evse in station["evses"]:
                public = evse.get("evse_id")
                eid = identifier(public if public is not None else evse.get("id"))
                if eid in evse_ids:
                    raise ValueError("Duplicate REVE EVSE in station")
                evse_ids.add(eid)
                ek = key("ES", SOURCE_ID, "evse", [loc, eid])
                result["evses"].append({"id": ek, "country": "ES", "cpoId": ck, "stationId": sk,
                                        "sourceEvseId": eid, "officialEvseId": public if public and
                                        OFFICIAL_EVSE.fullmatch(public) else None})
                for plug in evse["connectors"]:
                    cid = identifier(plug.get("id"))
                    proof = plug.get("provenance") or {}
                    if (cid in physical_ids or proof.get("source") != "REVE"
                            or proof.get("snapshot") != header[1] or proof.get("location_id") != loc
                            or proof.get("evse_id") != public or proof.get("connector_id") != cid):
                        raise ValueError("Conflicting REVE physical connector provenance")
                    physical_ids.add(cid)
                    watts = plug.get("max_electric_power")
                    if watts is not None and (type(watts) not in (int, float)
                                              or not math.isfinite(watts) or watts <= 0):
                        raise ValueError("Invalid REVE connector power")
                    kind = {"AC_1_PHASE": "AC", "AC_2_PHASE": "AC", "AC_2_PHASE_SPLIT": "AC",
                            "AC_3_PHASE": "AC", "DC": "DC"}.get(plug.get("power_type"))
                    result["connectors"].append({
                        "id": key("ES", SOURCE_ID, "connector", [loc, eid, cid]), "evseId": ek,
                        "sourceConnectorId": cid, "officialConnectorId": cid,
                        "plugType": plug.get("standard"), "kind": kind, "powerKw": watts / 1000 if watts else None})
    result["cpos"] = list(by_operator.values())
    for section in ("cpos", "stations", "evses", "connectors"):
        result[section].sort(key=lambda row: row["id"])
    validate(result)
    return result

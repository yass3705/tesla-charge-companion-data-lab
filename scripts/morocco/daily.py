#!/usr/bin/env python3
"""Daily reading of the Moroccan networks: FastVolt, Kilowatt and TotalEnergies / Club EV-Charge.

Same public access as the readings stopped in October 2026: the page data of fastvolt.net, the public map of kilowatt.ma and
the read-only key of its official application, the guest access of the Club EV-Charge application. Serial calls, no account,
no action on a charging point, one pass; a refusal ends the network's reading and is never bypassed. Keys and tokens are never
printed nor written. A network that does not answer, or answers with far fewer stations, keeps its last file.
"""
import argparse, base64, io, json, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = "reports/morocco"
FASTVOLT, FASTVOLT_RATE = f"{HOME}/fastvolt/latest-public-map-inventory.json", f"{HOME}/fastvolt/latest-tariff-check.json"
KILOWATT, KILOWATT_RATES = f"{HOME}/kilowatt/latest-public-station-inventory.json", f"{HOME}/kilowatt/latest-native-connector-tariffs.json"
TOTAL = f"{HOME}/totalenergies/latest-native-overlay.json"
TOTAL_CLIENT = f"{HOME}/totalenergies/club-ev-charge-remote-config-keys-2026-09-26.json"
AGENT = "TeslaChargeCompanionDataLab/1.0 (+public read-only inventory)"
FASTVOLT_RATES = {"DC": 2.5, "AC": 0.5}  # MAD per minute, applied by the site of TCC (morocco-public.js)
KEEP = 0.8  # below this share of the last file, the answer is not believed


class Unusable(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def call(url, headers=None, body=None, limit=8_000_000, timeout=30):
    """(status, content type, bytes). One try: nothing is asked again after a refusal."""
    request = urllib.request.Request(url, data=body, headers={"User-Agent": AGENT, "Accept": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as r:
            data = r.read(limit + 1)
            if len(data) > limit:
                raise Unusable("answer too large")
            return r.status, r.headers.get("Content-Type", ""), data
    except urllib.error.HTTPError as error:
        return error.code, "", b""
    except OSError as error:
        raise Unusable(f"no answer: {type(error).__name__}") from None


def answer(url, **more):
    status, _, data = call(url, **more)
    if status != 200:
        raise Unusable(f"{urllib.parse.urlsplit(url).netloc} answered {status}")
    try:
        return json.loads(data)
    except ValueError:
        raise Unusable("not JSON") from None


def wanted(row, keys):
    return {k: row.get(k) for k in keys}


# FastVolt: the 97 public chargers and the tariff of the network, in the same page data.
def words(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from words(v)
    elif isinstance(value, list):
        for v in value:
            yield from words(v)
    elif isinstance(value, str):
        yield " ".join(re.sub(r"<[^>]*>|&nbsp;", " ", value).split())


def fastvolt_rates(pages):
    """The sentences of the help pages that give a price per minute, and the amounts found in them."""
    said = [w for page in ("HowIts", "FAQ") for w in words(pages.get(page)) if re.search(r"\d\s*(?:MAD|DHS?|dirhams?)\b", w, re.I)]
    amounts = sorted({float(a.replace(",", ".")) for w in said for a in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:MAD|DHS?|dirhams?)\s*(?:/|par|la)\s*min", w, re.I)})
    return [w[:400] for w in said][:12], amounts


def fastvolt():
    done = subprocess.run([sys.executable, str(ROOT / "scripts/morocco/extract_fastvolt_public_map_chargers.py")], capture_output=True, text=True, timeout=90)
    if done.returncode:
        raise Unusable(done.stderr.strip().splitlines()[-1][:160] if done.stderr.strip() else "no answer")
    report = json.loads(done.stdout)
    if report["truncated"] or not report["summary"]["production_candidate_count"]:
        raise Unusable("incomplete list")
    time.sleep(1)
    said, amounts = fastvolt_rates(answer("https://www.fastvolt.net/api/pages"))
    check = {"schema_version": 1, "observed_at": now(), "source": "https://www.fastvolt.net/api/pages (HowIts, FAQ)", "sentences": said,
             "mad_per_minute": amounts, "applied": FASTVOLT_RATES, "confirmed": set(FASTVOLT_RATES.values()) <= set(amounts)}
    return {FASTVOLT: report, FASTVOLT_RATE: check}, len([c for c in report["chargers"] if c["production_candidate"]])


# Kilowatt: the public map, then the connectors and their rates with the read-only key of the official application.
def public_key(application):
    """The anonymous key that the official application carries in clear. Only a key of this exact role is accepted."""
    with zipfile.ZipFile(io.BytesIO(application)) as outer:
        name = next((n for n in outer.namelist() if n == "ma.kilowatt.app.apk"), None)
        with zipfile.ZipFile(io.BytesIO(outer.read(name) if name else application)) as inner:
            bundle = inner.read("assets/index.android.bundle")
    for found in re.finditer(rb"eyJ[\w-]{10,200}\.(eyJ[\w-]{20,600})\.[\w-]{43}", bundle):
        try:
            claims = json.loads(base64.urlsafe_b64decode(found[1] + b"=" * (-len(found[1]) % 4)))
        except ValueError:
            continue
        if claims.get("role") == "anon" and re.fullmatch(r"[a-z]{20}", claims.get("ref") or ""):
            return found[0].decode(), claims["ref"]
    raise Unusable("the application no longer carries its public key")


CONNECTOR = ("id", "chargestation_id", "connector_id", "type", "format", "power_type", "power", "status", "active", "rate_id", "rate_price", "rate_currency", "rate_description")


def kilowatt_rates(inventory, get):
    """Every station of the public map with its connectors: a station left without an answer makes the reading unusable."""
    rows = []
    for station in [str(s["id"]) for s in inventory["stations"] if s["production_candidate"]]:
        posts = get("chargestations", {"select": "id,location_id,online,active", "location_id": "eq." + station})
        ids, connectors = [str(p["id"]) for p in posts], []
        if ids:
            connectors = get("connectors", {"select": ",".join(CONNECTOR), "chargestation_id": f"in.({','.join(ids)})"})
        rows.append({"station_id": station, "chargestations_http_status": 200, "chargestation_ids": ids, "chargestations": [wanted(p, ("id", "online", "active")) for p in posts],
                     "connectors_http_status": 200, "connectors": [wanted(c, CONNECTOR) for c in connectors]})
    rates = Counter(str(tuple(c[k] for k in ("rate_price", "rate_currency", "rate_description", "rate_id"))) for r in rows for c in r["connectors"])
    return {"schema_version": 1, "generated_at": now(), "country": "MA", "network": "Kilowatt",
            "source": {"client_package": "ma.kilowatt.app", "tables": ["chargestations", "connectors"], "method": "GET", "authentication": "public anon client key embedded in official app; key value not persisted"},
            "policy": {"read_only": True, "known_production_station_ids_only": True, "no_login": True, "no_user_data": True, "no_mutations": True, "raw_key_not_persisted": True},
            "summary": {"expected_production_stations": len(rows), "stations_queried": len(rows), "stations_http_200": len(rows), "stations_with_connector_rows": sum(bool(r["connectors"]) for r in rows),
                        "connector_rows": sum(len(r["connectors"]) for r in rows), "distinct_tariff_tuples": len(rates)},
            "tariff_distribution": [{"tuple": k, "connector_count": v} for k, v in sorted(rates.items())], "stations": rows}


def kilowatt():
    import kilowatt_public_station_inventory as public
    public.OUT = Path(args_out) / KILOWATT
    try:
        public.main()
    except (OSError, ValueError) as error:
        raise Unusable(f"public map: {type(error).__name__}") from None
    inventory = json.loads(public.OUT.read_text())
    status, _, application = call("https://d.apkpure.net/b/XAPK/ma.kilowatt.app?version=latest", {"User-Agent": "Mozilla/5.0 TCC-Public-Research/1.0", "Accept": "*/*"}, limit=300_000_000, timeout=240)
    if status != 200:
        raise Unusable(f"application file answered {status}")
    try:
        key, project = public_key(application)
    except (zipfile.BadZipFile, KeyError):
        raise Unusable("unreadable application file") from None
    headers = {"apikey": key, "Authorization": "Bearer " + key, "x-application-name": "kilowatt-go"}

    def get(table, query):
        time.sleep(0.25)
        rows = answer(f"https://{project}.supabase.co/rest/v1/{table}?{urllib.parse.urlencode(query)}", headers=headers)
        if not isinstance(rows, list):
            raise Unusable("unexpected answer")
        return rows
    rates = kilowatt_rates(inventory, get)
    return {KILOWATT: inventory, KILOWATT_RATES: rates}, rates["summary"]["connector_rows"]


# TotalEnergies / Club EV-Charge: the map, connectors, rates and status that the application shows to a guest.
STATION = ("ChargeStationID", "ChargeStationName", "ChargeStationLat", "ChargeStationLong", "ChargeStationAddress", "ChargeStationCity", "ChargeStationState", "ChargeStationCountry", "ChargeStationPIN",
           "ChargeStationOwner", "ChargeStationIsActive", "ChargeStationMoreInfo", "ChargeStationIsApproved", "StatusName", "AverageStationRating", "AccessType")
PLUG = ("ChargePointConnectorID", "ChargePointID", "ChargePointConnectorNumber", "ChargePointConnectorStatusID", "ChargePointName", "ChargePointDisplayName", "chargePointId", "chargePointName", "chargePointDisplayName",
        "ConnectorModelID", "ConnectorModelIOType", "ConnectorModelCurrentType", "ConnectorModelPower", "MaxConnectorPower", "ConnectorModelStandardName", "connectorModelPower", "ChargerModelID", "ChargerModelName",
        "chargerModelName", "OperatorDefinedMaxPower", "cpId", "CPID", "connectorId", "ConnectorId", "connectorType", "connectorChargingType", "connectorPower", "connectorStatus", "ComputedStatus",
        "CpLastReportedStatus", "ComputedStatusForCpo", "cpoName", "CpoName", "isRoaming", "IsRoaming", "rate", "preDiscountRate", "discountPercentage", "tariffType", "currencyType", "taxRateMessage", "taxInfo",
        "serviceFeeApplyType", "ServiceFee", "penaltyFee", "maxDuration", "maxSoc", "superfastAndFast", "locationId", "identifier", "todTariff", "target")
STATE = ("ChargePointId", "ChargePointConnectorNumber", "CpLastReportedStatus", "ComputedStatus", "ComputedStatusForCpo", "IsPublished", "HasMaintenance", "ErrorCode", "Error", "StatusName", "status", "message")
kept = lambda row, keys: {k: v for k, v in row.items() if k in keys}


def objects(value):
    if isinstance(value, dict):
        yield value
        value = list(value.values())
    if isinstance(value, list):
        for v in value:
            yield from objects(v)


def plugs(value):
    seen, out = set(), []
    for row in objects(value):
        k = set(row)
        if (k & {"ChargePointName", "ChargePointDisplayName"} and "ChargePointConnectorNumber" in k) or (k & {"cpId", "CPID"} and k & {"connectorId", "ConnectorId"}) \
                or (k & {"chargePointName", "chargePointDisplayName"} and "connectorId" in k):
            row = kept(row, PLUG)
            mark = json.dumps(row, sort_keys=True, default=str)
            if mark not in seen:
                seen.add(mark)
                out.append(row)
    return out


def total_report(get):
    meta = {"status": 200}
    stations = get("/asset/mobile/get-map-info", {})
    results = []
    for s in [x for x in stations if isinstance(x, dict) and isinstance(x.get("ChargeStationID"), (int, str))] if isinstance(stations, list) else []:
        ident = s["ChargeStationID"]
        detail = next((d for d in (kept(x, STATION) for x in objects(get("/asset/chargestation/getbyid", {"ChargeStationID": ident}))) if d), {})
        found = plugs(get("/mobileTariffTax/mobile/get-connector-info", {"ChargeStationID": ident, "IsRoaming": "false", "idTag": "", "numotype": "ocpp", "isSocRequired": "false"}))
        live = []
        for c in found:
            first = lambda *keys: next((c[k] for k in keys if c.get(k) not in (None, "")), None)
            post = first("chargePointName", "chargePointDisplayName", "ChargePointName", "ChargePointDisplayName", "cpId", "CPID")
            number = first("connectorId", "ConnectorId", "ChargePointConnectorNumber")
            if post is not None and number is not None:
                said = get("/status/api/get-connector-status", {"cpid": post, "connectorId": number, "IsRoaming": "false", "CpoName": ""})
                live.append({"cpid": post, "connectorId": number, "status_meta": meta, "safe_status": next((d for d in (kept(x, STATE) for x in objects(said)) if d), {})})
        results.append({"station_id": ident, "name": s.get("ChargeStationName"), "lat": s.get("ChargeStationLat"), "lon": s.get("ChargeStationLong"), "access_type": s.get("AccessType"),
                        "detail_meta": meta, "detail": detail, "connector_meta": meta, "connectors": found, "live_status": live})
    all_plugs = [c for r in results for c in r["connectors"]]
    return {"schema_version": 1, "generated_at": now(), "country": "MA", "network": "TotalEnergies / Club EV-Charge", "source_client": {"package": "com.namp.totalev", "version": "3.00.12"},
            "policy": {"intended_public_guest_client_flow_only": True, "no_user_account": True, "no_credentials": True, "no_otp": True, "token_value_persisted": False, "public_remote_config_id_value_persisted": False,
                       "station_ids_from_official_guest_inventory_only": True, "no_identifier_enumeration": True, "read_only_only": True, "no_charging_payment_or_account_actions": True, "raw_response_bodies_persisted": False},
            "bootstrap": meta, "inventory": {**meta, "item_count": len(results)}, "station_count": len(results), "results": results,
            "summary": {"detail_200": len(results), "connector_200": len(results), "connectors_extracted": len(all_plugs), "live_status_200": sum(len(r["live_status"]) for r in results),
                        "priced_connectors": sum(isinstance(c.get("rate"), (int, float)) and bool(c.get("currencyType")) for c in all_plugs),
                        "tariff_types": sorted({str(c["tariffType"]) for c in all_plugs if c.get("tariffType")}), "currencies": sorted({str(c["currencyType"]) for c in all_plugs if c.get("currencyType")})}}


def totalenergies():
    base, kind = "https://csmstotalenergiesma.numocity.com", {"Content-Type": "application/json; charset=utf-8", "deviceType": "Mobile1", "language": "fr", "User-Agent": "TCC-ClubEVCharge-PublicClient/1.0"}
    guest = json.loads((ROOT / TOTAL_CLIENT).read_text())["safe_values"]["userID"]
    opened = answer(base + "/token/admin/v1/requesttoken", headers={**kind, "authorization": ""}, body=json.dumps({"id": guest, "idTag": ""}, separators=(",", ":")).encode())
    token = (opened.get("Document") or {}).get("token") if isinstance(opened, dict) else None
    if not token:
        raise Unusable("guest access not opened")

    def get(path, query):
        time.sleep(0.25)
        return answer(base + path + ("?" + urllib.parse.urlencode(query) if query else ""), headers={**kind, "authorization": "Bearer " + token})
    report = total_report(get)
    return {TOTAL: report}, report["summary"]["priced_connectors"]


def size(path, root):
    """What the last file of a network held, counted as its reader counts."""
    d = json.loads((root / path).read_text())
    return {FASTVOLT: lambda: d["summary"]["production_candidate_count"], KILOWATT_RATES: lambda: d["summary"]["connector_rows"], TOTAL: lambda: d["summary"]["priced_connectors"]}[path]()


NETWORKS = {"FastVolt": (fastvolt, FASTVOLT), "Kilowatt": (kilowatt, KILOWATT_RATES), "TotalEnergies": (totalenergies, TOTAL)}
args_out = None


def run(out, networks=NETWORKS, root=ROOT):
    """Writes the files of every network read well. Returns the lines of the report and the names that failed."""
    lines, failed = [], []
    for name, (read, measured) in networks.items():
        before = size(measured, root)
        try:
            files, count = read()
            if count < KEEP * before:
                raise Unusable(f"{count} instead of {before}")
        except (Unusable, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as error:
            failed.append(name)
            lines.append(f"{name}: last file kept ({error if isinstance(error, Unusable) else type(error).__name__})")
            for path in (KILOWATT,) if name == "Kilowatt" else ():
                if Path(out).resolve() != root and (Path(out) / path).exists():
                    (Path(out) / path).unlink()
            continue
        for path, report in files.items():
            (Path(out) / path).parent.mkdir(parents=True, exist_ok=True)
            (Path(out) / path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        lines.append(f"{name}: {count} (before: {before})")
        check = files.get(FASTVOLT_RATE)
        if check and not check["confirmed"]:
            failed.append("FastVolt tariff")
            lines.append(f"FastVolt tariff: {FASTVOLT_RATES} not found on its help page, found {check['mad_per_minute']}: {check['sentences'][:3]}")
    return lines, failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="folder that receives the files, under the same paths as the repository")
    args_out = parser.parse_args().out
    told, bad = run(args_out)
    print("\n".join(told))
    for name in bad:
        print(f"::warning::Morocco, {name}: to look at")
    sys.exit(1 if bad else 0)

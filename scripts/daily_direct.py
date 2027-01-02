#!/usr/bin/env python3
"""Daily collection of French operators: Bump, Ze-Watt, IZIVIA FAST, IONITY, Powerdot, Allego, Freshmile's platform (E.Leclerc included) and three published price pages.

One command per source. It reads the operator with its reviewed method, then writes the usual
collection package (manifest.json + objects/) that Production already knows how to verify.
A refusal (401/403) holds the source until someone relaunches it by hand; a rate limit is waited for.
"""
import argparse, csv, gzip, hashlib, html, io, json, math, os, re, subprocess, sys, tempfile, time, urllib.request, zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGISTER = "https://proxy.transport.data.gouv.fr/resource/consolidation-transport-irve-statique"
WORKFLOW = ".github/workflows/v9-daily-direct.yml"
UNREADABLE = 0.05  # share of stations a source may leave without a readable answer


class Stop(RuntimeError):
    """The provider refused or asked to wait."""

    def __init__(self, status, retry=None):
        super().__init__(f"provider answered HTTP {status}")
        self.status, self.retry = status, retry


def now():
    return datetime.now(timezone.utc)


def iso():
    return now().isoformat().replace("+00:00", "Z")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def packed(document):
    return gzip.compress(json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0)


def bounded(label, missing, total):
    if not total or missing > UNREADABLE * total:
        raise ValueError(f"{label}: {missing} unreadable of {total}")


def pack(out, source, files, primary):
    """The same package as the other collections, checked again by stage_v9_collection.verified_files."""
    rows = [{"path": p, "bytes": len(b), "sha256": sha(b)} for p, b in sorted(files.items())]
    digest = sha(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode())
    prefix = f"objects/{source.replace(':', '_')}/{digest}/"
    for path, raw in files.items():
        target = out / (prefix + path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    row = {"source": source, "module": "daily_direct", "status": "ok", "artifact": prefix + primary, "sha256": sha(files[primary]),
           "artifact_set_sha256": digest, "files": rows}
    (out / "manifest.json").write_text(json.dumps({"schema_version": 1, "created_at": iso(), "status": "complete", "sources": [row]}, indent=2) + "\n")
    return {"files": len(files), "bytes": sum(map(len, files.values()))}


def legacy_module(legacy, name):
    sys.path[:0] = [str(legacy), str(legacy / "scripts")]
    return __import__(f"v9_rebuild.{name}", fromlist=[name])


def tree(folder, paths):
    return {str(p): (folder / p).read_bytes() for p in paths}


def zewatt(legacy, work):
    module = legacy_module(legacy, "zewatt")
    out = work / "zewatt"
    try:
        module.run(out)
    except (RuntimeError, ValueError):
        note = out / "zewatt-diagnostic.json"
        report = json.loads(note.read_text()) if note.exists() else {}
        print(json.dumps(report, sort_keys=True))
        if report.get("providerStop"):
            raise Stop(report["providerStop"]["status"], report["providerStop"].get("retryAfterSeconds"))
        raise
    summary = json.loads((out / module.SUMMARY).read_text())
    report = {k: summary.get(k) for k in ("staticSerials", "uniqueSerials", "companyOk", "directGuestStations", "accountOrRoamingOnlyStations")}
    report["unavailable"] = dict(Counter(f"{r['http']}:{r['errorKind']}" for r in summary["unavailableSerials"]))
    return tree(out, (module.DATA, module.SUMMARY, module.OFFERS, module.EXTRACT, module.COMPILE)), str(module.DATA), report


def ionity(legacy, work):
    module = legacy_module(legacy, "ionity")
    out = work / "ionity"
    states = {}
    try:
        module.run(out)
    except RuntimeError:
        receipt = json.loads((out / "ionity-partial/receipt.json").read_text())
        for row in receipt["countries"]:
            states[row["country"]] = {k: row[k] for k in ("status", "reason", "httpStatus", "shapeReason", "locationUuid", "retryAfterSeconds") if row.get(k) is not None}
            if row.get("reason") in ("provider_refused", "provider_rate_limited", "provider_retry_after"):
                raise Stop(row.get("httpStatus") or 429, row.get("retryAfterSeconds"))
    # Countries are independent: a readable one is never lost because another one is not.
    good = [c for c in module.COUNTRIES if states.get(c, {}).get("status", "verified_independent_country") == "verified_independent_country"]
    files, report = {}, {"countries": states}
    for country in good:
        data = module.validate_country(out, country)
        files[str(module.output_path(country))] = (out / module.output_path(country)).read_bytes()
        report[country] = {"locations": len(data["locations"]), "connectors": sum(len(x["connectors"]) for x in data["locations"]),
                           "withoutPrice": sum(not x["connectors"] for x in data["locations"])}
        # What the operator publishes beside the energy price, value by value.
        seen = Counter()
        for x in data["locations"]:
            for c in x["connectors"]:
                context = c.get("directTariffObservation") or {}
                fields = {k: v for k, v in (context.get("observedFields") or {}).items() if k not in ("adhocPrice", "status")}
                seen[json.dumps({"fields": fields, "held": context.get("heldFields")}, sort_keys=True)[:600]] += 1
        report[country]["published"] = [{"count": n, "fields": k} for k, n in seen.most_common(12)]
    if "FR" not in good:
        raise ValueError("IONITY France unreadable: " + json.dumps(states))
    return files, str(module.output_path("FR")), report


def bump(legacy, work):
    module = legacy_module(legacy, "bump_tariffs")
    checkpoint = work / "bump-checkpoint.json"
    for attempt in range(3):
        out = work / f"bump{attempt}"
        digest = sha(checkpoint.read_bytes()) if checkpoint.exists() else None
        try:
            module.run(out, checkpoint=checkpoint, checkpoint_sha256=digest)
            break
        except (RuntimeError, ValueError) as error:
            detail = getattr(error, "bounded_bump_diagnostic", {})
            print(json.dumps(detail, sort_keys=True, default=str)[:4000])
            statuses = [s for s in detail.get("httpStatuses") or [] if isinstance(s, int)]
            wait = (json.loads(checkpoint.read_text()).get("notBefore") or 0) - time.time() if checkpoint.exists() else 0
            refused = [s for s in statuses if s in (401, 403)]
            if refused or 429 in statuses or wait > 300:
                raise Stop(refused[0] if refused else 429, max(0, int(wait)))
            if attempt == 2 or not checkpoint.exists():
                raise
            time.sleep(max(20, wait))
    counts = json.loads((out / module.REPORT).read_text())["counts"]
    return tree(out, module.FILES), str(module.TCC), {k: counts.get(k) for k in ("franceStations", "francePoints", "rankablePoints", "pointsWithTariff") if k in counts}


def download(url, target, tries=3):
    """A transfer cut on the way is asked again; a refusal is not (curl only repeats its own list of passing errors)."""
    for left in reversed(range(tries)):
        code = subprocess.run(["curl", "-fsSL", "--retry", "3", "--retry-delay", "5", "--max-time", "600", url, "-o", str(target)]).returncode
        if not code:
            return
        if code not in (18, 56, 92) or not left:
            target.unlink(missing_ok=True)  # Never half a register.
            raise RuntimeError(f"curl exit {code}: {url}")
        time.sleep(10)


def register(work):
    """National register as published today: one row per charging point."""
    raw = work / "register.csv"
    if not raw.exists():
        download(REGISTER, raw)
    with raw.open(encoding="utf-8-sig", newline="") as stream:
        head = stream.readline()
        stream.seek(0)
        yield from csv.DictReader(stream, delimiter=max(",;\t", key=head.count))


def key(code):
    return re.sub(r"[^A-Z0-9]", "", str(code or "").upper())


def spot(row):
    lon, lat = row.get("consolidated_longitude") or row.get("longitude"), row.get("consolidated_latitude") or row.get("latitude")
    if not (lon and lat):
        lon, lat = json.loads(row["coordonneesXY"])
    lon, lat = float(lon), float(lat)
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise ValueError("coordinates")
    return lat, lon


def izivia(legacy, work):
    module = legacy_module(legacy, "izivia_fast")
    stations, odd = {}, 0
    for row in register(work):
        sid = key(row.get("id_station_itinerance"))
        if not re.fullmatch(r"FRIZFPFAST\d+", sid):
            continue
        try:
            lat, lon = spot(row)
        except (ValueError, KeyError, TypeError):
            odd += 1
            continue
        here = stations.setdefault(sid, {"stationId": sid, "network": "IZIVIA FAST", "name": row["nom_station"], "address": row["adresse_station"], "lat": lat, "lon": lon, "pdcIds": []})
        here["pdcIds"].append(key(row.get("id_pdc_itinerance")))
    if not 500 <= len(stations) <= 5000:
        raise ValueError(f"IZIVIA FAST register scope: {len(stations)} stations")
    folder = work / "izivia"
    for name in (module.CAPTURE_SCRIPT, module.PROBE):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes((legacy / name).read_bytes())
    (folder / module.NATIONAL).parent.mkdir(parents=True, exist_ok=True)
    (folder / module.NATIONAL).write_bytes(packed({"stations": sorted(stations.values(), key=lambda s: s["stationId"])}))
    ran = subprocess.run([sys.executable, str(folder / module.CAPTURE_SCRIPT)], cwd=folder, capture_output=True, text=True, timeout=5400)
    if ran.returncode:
        status = re.search(r"HTTP (401|403|429)", ran.stderr)
        if status:
            raise Stop(int(status[1]))
        raise RuntimeError("IZIVIA capture failed: " + ran.stderr.strip()[-600:])
    capture = json.loads(gzip.decompress((folder / module.TEMP_CAPTURE).read_bytes()))
    summary = capture["summary"]
    if {s["stationId"] for s in capture["stations"]} != set(stations):
        raise ValueError("IZIVIA capture lost stations")
    unreadable = summary["statuses"].get("pricing_request_failed", 0) + summary["detailFailureCount"]
    bounded("IZIVIA FAST", unreadable, len(stations))
    if summary["statuses"].get("direct_price_published", 0) < 0.8 * len(stations):
        raise ValueError(f"IZIVIA FAST prices missing: {summary['statuses']}")
    report = {"registerStations": len(stations), "registerRowsWithoutPosition": odd, "statuses": summary["statuses"], "texts": summary["directTexts"]}
    return {"izivia-fast-france.json.gz": packed({"schemaVersion": 1, "dataset": "izivia-fast-direct-france", "country": "FR", "generatedAt": summary["capturedAt"],
                                                  "source": summary["source"], "summary": summary, "stations": capture["stations"]})}, "izivia-fast-france.json.gz", report


def powerdot(legacy, work):
    from powerdot_direct_daily import collect
    document, report = collect(register(work), Stop)
    return {"powerdot-france.json.gz": packed(document)}, "powerdot-france.json.gz", report


def freshmile(legacy, work):
    from freshmile_stations_daily import collect
    document, report = collect(register(work), Stop, bounded, iso)
    return {"freshmile-stations-france.json.gz": packed(document)}, "freshmile-stations-france.json.gz", report


def qualicharge(legacy, work):
    from qualicharge_tariffs_daily import collect
    document, report = collect(Stop, iso)
    return {"qualicharge-tariffs-france.json.gz": packed(document)}, "qualicharge-tariffs-france.json.gz", report


def irvetexts(legacy, work):
    """Prices written in words in the national register, as each operator declares them (field "tarification")."""
    groups, seen = {}, Counter()
    for row in register(work):
        text, code = " ".join((row.get("tarification") or "").split()), key(row.get("id_pdc_itinerance"))
        if not re.search(r"\d", text) or not re.match(r"[A-Z]{2}[A-Z0-9]{3}", code):
            continue
        seen["with a figure"] += 1
        if len(text) > 400 or re.search(r"https?:|www\.|@", text):
            continue
        here = groups.setdefault((text, row.get("nom_operateur") or "", row.get("datagouv_dataset_id") or ""), {"evses": set(), "updated": Counter()})
        here["evses"].add(code)
        here["updated"][(row.get("date_maj") or "")[:10]] += 1
    rows = [{"text": text, "operator": who, "dataset": dataset, "oldest": min(g["updated"]), "newest": max(g["updated"]), "evses": sorted(g["evses"])} for (text, who, dataset), g in sorted(groups.items())]
    report = {**seen, "wordings": len(rows), "points": len({c for r in rows for c in r["evses"]})}
    if report["points"] < 10000:
        raise ValueError(f"register texts too few: {report}")
    return {"irve-price-texts-france.json.gz": packed({"schemaVersion": 1, "dataset": "irve-price-texts-france", "country": "FR", "generatedAt": iso(), "source": REGISTER, "rows": rows})}, "irve-price-texts-france.json.gz", report


def iziviamap(legacy, work):
    from izivia_map_weekly import collect
    document, report = collect(Stop, iso, register(work), spot, key, KEPT)
    return {"izivia-map-france.json.gz": packed(document)}, "izivia-map-france.json.gz", report


def allego_names(code):
    """Names a charging point may bear in the operator's public price application, the charger before its plug."""
    return list(dict.fromkeys([re.sub(r"(P\d|\d)$", "", code), code]))


def allego(legacy, work):
    """Every French point under Allego's codes, one question per charger, in the operator's public price application."""
    import allego_dxp_national as dxp
    import allego_normalize_v8 as rules
    points = {}
    for row in register(work):
        code = key(row.get("id_pdc_itinerance"))
        if not re.fullmatch(r"FRALLEGO\d+(P\d)?|FREVCE\d+", code):
            continue
        power = dxp._float(row.get("puissance_nominale"))
        points[code] = {"evseId": code, "stationId": key(row.get("id_station_itinerance")) or None, "stationName": row.get("nom_station"), "address": row.get("adresse_station"),
                        "powerKwPublished": power, "powerKw": power, "kind": "DC" if power and power > 22.5 else "AC", "source": "irve-national"}
    if len(points) < 3000:
        raise ValueError(f"Allego register scope: {len(points)} points")
    secret, halt, asked = dxp.capture_public_client_key(), [], Counter()

    def ask(charger):
        for name in charger:
            if halt:
                raise halt[0]
            status, body = dxp.call_dxp(name, secret)
            asked[status] += 1
            if status in (401, 403, 429):
                halt.append(Stop(status))
                raise halt[0]
            if status == 200:
                return name, status, body
            time.sleep(.05)
        return None, status, ""

    chargers = {}
    for code in points:
        chargers.setdefault(tuple(allego_names(code))[:1], []).append(code)
    order = sorted(chargers.values())
    with ThreadPoolExecutor(max_workers=8) as pool:
        answers = list(pool.map(lambda codes: ask(list(dict.fromkeys(n for c in codes for n in allego_names(c)))), order))
    evses, families = [], {}
    for codes, (name, status, body) in zip(order, answers):
        dxp.candidate_ids, dxp.call_dxp = (lambda _: [name]), (lambda *_: (status, body))
        for code in codes:
            evse = dxp.resolve_evse(points[code], secret)
            if code.startswith("FRALLEGO") and evse.get("isOwnNetwork") is False:
                # Run by Allego under its own code for a partner's site: the application's price is the operator's own.
                evse.update(isOwnNetwork=None, partnerSite=True)
            evse = rules.normalize_evse(evse)
            evses.append(evse)
            family = families.setdefault(re.match(r"FR[A-Z]+", code)[0], Counter())
            family["priced" if evse["rankableDirect"] else evse["blockingReason"]] += 1
            if evse["rankableDirect"]:
                family[f"{evse['kind']} {evse['directEurPerKwh']} + {(evse['feePolicy'] or {}).get('ratePerMinuteEur', 0)}/min"] += 1
    odd = Counter(json.dumps([e["blockingReason"], e["allDirectRateCandidatesEurPerKwh"], e["feeCandidates"], e["maxPowerKw"]]) for e in evses if not e["rankableDirect"] and e["dxpStatus"] == 200)
    report = {"registerPoints": len(points), "chargers": len(chargers), "answers": dict(asked), "families": families, "notUsed": odd.most_common(25)}
    print(json.dumps(report))
    if sum(e["rankableDirect"] for e in evses) < 1000:
        raise ValueError("Allego: too few points with a price")
    stations = dxp.build_stations(evses)
    document = {"schemaVersion": "3.1.0", "dataset": "allego-direct-operated-evse-france", "generatedAt": iso(), "operator": "Allego", "country": "FR",
                "matchPolicy": {"exactEvseIdFirst": True, "operatorMustBeAllego": True}, "counts": report, "stations": stations}
    return {"allego_direct_stations_france.json.gz": packed(document)}, "allego_direct_stations_france.json.gz", report


def pages(legacy, work):
    """Published price pages of Interparking, Indigo and AlterBase: each operator stands alone, a new price is news."""
    module = legacy_module(legacy, "france_fixed_secondary")
    folder = work / "pages"
    for path in (module.SCRIPT, *module.DATA):
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes((legacy / path).read_bytes())
    subprocess.run([sys.executable, str(folder / module.SCRIPT)], cwd=folder, capture_output=True, text=True, timeout=300)
    rows = json.loads((folder / module.REPORT).read_text())["results"]
    good, report = [], {}
    for operator, paths in module.OPERATORS.items():
        mine = [r for r in rows if r["operator"] == operator]
        report[operator] = [{k: r.get(k) for k in ("status", "reasonKind", "httpStatus", "values") if r.get(k) is not None} for r in mine]
        if len(mine) == len(paths) and all(r["status"] in ("unchanged", "changed") for r in mine):
            good += paths
    if not good:
        raise ValueError("no page readable: " + json.dumps(report))
    for operator, found in report.items():
        if any("reasonKind" in r for r in found):
            print(f"::warning::{operator} not read: {json.dumps(found)}")
    return tree(folder, [module.REPORT, *good]), str(module.REPORT), report


STATIONS_E = "https://stations-e.com/fr/tarification"


def stations_e_grid(page):
    """The whole published grid: card payment, free badge and both monthly plans, one column each."""
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S))))
    text = text[text.index("Comparez tous nos tarifs"):]
    amount = r"(\d+[,.]\d+) ?€"

    def one(pattern):
        found = re.findall(pattern, text)
        if len(found) != 1:
            raise ValueError(f"Stations-e grid changed: {pattern[:60]} found {len(found)} times")
        return [round(float(v.replace(",", ".")), 4) for v in (found[0] if isinstance(found[0], tuple) else (found[0],))]
    monthly = one(rf"Sans le badge Stations-e .*?Badge universel Stations-e Gratuit .*?Formule Express-e {amount} ?/ mois .*?Formule Access-e {amount} ?/ mois")
    slow, fast = (one(rf"Bornes {name} " + " ".join([rf"{amount} ?/ kWh"] * 4)) for name in ("22AC ou 24DC", "50DC"))
    parking = one(r"Gratuit les (\d+) premières minutes puis au-delà (\d+[.,]\d+) ?€ ?/ ?minutes? ?; Pas de facturation entre 23h et 7h sur les bornes 22 ?AC")
    if "Tout kWh entamé est dû" not in text or not all(0.1 <= v <= 1.5 for v in slow + fast) or not all(0 < v < 30 for v in monthly):
        raise ValueError("Stations-e grid out of range")
    return monthly, slow, fast, parking


def stations_e(legacy, work):
    rules, seen = Path("data/operator_direct/stations_e_tariff_rules_france.json"), Path("reports/fixed-tariff-refresh-france-core-latest.json")
    page = subprocess.run(["curl", "-fsSL", "--max-time", "60", "-w", "\\n%{http_code}", STATIONS_E], capture_output=True, text=True)
    if page.returncode:
        status = page.stdout[-3:]
        if status in ("401", "403", "429"):
            raise Stop(int(status), None)
        raise ValueError(f"Stations-e page unreadable (HTTP {status})")
    (express, access), slow, fast, (grace, late) = stations_e_grid(page.stdout)
    doc = json.loads((Path(__file__).resolve().parents[1] / rules).read_text())
    plans = (doc["directPayment"], doc["offers"]["badgeUniversal"], doc["offers"]["expressE"], doc["offers"]["accessE"])
    for plan, a, b in zip(plans, slow, fast):
        plan.update(ac22OrDc24EurPerKwh=a, dc50EurPerKwh=b)
    plans[2]["monthlyFeeEur"], plans[3]["monthlyFeeEur"] = express, access
    doc["postChargeParking"].update(graceMinutes=int(grace), eurPerMinuteAfterGrace=late)
    at = iso()
    doc.update(energyRounding="started_kwh", source=STATIONS_E, retrievedAt=at, refresh={"mode": "automatic_official_page_parser", "source": STATIONS_E, "refreshedAt": at, "lastResult": "validated"})
    report = {"monthly": [express, access], "22AC_or_24DC": slow, "50DC": fast, "parking": [grace, late]}
    encode = lambda value: (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    return {str(rules): encode(doc), str(seen): encode({"generatedAt": at, "results": [{"operator": "STATIONS-E", "status": "validated", "values": report}]})}, str(seen), report


SOURCES = {"stationse": ("FR:fixed_tariff_core", stations_e), "pages": ("FR:fixed_tariff_secondary", pages), "zewatt": ("FR:zewatt", zewatt), "ionity": ("FR:ionity_direct_family", ionity), "bump": ("FR:bump_tariffs", bump),
           "izivia": ("FR:izivia_fast_direct", izivia), "powerdot": ("FR:powerdot_direct", powerdot), "allego": ("FR:allego_register", allego), "freshmile": ("FR:freshmile_stations", freshmile),
           "qualicharge": ("FR:qualicharge_tariffs", qualicharge), "iziviamap": ("FR:izivia_map", iziviamap), "irvetexts": ("FR:irve_price_texts", irvetexts)}
KEPT = {}  # What this workflow last read, for a source read in several days.


def last_reading(name, file):
    """The last collection of this source recorded by this workflow on main."""
    slug = next(c["slug"] for c in json.loads((HERE.parent / "config/daily_direct_sources.json").read_text()) if c["source"] == name)
    for item in github(f"actions/artifacts?name=tcc-v9-collection-{slug}&per_page=20")["artifacts"]:
        if item["expired"] or item["workflow_run"]["head_branch"] != "main" or github(f"actions/runs/{item['workflow_run']['id']}")["path"] != WORKFLOW:
            continue
        with zipfile.ZipFile(io.BytesIO(github(f"actions/artifacts/{item['id']}/zip", True))) as archive:
            return json.loads(gzip.decompress(archive.read(next(n for n in archive.namelist() if n.endswith(file)))))
    return {}


def github(path, binary=False):
    raw = subprocess.run(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"], check=True, capture_output=True, timeout=90).stdout
    return raw if binary else json.loads(raw)


def previous(name):
    """Last recorded state of this source in this workflow on main."""
    for item in github(f"actions/artifacts?name=tcc-daily-direct-state-{name}&per_page=20")["artifacts"]:
        if item["expired"] or item["workflow_run"]["head_branch"] != "main":
            continue
        if github(f"actions/runs/{item['workflow_run']['id']}")["path"] != WORKFLOW:
            continue
        with zipfile.ZipFile(io.BytesIO(github(f"actions/artifacts/{item['id']}/zip", True))) as archive:
            return json.loads(archive.read("state.json"))
    return {}


def held(state, at, by_hand):
    if state.get("notBefore", 0) > at:
        return f"the operator asked to wait until {datetime.fromtimestamp(state['notBefore'], timezone.utc):%d/%m %H:%M} UTC"
    if state.get("status") == "refused" and not by_hand:
        return f"access refused by the operator (HTTP {state['httpStatus']}); relaunch by hand once it is settled"
    return None


def execute(name, legacy, out, state, by_hand):
    source, method = SOURCES[name]
    prior = previous(name) if os.environ.get("GH_TOKEN") else {}
    if not by_hand and prior.get("status") == "ok" and (now() - datetime.fromisoformat(prior["at"].replace("Z", "+00:00"))).total_seconds() < 18 * 3600:
        print(f"{source} already read at {prior['at']}")
        state.write_text(json.dumps(prior))
        return 0
    reason = held(prior, time.time(), by_hand)
    if reason:
        print(f"::warning::{source} not read: {reason}")
        state.write_text(json.dumps(prior))
        return 0 if prior.get("notBefore") else 1
    if name == "iziviamap" and os.environ.get("GH_TOKEN"):
        KEPT.update(last_reading(name, "izivia-map-france.json.gz"))
    for secret in ("GH_TOKEN", "GITHUB_TOKEN"):
        os.environ.pop(secret, None)
    record, code = {"source": source, "at": iso()}, 0
    try:
        with tempfile.TemporaryDirectory() as folder:
            files, primary, report = method(legacy.resolve(), Path(folder).resolve())
        out.mkdir(parents=True)
        record.update(status="ok", report=report, package=pack(out, source, files, primary))
    except Stop as stop:
        wait = max(stop.retry or 0, 900) if stop.status not in (401, 403) else stop.retry or 0
        record.update(status="refused" if stop.status in (401, 403) else "asked_to_wait", httpStatus=stop.status, notBefore=int(time.time() + wait) if wait else 0)
        print(f"::error::{source}: {stop}")
        code = 1
    except (RuntimeError, ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        record.update(status="failed", reason=f"{type(error).__name__}: {error}"[:800])
        print(f"::error::{source}: {record['reason']}")
        code = 1
    state.write_text(json.dumps(record, ensure_ascii=False))
    print(json.dumps(record, ensure_ascii=False, indent=1))
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=sorted(SOURCES), required=True)
    parser.add_argument("--legacy", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--by-hand", action="store_true")
    a = parser.parse_args()
    sys.path.insert(0, str(HERE))
    raise SystemExit(execute(a.source, a.legacy, a.out, a.state, a.by_hand))

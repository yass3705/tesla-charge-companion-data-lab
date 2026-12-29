#!/usr/bin/env python3
"""Which Tesla stations should the Mac read again? A daily answer from public official files.

France (QualiCharge), Germany (Mobilithek, CC0) and the Netherlands (NDW) publish the Supercharger price
paid by OTHER cars. It is never the price of a Tesla driver and is never shown by TCC: only the DAY it changes
is used, because both prices change together (245 of 252 changes in France between October and December 2026).
The other countries have no such file: a wave seen in one of the three is taken as a wave everywhere.
"""
import argparse, collections, csv, datetime, gzip, hashlib, io, json, math, re, sys, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

from german_mobilithek_feeds import PORTAL, fetch, nodes, publication

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/tesla/price-watch"
PARIS = ZoneInfo("Europe/Paris")
FRANCE = "https://proxy.transport.data.gouv.fr/resource/qualicharge-irve-ocpi-tarifs"
GERMANY = "953828817873125376"
NETHERLANDS = "https://opendata.ndw.nu/charging_point_{}_ocpi.json.gz"
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; open-data-reader/1.0)", "Accept": "*/*"}
NAMES = {"BE": "Belgique", "CH": "Suisse", "DE": "Allemagne", "ES": "Espagne", "FR": "France", "GB": "Royaume-Uni",
         "IT": "Italie", "LU": "Luxembourg", "MA": "Maroc", "NL": "Pays-Bas", "PT": "Portugal"}
MINIMUM = {"FR": 230, "DE": 280, "NL": 45}  # A shorter list is a broken file, not a closed network.
WAVE, RADIUS = 0.25, 400


def download(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=240) as reply:
        raw = reply.read()
    return gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw


def day(stamp):
    """Local day of an official date."""
    if not stamp:
        return None
    moment = datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    return moment.replace(tzinfo=moment.tzinfo or datetime.timezone.utc).astimezone(PARIS).date().isoformat()


def quarter(text):
    return int(text[:2]) * 4 + int(text[3:5]) // 15


def hours(windows):
    """Price of each quarter of an hour; the first window given for a moment wins."""
    out = [None] * 96
    for start, end, price in windows:
        a, b = quarter(start or "00:00"), quarter(end or "24:00") or 96
        for i in range(a, b) if a < b else [*range(a, 96), *range(b)]:
            if out[i] is None:
                out[i] = round(float(price), 4)
    return out


def ocpi_windows(tariff):
    for element in tariff.get("elements") or []:
        rule = {k: v for k, v in (element.get("restrictions") or {}).items() if v}
        if len(rule.get("day_of_week") or []) == 7:
            del rule["day_of_week"]
        for part in element.get("price_components") or []:
            if part["type"] == "ENERGY" and not set(rule) - {"start_time", "end_time"}:
                yield rule.get("start_time"), rule.get("end_time"), part["price"]


def datex_windows(rate):
    timed, base = [], []
    for part in rate.get("energyPrice") or []:
        if (part.get("priceType") or {}).get("value") != "pricePerKWh":
            continue
        slots = [s for v in (part.get("overallPeriod") or {}).get("validPeriod") or [] for s in v.get("recurringTimePeriodOfDay") or []]
        timed += [(s["startTimeOfPeriod"][:5], s["endTimeOfPeriod"][:5], part["value"]) for s in slots]
        if not slots:
            base.append((None, None, part["value"]))
    return timed + base


def mark(price_lists):
    """Short print of the prices of a place; the same prices give the same print."""
    return hashlib.sha256(json.dumps(sorted(price_lists, key=str)).encode()).hexdigest()[:16]


def read_france(raw, inventory, now):
    """One row per station of the national list, with the lists in force on its own charging points."""
    csv.field_size_limit(10 ** 9)
    code = lambda c: re.sub("[^A-Z0-9]", "", c.upper())
    points, coming = {}, collections.Counter()
    for line in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        tariff = json.loads(line["raw"])
        if tariff.get("party_id") != "TSL" or line["end"]:
            continue
        since = day(line["start"].replace(" ", "T"))
        codes = [code(c) for c in json.loads(line["id_pdc_itinerance"] or "[]")]
        if since > now:
            coming[since] += len(codes)
            continue
        for c in codes:
            if c not in points or points[c][0] < since:
                points[c] = since, hours(ocpi_windows(tariff))
    places, known = [], set()
    for row in inventory:
        codes = {code(c) for group in row[8] for c in group[6]}
        known |= codes
        found = [points[c] for c in codes if c in points]
        if found:
            places.append({"place": row[0], "name": row[1], "lat": row[3], "lon": row[4], "since": max(f[0] for f in found), "mark": mark({json.dumps(f[1]) for f in found})})
    return places, {"announced": dict(coming), "pointsOutsideTheNationalList": len(set(points) - known)}


def read_germany(offer, document):
    if offer.get("standardLicense") != "http://dcat-ap.de/def/licenses/cc-zero" or not str(offer.get("accessRights")).endswith("/PUBLIC"):
        raise ValueError("the German file is no longer open data")
    places = []
    for site in nodes(document, "energyInfrastructureSite"):
        rates = [r for r in nodes(site, "energyRate") if (r.get("ratePolicy") or {}).get("value") == "adHoc"]
        where = next((p for p in nodes(site, "coordinatesForDisplay")), None) or next((p for p in nodes(site, "pointCoordinates")), None)
        if not rates or not where:
            continue
        name = next((v["value"] for n in nodes(site, "name") for v in (n or {}).get("values") or [] if v.get("value")), None)
        places.append({"place": str(site.get("idG")), "name": name, "lat": where["latitude"], "lon": where["longitude"],
                       "since": max(day(r["lastUpdated"]) for r in rates), "mark": mark({json.dumps(hours(datex_windows(r))) for r in rates})})
    return places, {}


def read_netherlands(tariffs, locations):
    """The Dutch file is rewritten several times a day: its dates say nothing, only its prices do."""
    price = {t["id"]: json.dumps(hours(ocpi_windows(t))) for t in tariffs if (t.get("party_id") or "").upper() == "TSL"}
    places = []
    for l in locations:
        if (l.get("party_id") or "").upper() != "TSL":
            continue
        lists = {price[i] for e in l.get("evses") or [] for c in e.get("connectors") or [] for i in c.get("tariff_ids") or [] if i in price}
        if lists:
            places.append({"place": l["id"], "name": l.get("name"), "lat": float(l["coordinates"]["latitude"]), "lon": float(l["coordinates"]["longitude"]), "since": None, "mark": mark(lists)})
    return places, {}


def nearest(place, stations):
    best = None
    for s in stations:
        d = math.hypot((s["latitude"] - place["lat"]) * 111320, (s["longitude"] - place["lon"]) * 111320 * math.cos(math.radians(place["lat"])))
        if d < RADIUS and (best is None or d < best[0]):
            best = d, s["id"]
    return best and best[1]


def follow(places, before, stations, today):
    """Day of the last change of each place: the official one, or the day we saw other prices."""
    after = {}
    for p in places:
        old = before.get(p["place"])
        changed = max(filter(None, [p["since"], (old or {}).get("changedOn"), today if old and old["mark"] != p["mark"] else None]), default=None)
        first = old["firstSeen"] if old else today if before else p["since"]
        after[p["place"]] = {"mark": p["mark"], "changedOn": changed, "firstSeen": first, "station": nearest(p, stations), "name": p["name"]}
    return after


def usual(days):
    """The day most places changed; the latest one when several weigh the same."""
    return max(collections.Counter(days).items(), key=lambda x: (x[1], x[0]), default=(None,))[0]


def decide(state, dates, stations):
    """For each country: nothing, some stations, or all of them."""
    waves = {}
    for code, places in state.items():
        waves[code] = [p["changedOn"] or "" for p in places.values()]
    out = {}
    for country, read in sorted(dates.items()):
        row = {"macReadOn": read, "stationCount": sum(s["countryCode"] == country for s in stations), "scope": "none", "stationIds": [], "newPlaces": []}
        share = {c: sum(d > read for d in days) / len(days) for c, days in waves.items() if days}
        if country in state:
            changed = [p for p in state[country].values() if (p["changedOn"] or "") > read]
            row["stationIds"] = sorted({p["station"] for p in changed if p["station"]})
            row["newPlaces"] = sorted(p["name"] or k for k, p in state[country].items() if not p["station"] and (p["firstSeen"] or "") > read)  # Otherwise the Mac has already looked: Tesla does not list it.
            row["changedOn"] = usual(p["changedOn"] for p in changed)
            row["scope"] = "all" if share.get(country, 0) >= WAVE else "stations" if row["stationIds"] or row["newPlaces"] else "none"
        else:
            seen = [c for c, s in share.items() if s >= WAVE]
            if seen:
                row.update(scope="all", because=sorted(seen), changedOn=usual(d for c in seen for d in waves[c] if d > read))
        if row["scope"] == "all":
            row["stationIds"] = []
        out[country] = row
    return out


def report(result):
    french = lambda d: "/".join(reversed(d.split("-"))) if d else "—"
    lines = ["Prix Tesla à relire avec le Mac, d'après les fichiers officiels du jour.", "", "| Pays | Dernière lecture du Mac | À relire | Pourquoi |", "|---|---|---|---|"]
    order = {"all": 0, "stations": 1, "none": 2}
    for code, r in sorted(result["countries"].items(), key=lambda x: (order[x[1]["scope"]], NAMES[x[0]])):
        if r["scope"] == "all":
            what = f"**Tout le pays** ({r['stationCount']} stations)"
            why = f"Prix officiels changés le {french(r['changedOn'])}" + (" en " + " et en ".join(NAMES[c] if c != "NL" else "Hollande" for c in r["because"]) if r.get("because") else "")
        elif r["scope"] == "stations":
            what = " et ".join(filter(None, [r["stationIds"] and f"**{len(r['stationIds'])} station(s)**", r["newPlaces"] and f"**{len(r['newPlaces'])} nouveau(x) lieu(x)**"]))
            why = f"Prix officiels changés le {french(r['changedOn'])}" if r["stationIds"] else "Nouveau lieu dans la liste officielle"
        else:
            what, why = "Rien", "Aucun changement signalé"
        lines.append(f"| {NAMES[code]} | {french(r['macReadOn'])} | {what} | {why} |")
    for code, r in result["countries"].items():
        if r["scope"] == "stations":
            lines += ["", f"<details><summary>{NAMES[code]} : détail</summary>", ""] + [f"- {s}" for s in r["stationIds"] + ["nouveau : " + n for n in r["newPlaces"]]] + ["", "</details>"]
    for code, info in result["sources"].items():
        if info.get("announced"):
            lines += ["", f"**{NAMES[code]} : changement annoncé** pour le " + ", ".join(french(d) for d in sorted(info["announced"])) + "."]
        if info.get("error"):
            lines += ["", f"⚠️ {NAMES[code]} : fichier officiel illisible aujourd'hui, dernier état connu conservé."]
    lines += ["", "Ces fichiers donnent le prix payé par les autres voitures. TCC ne l'affiche pas : seule la date du changement sert ici. "
              "Belgique, Suisse, Espagne, Royaume-Uni, Italie, Luxembourg, Maroc et Portugal n'ont pas de fichier daté : un changement général ailleurs sert de signal."]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=str(OUT)); args = ap.parse_args()
    out = Path(args.out); now = datetime.datetime.now(PARIS); today = now.date().isoformat()
    stations = json.loads((ROOT / "data/tesla/mac/catalogue.json").read_text())
    dates = json.loads((ROOT / "data/tesla/mac/last-good.json").read_text())["countryDates"]
    saved = out / "state.json"
    before = json.loads(saved.read_text()) if saved.is_file() else {}
    def france():
        rows = json.loads(gzip.open(ROOT / "data/national/france-irve-static-v9/all.json.gz").read())
        return read_france(download(FRANCE), [r for r in rows if any(c.startswith("FRTSL") for g in r[8] for c in g[6])], today)
    def germany():
        return read_germany(fetch(f"{PORTAL}mdp-api/mdp-msa-metadata/v2/offers/{GERMANY}"), fetch(publication(GERMANY)))
    def netherlands():
        return read_netherlands(*(json.loads(download(NETHERLANDS.format(n))) for n in ("tariffs", "locations")))
    state, sources = {}, {}
    for code, read in (("FR", france), ("DE", germany), ("NL", netherlands)):
        try:
            places, info = read()
            if len(places) < MINIMUM[code]:
                raise ValueError(f"only {len(places)} places")
            state[code] = follow(places, before.get(code) or {}, [s for s in stations if s["countryCode"] == code], today)
            sources[code] = {"places": len(places), "linked": sum(bool(p["station"]) for p in state[code].values()), **{k: v for k, v in info.items() if v}}
        except Exception as error:  # One broken file must not hide the two others.
            print(code, type(error).__name__, str(error)[:200], file=sys.stderr)
            sources[code] = {"error": type(error).__name__}
            if before.get(code):
                state[code] = before[code]
    result = {"schemaVersion": 1, "sources": sources, "countries": decide(state, dates, stations)}
    out.mkdir(parents=True, exist_ok=True)
    text = lambda x: json.dumps(x, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    saved.write_text(text(state)); (out / "latest.json").write_text(text(result)); (out / "alert.md").write_text(report(result))
    print(report(result)); print(json.dumps(sources, ensure_ascii=False))
    for code, places in state.items():
        print(code, "days of change", collections.Counter(p["changedOn"] for p in places.values()).most_common(6))
    return 1 if any("error" in s for s in sources.values()) else 0


if __name__ == "__main__":
    sys.exit(main())

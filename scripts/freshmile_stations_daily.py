"""Prices of every French station run on the Freshmile platform: E.Leclerc, Freshmile's own network and several energy syndicates.

The national register names each of these stations "Freshmile France/<reference>". The operator's public web application
shows the same station, by that reference and without an account, with the tariff of each socket. One question per station;
a socket is recognised only by its own code. The tariff is kept as written: Production decides what it settles.
"""
import json, re, threading, time, urllib.error, urllib.parse, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

API = "https://prod-driver-api.freshmile.com/charge/api/v2/locations?"
# Each brand has its own public application on the same platform, which says which one asks.
APPLICATION = {"FRLE2": "charge-elec.leclerc"}
DEFAULT_APPLICATION = "charge.freshmile.com"
WORKERS, PAUSE, ATTEMPTS = 4, .4, 3
TARIFF = ("name", "description", "currency", "is_free", "is_preferential", "is_hidden", "max_price", "commissioned_at")


def key(code):
    return re.sub(r"[^A-Z0-9]", "", str(code or "").upper())


def stations(rows):
    """{station reference: {codes of its charging points}} of the national register."""
    found = {}
    for row in rows:
        name, code = re.fullmatch(r"\s*Freshmile France/([A-Z0-9]+)\s*", row.get("nom_station") or "", re.I), key(row.get("id_pdc_itinerance"))
        if name and re.fullmatch(r"FR[A-Z0-9]{3}E[A-Z0-9]+", code):
            found.setdefault(name[1].upper(), set()).add(code)
    return found


def ask(reference, network, Stop, halt):
    """The station's public record, None when the application does not show it."""
    request = urllib.request.Request(API + urllib.parse.urlencode({"filter[ref]": reference}), headers={
        "User-Agent": "Tesla-Charge-Companion/1.0 (public prices, once a day)", "Accept": "application/json", "Accept-Language": "fr ; q=0.9, en; q=0.8",
        "x-freshmile-whitelabel-domain": APPLICATION.get(network, DEFAULT_APPLICATION)})
    for attempt in range(ATTEMPTS):
        if halt:
            raise halt[0]
        time.sleep(PAUSE * (1 + 5 * attempt))
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                rows = json.loads(answer.read(4_000_000))["data"]
            mine = [r for r in rows if key(r.get("ref")) == reference]
            return mine[0] if len(mine) == 1 else None
        except urllib.error.HTTPError as error:
            if error.code in (401, 403, 429):
                wait = error.headers.get("Retry-After", "") if error.headers else ""
                halt.append(Stop(error.code, int(wait) if wait.isdigit() else None))
                raise halt[0]
            if error.code == 404:
                return None
        except (OSError, ValueError, KeyError, TypeError):
            pass
    raise ValueError("unreadable")


def record(reference, codes, place, tariffs):
    """The sockets of the register found at this station, each with its connectors and tariffs."""
    sockets = {}
    for evse in place.get("evses") or []:
        sockets.setdefault(key(evse.get("custom_ref")), []).append(evse)
    points = []
    for code in sorted(codes):
        same = sockets.get(code[6:], [])
        if len(same) != 1:
            continue
        plugs = []
        for plug in same[0].get("connectors") or []:
            tariff = plug.get("tariff")
            if tariff:
                tariffs[str(tariff["id"])] = {k: tariff.get(k) for k in TARIFF}
            plugs.append({"powerKw": plug.get("power"), "standard": plug.get("standard"), "tariff": str(tariff["id"]) if tariff else None})
        points.append({"evseId": code, "connectors": plugs})
    return {"ref": reference, "name": place.get("name"), "private": place.get("is_private"), "accessControl": place.get("has_access_control"), "points": points}


def collect(rows, Stop, bounded, generated):
    wanted = stations(rows)
    if len(wanted) < 3000:
        raise ValueError(f"Freshmile register scope: {len(wanted)} stations")
    halt, lock, tariffs, out, counts, odd = [], threading.Lock(), {}, [], {}, Counter()

    def one(item):
        reference, codes = item
        network = Counter(c[:5] for c in codes).most_common(1)[0][0]
        try:
            place, state = ask(reference, network, Stop, halt), "shown"
        except ValueError:
            place, state = None, "unreadable"
        with lock:
            row = counts.setdefault(network, Counter())
            row["points"] += len(codes)
            if place is None:
                row["stations " + ("not shown" if state == "shown" else state)] += 1
                odd[state] += 1
                return
            row["stations shown"] += 1
            found = record(reference, codes, place, tariffs)
            row["points read"] += len(found["points"])
            row["points with a tariff"] += sum(bool(p["connectors"]) and all(c["tariff"] for c in p["connectors"]) for p in found["points"])
            out.append(found)

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(one, sorted(wanted.items())))
    bounded("Freshmile", odd["unreadable"], len(wanted))
    used, network_of = Counter(), {}
    for place in out:
        for point in place["points"]:
            for plug in point["connectors"]:
                if plug["tariff"]:
                    used[plug["tariff"]] += 1
                    network_of[plug["tariff"]] = point["evseId"][:5]
    # What the operator writes, amounts aside: a new wording must be seen.
    wordings = {}
    for number, count in used.items():
        text = re.sub(r"\s+", " ", tariffs[number]["description"] or "").strip()
        row = wordings.setdefault(re.sub(r"\d+(?:[.,:]\d+)*", "#", text), {"sockets": 0, "networks": Counter(), "example": text})
        row["sockets"] += count
        row["networks"][network_of[number]] += count
    report = {"stations": len(wanted), "networks": {k: dict(v) for k, v in sorted(counts.items())}, "tariffs": len(tariffs),
              "marked": dict(Counter(k for n in used for k in ("is_free", "is_preferential", "is_hidden") if tariffs[n][k])),
              "wordings": [{**w, "networks": dict(w["networks"])} for w in sorted(wordings.values(), key=lambda w: -w["sockets"])[:80]]}
    if sum(c["points with a tariff"] for c in counts.values()) < 5000:
        print(json.dumps(report, ensure_ascii=False))
        raise ValueError("Freshmile: too few points with a price")
    document = {"schemaVersion": 1, "dataset": "freshmile-stations-france", "country": "FR", "generatedAt": generated(), "scope": {"directOperatorOnly": True, "account": False},
                "tariffs": dict(sorted(tariffs.items())), "stations": sorted(out, key=lambda s: s["ref"])}
    return document, report

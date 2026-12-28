"""Public prices declared to QualiCharge, the State's register of charging points, read once a day.

The file is published on data.gouv.fr under an open licence: one line per version of a tariff (OCPI format) with the exact
codes of its charging points. Only the prices for a payment on the spot are kept, in the version in force today.
"""
import csv, hashlib, io, json, re, time, urllib.error, urllib.request
from collections import Counter

DATASET = "6818bce2d9af175f6e01a1b2"
URL = "https://proxy.transport.data.gouv.fr/resource/qualicharge-irve-ocpi-tarifs"
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; open-data-reader/1.0)"}
KEPT = {"tariff_alt_url": "url", "tax_included": "taxIncluded", "min_price": "minimum", "max_price": "maximum", "start_date_time": "begins", "end_date_time": "ends"}


def key(code):
    return re.sub(r"[^A-Z0-9]", "", str(code).upper())


def download(stop):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, headers=AGENT), timeout=180) as answer:
                return answer.read()
        except urllib.error.HTTPError as error:
            if error.code in (401, 403, 429):
                raise stop(error.code, None) from None
            failure = f"HTTP {error.code}"
        except (OSError, TimeoutError) as error:
            failure = type(error).__name__
        time.sleep(10 * (attempt + 1))
    raise ValueError("QualiCharge file unreadable: " + failure)


def current(raw, today):
    """Newest version of every tariff for a payment on the spot, when its own dates include now."""
    csv.field_size_limit(10 ** 9)
    newest, seen = {}, Counter()
    for line in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        seen["versions"] += 1
        tariff = json.loads(line["raw"])
        if tariff.get("type") != "AD_HOC_PAYMENT":
            seen["not for a payment on the spot"] += 1
            continue
        name = tariff["party_id"], tariff["id"]
        if name not in newest or newest[name][0]["start"] < line["start"]:
            newest[name] = line, tariff
    kept = []
    for (party, ident), (line, tariff) in sorted(newest.items()):
        codes = sorted({key(c) for c in json.loads(line["id_pdc_itinerance"] or "[]")} - {""})
        late = [d for d in (tariff.get("end_date_time"), line["end"].replace(" ", "T") or None) if d and d[:19] <= today[:19]]
        if tariff["currency"] != "EUR" or not codes or late or (tariff.get("start_date_time") or "")[:19] > today[:19]:
            seen["ended" if late else "without a charging point" if not codes else "not in force"] += 1
            continue
        kept.append({"party": party, "id": ident, "since": line["start"][:19].replace(" ", "T") + "Z", "elements": tariff["elements"],
                     **{short: tariff[name] for name, short in KEPT.items() if tariff.get(name) not in (None, "", {})},
                     **({"texts": [t["text"] for t in tariff["tariff_alt_text"] if t.get("language") == "fr"]} if tariff.get("tariff_alt_text") else {}), "evses": codes})
    return kept, seen


def collect(stop, iso):
    at, raw = iso(), download(stop)
    tariffs, seen = current(raw, at)
    points = {c for t in tariffs for c in t["evses"]}
    parties = Counter(t["party"] for t in tariffs for _ in t["evses"])
    report = {**seen, "in force": len(tariffs), "points": len(points), "declared by": dict(parties.most_common())}
    if len(points) < 30000 or len(parties) < 20:
        raise ValueError(f"QualiCharge file too short: {json.dumps(report)}")
    return {"schemaVersion": 1, "dataset": "qualicharge-tariffs-france", "country": "FR", "generatedAt": at,
            "source": {"dataset": DATASET, "url": URL, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}, "summary": report, "tariffs": tariffs}, report

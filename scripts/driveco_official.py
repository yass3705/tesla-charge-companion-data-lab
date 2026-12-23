#!/usr/bin/env python3
"""Extract DRIVECO France charging rules from official public sources."""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import re
import unicodedata
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from v9_rebuild.failure_diagnostics import emit_contract

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140 Safari/537.36"

SOURCES = {
    "pricing": "https://driveco.com/borne-recharge-voiture-electrique/",
    "drivers": "https://driveco.com/funnel-b2c-step-1-fr-new/",
    "howTo": "https://driveco.com/comment-recharger-borne-de-recharge-driveco/",
    "terms": "https://driveco.com/cgvu/",
    "inventoryDataset": "https://www.data.gouv.fr/datasets/liste-des-bornes-de-recharge-ouvertes-au-public",
    "inventoryCsv": "https://www.data.gouv.fr/api/1/datasets/r/775dd5a9-c0e4-4bb7-8995-f4b5a4148836",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def fetch(url: str) -> tuple[int, bytes, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,text/csv,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.6",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=50) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        return int(getattr(resp, "status", 200)), raw, charset


def text_from_html(raw: bytes, charset: str) -> str:
    s = raw.decode(charset, errors="replace")
    s = re.sub(r"<script\b[^>]*>.*?</script>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<style\b[^>]*>.*?</style>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s.lower().replace("’", "'")).strip()


def require_any(text: str, needles: tuple[str, ...], label: str) -> None:
    n = norm(text)
    if not any(norm(x) in n for x in needles):
        raise RuntimeError(f"{label}: expected official evidence not found")


def find_price(text: str, value: str) -> bool:
    major, minor = value.split(".")
    return bool(re.search(rf"(?<!\d){major}[,.]{minor}(?!\d)\s*€?\s*/?\s*kwh", norm(text), flags=re.I))


def find_price_range(text: str, low: str, high: str) -> bool:
    lmaj, lmin = low.split(".")
    hmaj, hmin = high.split(".")
    n = norm(text)
    return bool(
        re.search(
            rf"(?<!\d){lmaj}[,.]{lmin}(?!\d).{{0,24}}(?<!\d){hmaj}[,.]{hmin}(?!\d).{{0,24}}kwh",
            n,
            flags=re.I,
        )
    )


def first_matching(row: dict[str, str], names: tuple[str, ...]) -> str | None:
    lowered = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k is not None}
    for name in names:
        v = lowered.get(name.lower())
        if v:
            return v
    return None


def parse_float(value: str | None) -> float | None:
    if not value:
        return None
    m = re.search(r"-?\d+(?:[,.]\d+)?", value)
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", "."))
    except ValueError:
        return None


def parse_inventory(raw: bytes) -> dict:
    text = raw.decode("utf-8-sig", errors="replace")
    sample = text[:20000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    except csv.Error:
        reader = csv.DictReader(io.StringIO(text), delimiter=";")
    rows = list(reader)
    if not rows:
        raise RuntimeError("DRIVECO inventory CSV empty")
    if reader.fieldnames is None or not any(name in reader.fieldnames for name in ("id_pdc_itinerance", "id_station_itinerance", "id_pdc_local", "id_station_local")):
        raise RuntimeError("DRIVECO inventory CSV has no usable station or EVSE identifier column")

    def station(row: dict[str, str]) -> dict:
        address = first_matching(row, ("adresse_station", "adresse", "address"))
        postal = first_matching(row, ("code_postal", "code_postal_station", "postal_code"))
        city = first_matching(row, ("consolidated_commune", "nom_commune", "commune", "ville"))
        return {
            "stationName": first_matching(row, ("nom_station", "n_station", "nom_enseigne", "station_name")),
            "address": address,
            "postalCode": postal,
            "city": city,
            "powerKwObserved": parse_float(first_matching(row, ("puissance_nominale", "puissance_nominale_kw", "power"))),
            "evseId": first_matching(row, ("id_pdc_itinerance", "id_pdc_local", "id_pdc")),
            "stationId": first_matching(row, ("id_station_itinerance", "id_station_local", "id_station")),
        }

    preferred: list[dict] = []
    used: set[str] = set()
    for dept in ("78", "91", "77"):
        for row in rows:
            item = station(row)
            hay = " ".join(x for x in (item.get("address"), item.get("postalCode"), item.get("city")) if x)
            if re.search(rf"\b{dept}\d{{3}}\b", hay):
                key = item.get("evseId") or item.get("stationId") or json.dumps(item, sort_keys=True)
                if key not in used:
                    used.add(key)
                    item["targetDepartment"] = dept
                    preferred.append(item)
                break
    if len(preferred) < 3:
        for row in rows:
            item = station(row)
            key = item.get("evseId") or item.get("stationId") or json.dumps(item, sort_keys=True)
            if key in used:
                continue
            used.add(key)
            item["targetDepartment"] = None
            preferred.append(item)
            if len(preferred) >= 3:
                break

    dates = []
    for row in rows:
        raw_date = first_matching(row, ("date_maj", "date_de_mise_a_jour", "date_mise_a_jour"))
        if raw_date:
            try:
                observed = datetime.fromisoformat(raw_date[:10]).date()
                if observed <= datetime.now(timezone.utc).date(): dates.append(observed.isoformat())
            except ValueError:
                pass
    return {
        "rowCount": len(rows),
        "publisher": "DRIVECO",
        "publisherLastUpdateKnown": None,
        "latestRowUpdateObserved": max(dates) if dates else None,
        "freshnessStatus": "official_static_inventory_observation_not_live_availability",
        "samples": preferred[:3],
    }



def parse_reference_pricing(text):
    """Only labelled consumer references; explicitly never station rates."""
    n=norm(text)
    pattern=(r"a chacun son rythme\s+recharge lente\s+.{1,200}?\s+(\d+[,.]\d+)\s*€\s*/\s*kwh\s+"
             r"recharge rapide\s+.{1,200}?\s+(\d+[,.]\d+)\s*€\s*/\s*kwh\s+"
             r"recharge ultra rapide\s+.{1,200}?\s+(\d+[,.]\d+)\s*€\s*[-–—]\s*(\d+[,.]\d+)\s*€\s*/\s*kwh")
    rows=re.findall(pattern,n)
    if len(rows)!=1: raise RuntimeError("Missing or ambiguous DRIVECO labelled reference pricing")
    a,b,c,d=[float(v.replace(",",".")) for v in rows[0]]
    if not (0<a<5 and 0<b<5 and 0<c<=d<5): raise RuntimeError("Invalid DRIVECO reference price")
    return {"classification":"operator_published_reference_not_station_guarantee",
            "slow":{"eurPerKwh":a},"fast":{"eurPerKwh":b},"ultraFast":{"eurPerKwhMin":c,"eurPerKwhMax":d},
            "mustNotReplaceExactStationPrice":True}

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/driveco")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    texts: dict[str, str] = {}
    statuses: dict[str, int] = {}
    hashes = {}
    inventory_raw: bytes | None = None
    for source_index, (key, url) in enumerate(SOURCES.items()):
        status, raw, charset = fetch(url)
        if status != 200:
            raise RuntimeError(f"{key}: HTTP {status}")
        statuses[key] = status
        hashes[key] = hashlib.sha256(raw).hexdigest()
        emit_contract("manifest_http", sourceIndex=source_index, httpStatus=status, retryPass=1, phase="response")
        if key == "inventoryCsv":
            inventory_raw = raw
        else:
            texts[key] = text_from_html(raw, charset)

    pricing = texts["pricing"]
    drivers = texts["drivers"]
    how_to = texts["howTo"]
    terms = texts["terms"]

    reference = parse_reference_pricing(pricing)

    require_any(drivers, ("chaque borne possede sa propre grille tarifaire",), "DRIVECO station-specific tariff")
    require_any(drivers, ("affiches avant le demarrage de la recharge", "affiche avant le demarrage de la recharge"), "DRIVECO pre-charge price display")
    require_any(drivers, ("n'a pas le controle sur le prix", "operateur de mobilite"), "DRIVECO roaming price separation")
    require_any(how_to, ("via l'application",), "DRIVECO app payment")
    require_any(how_to, ("via le qr code",), "DRIVECO QR payment")
    require_any(how_to, ("par carte bancaire",), "DRIVECO bank-card payment")
    require_any(how_to, ("badge d'interoperabilite",), "DRIVECO interoperability badge")

    require_any(terms, ("tarification applicable", "application driveco ou sur le portail web"), "DRIVECO exact tariff source")
    require_any(terms, ("demande de pre-autorisation",), "DRIVECO preauthorization")
    require_any(terms, ("montant de la demande de pre-autorisation figure sur l'application driveco ou sur le portail web",), "DRIVECO variable preauthorization")
    require_any(terms, ("indemnite forfaitaire de stationnement prolongee",), "DRIVECO prolonged-parking fee")
    require_any(terms, ("penalites de stationnement",), "DRIVECO local parking penalties")
    require_any(
        terms,
        ("operateur de mobilite", "badge externe", "plateforme d'itinerance"),
        "DRIVECO third-party roaming",
    )
    require_any(
        terms,
        ("duree inferieure a deux minutes et ayant donne lieu a la delivrance de moins de 500 wh",),
        "DRIVECO short-session billing exemption",
    )

    if inventory_raw is None:
        raise RuntimeError("DRIVECO inventory CSV not fetched")
    inventory = parse_inventory(inventory_raw)

    facts = {
        "classification": {
            "singleGuaranteedNationalTariff": False,
            "stationLevelPriceLookupRequiredForExactSimulation": True,
            "reason": "DRIVECO publishes consumer reference prices but explicitly states that each charger has its own tariff grid and exact pricing is shown before charging.",
        },
        "publishedReferencePricing": reference,
        "operatorDirect": {
            "application": {"available": True, "exactStationPriceShownBeforeCharge": True},
            "qrWebPortal": {"available": True, "exactStationPriceShownBeforeCharge": True},
            "bankCard": {"availableWhereTerminalPresent": True},
            "drivecoBadge": {"available": True, "requiresPaymentMethodOnAccount": True},
            "autocharge": {"availableWhereConfigured": True},
        },
        "roaming": {
            "classification": "third_party_eMSP",
            "operatorDirect": False,
            "badgeInteroperabilitySupported": True,
            "priceControlledByThirdPartyProvider": True,
            "mustNotBeClassifiedAsDrivecoDirect": True,
        },
        "fees": {
            "extendedParking": {
                "status": "station_specific_possible",
                "networkWideAmountEur": None,
                "trigger": "use beyond time strictly necessary for full recharge",
                "amountShownInSelectedChargePointTariff": True,
                "localThirdPartyParkingPenaltiesMayAlsoApply": True,
            },
            "paymentPreauthorization": {
                "status": "amount_displayed_in_app_or_web_portal",
                "networkWideAmountEur": None,
                "canCapAndAutomaticallyStopSession": True,
            },
        },
        "sessionRules": {
            "shortSessionNotBilledIf": {
                "durationMinutesLessThan": 2,
                "energyWhLessThan": 500,
                "conditionsCombined": True,
                "exception": "abusive_or_misused_service",
            },
            "sessionCanStopAt": ["cable_disconnection", "preauthorization_amount_reached", "remote_stop_by_driveco"],
        },
        "inventory": inventory,
    }

    fingerprint = hashlib.sha256(
        json.dumps(facts, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    payload = {
        "schemaVersion": "1.0.0",
        "dataset": "driveco-official-france",
        "generatedAt": now_iso(),
        "operator": "DRIVECO",
        "country": "FR",
        **facts,
        "sourceEvidence": {
            "officialOnly": True,
            "drivecoOfficialPages": True,
            "technicalInventoryPublishedByDrivecoOnDataGouv": True,
            "sources": [{"key": key, "url": url, "httpStatus": statuses.get(key), "rawSha256": hashes[key]} for key, url in SOURCES.items()],
            "relevantTariffFingerprintSha256": fingerprint,
        },
        "publicationStatus": "candidate_validated_source",
        "notes": [
            "Do not use consumer references as universal station tariffs.",
            "Exact DRIVECO direct price must be resolved from the selected charge point before simulation.",
            "Third-party badge pricing belongs to the eMSP and must remain separate from DRIVECO direct pricing.",
            "Extended-parking fees and local parking penalties require station/site-level resolution.",
            "Sessions shorter than two minutes AND delivering less than 500 Wh are not billed, except abusive/misused service.",
            "The publisher static IRVE file must not be interpreted as live availability or as freshly updated by the retrieval timestamp.",
        ],
    }

    (out / "driveco_official_france.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = (
        "# DRIVECO France official check\n\n"
        "- Guaranteed national tariff: **none**; exact station lookup required.\n"
        f"- Published consumer references: **{reference['slow']['eurPerKwh']:.2f} / {reference['fast']['eurPerKwh']:.2f} / {reference['ultraFast']['eurPerKwhMin']:.2f}-{reference['ultraFast']['eurPerKwhMax']:.2f} EUR/kWh**.\n"
        "- Direct access: **app, QR/web, bank card where present, DRIVECO badge, Autocharge where configured**.\n"
        "- Third-party badge: **eMSP roaming price**, not DRIVECO direct.\n"
        "- Preauthorization: **amount shown per flow**, no network-wide amount asserted.\n"
        "- Extended parking fee: **possible and station-specific**; local penalties can also apply.\n"
        f"- Official DRIVECO static IRVE rows: **{inventory['rowCount']}**.\n"
        f"- Samples retained: **{len(inventory['samples'])}**.\n"
        f"- Fingerprint: `{fingerprint}`\n"
    )
    (out / "SUMMARY.md").write_text(summary, encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Validate current e-Totem France public tariff rules from official/public-authority sources.

Model intentionally mirrors Powerdot/IZIVIA/Fastned validation: this is a tariff/rule
validator, not a national station extractor.

Key classification:
- e-Totem operates/manages several networks, so one guaranteed national CPO-direct tariff
  must not be assumed for exact simulation.
- The e-Totem badge has no monthly subscription fee on directly operated networks and e-Totem
  states 0% commission there.
- The national Liberté offer is billed in kWh, but current HTML pages do not expose one exact
  nationwide kWh rate covering every directly operated/local network.
- SEMOB is a local subscription offer and must remain separate from the national/default layer.
- Post-charge/parking rules are local-network/site rules unless an e-Totem-wide source says otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import unicodedata
import urllib.request
import time
from datetime import datetime, timezone
from pathlib import Path

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140 Safari/537.36"

SOURCES = {
    "users": "https://www.e-totem.eu/utilisateurs-particuliers/",
    "mobility": "https://www.e-totem.eu/services/operateur-ou-delegataire-de-service/",
    "home": "https://www.e-totem.eu/",
    "saintLouis": "https://www.agglo-saint-louis.fr/fr/au-quotidien/mobilite/bornes-electriques/",
    "dataGouvOrg": "https://www.data.gouv.fr/organizations/e-totem/datasets",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def fetch(url: str) -> tuple[int, str]:
    last = None
    for attempt in range(4):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": UA,
                "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.5",
                "Cache-Control": "no-cache",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read()
                charset = resp.headers.get_content_charset() or "utf-8"
                return int(getattr(resp, "status", 200)), raw.decode(charset, errors="replace")
        except Exception as exc:
            last = exc
            if attempt < 3:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"fetch failed after retries for {url}: {type(last).__name__}: {last}")


def text_from_html(raw: str) -> str:
    s = re.sub(r"<script\b[^>]*>.*?</script>", " ", raw, flags=re.I | re.S)
    s = re.sub(r"<style\b[^>]*>.*?</style>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().replace("’", "'")
    return re.sub(r"\s+", " ", s).strip()


def has_number(text: str, value: str) -> bool:
    a = re.escape(value.replace(".", ","))
    b = re.escape(value.replace(",", "."))
    return bool(re.search(rf"(?<!\d)(?:{a}|{b})(?!\d)", text))


def require(text: str, phrase: str, label: str) -> None:
    if norm(phrase) not in norm(text):
        raise RuntimeError(f"{label}: missing expected evidence: {phrase}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/etotem")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    pages = {}
    statuses = {}
    errors = {}
    optional_sources = {"saintLouis"}
    for key, url in SOURCES.items():
        try:
            status, raw = fetch(url)
            if status != 200:
                raise RuntimeError(f"{key}: HTTP {status}")
            statuses[key] = status
            pages[key] = norm(text_from_html(raw))
        except Exception as exc:
            if key not in optional_sources:
                raise
            statuses[key] = None
            pages[key] = ""
            errors[key] = f"{type(exc).__name__}: {exc}"

    users = pages["users"]
    # Marketing reach is optional evidence, never a collection gate.
    direct_points = 900 if norm("plus de 900 points de charge") in users else None
    compatible_points = 250000 if norm("250 000 points de charge") in users else None
    # The redesigned first-party driver page no longer confirms either zero.
    # Require positive, current per-point and access-method pricing evidence;
    # never derive free commission/subscription from missing marketing text.
    commission_confirmed = norm("0% de commission") in users
    fee_confirmed = norm("pas de frais d'abonnement mensuel") in users
    current_layout = (norm("consultez le prix associe au point de charge et au moyen utilise") in users
                      and norm("le tarif peut aussi varier selon le service utilise") in users)
    if not current_layout:
        require(users, "0% de commission", "e-Totem users")
        require(users, "pas de frais d'abonnement mensuel", "e-Totem users")

    mobility = pages["mobility"]
    # HTML inline spans may split the word Liberté, as on the current page.
    if not re.search(r"\bformule lib\s*erte\b", mobility):
        raise RuntimeError("e-Totem mobility: Liberty offer evidence missing")
    require(mobility, "je paie uniquement ce que je consomme en kwh", "e-Totem mobility")
    require(mobility, "abonnement semob", "e-Totem mobility")
    for v in ("45", "100", "0,45", "0,59"):
        if not has_number(mobility, v):
            raise RuntimeError(f"e-Totem mobility: missing current SEMOB numeric evidence {v}")

    home = pages["home"]
    # The 2026 homepage was redesigned for B2B infrastructure and no longer
    # carries the consumer roaming-network list. Current consumer evidence is
    # now on the users page. Historical reach figures are not required.
    partner_markers = ["ionity", "total energies", "freshmile", "shell recharge", "metropolis", "eborn"]
    current_partner_examples = [x for x in partner_markers if x in users or x in mobility]

    saint = pages["saintLouis"]
    saint_current = bool(saint)
    if saint_current:
        require(saint, "politique tarifaire des bornes de recharge", "Saint-Louis Agglomération")
        for v in ("0,30", "0,39", "0,45", "0,49"):
            if not has_number(saint, v):
                raise RuntimeError(f"Saint-Louis Agglomération: missing tariff {v}")
        require(saint, "10 minutes de franchise", "Saint-Louis Agglomération")
        require(saint, "1 € / 15 min", "Saint-Louis Agglomération")
        require(saint, "3 € / 15 min", "Saint-Louis Agglomération")
        require(saint, "limitee a 2 € maximum", "Saint-Louis Agglomération")

    dg = pages["dataGouvOrg"]
    ids = ["fr*ese", "fr*p01", "fr*eti", "fr*g10", "fr*car", "fr*sua"]
    found_ids = [x.upper() for x in ids if x in dg]

    facts = {
        "classification": {
            "singleGuaranteedNationalCpoDirectTariff": False,
            "stationOrNetworkLevelLookupRequiredForExactCpoDirect": True,
            "reason": "Current sources show several e-Totem-managed networks and distinct local tariff schedules; one universal CPO-direct France tariff must not be assumed.",
        },
        "operatorDirect": {
            "directlyOperatedNetworks": {
                "publicPointsClaimed": direct_points,
                "publicPointsClaimedQualifier": "more_than" if direct_points is not None else None,
                "badgeCommissionPercent": 0.0 if commission_confirmed else None,
                "badgeMonthlyFeeEur": 0.0 if fee_confirmed else None,
                "badgeFeeEvidenceStatus": "current_confirmed" if commission_confirmed and fee_confirmed else "not_fully_reconfirmed",
                "exactPriceModel": "network_or_site_specific",
                "exactPriceLookupRequired": True,
            },
            "nationalLibertyOffer": {
                "scope": "national_mobility_offer",
                "billingUnit": "kWh",
                "monthlySubscriptionFeeEur": 0.0 if fee_confirmed else None,
                "exactCurrentNationwideEurPerKwh": None,
                "exactCurrentNationwidePriceStatus": "not_exposed_as_one_universal_rate_on_current_first_party_html_pages",
            },
        },
        "mobilityProviderLayer": {
            "badgeCompatiblePointsClaimed": compatible_points,
            "classification": "eTotem_eMSP_and_partner_network_access",
            "partnerExamples": current_partner_examples,
            "partnerExampleStatus": "only_currently_exposed_examples_retained",
            "exactCurrentPartnerTariffStatus": "do_not_promote_historical_2024_uniform_rates_without_current_first_party_reconfirmation",
        },
        "regionalOffers": {
            "SEMOB": {
                "scope": "Saint-Etienne Metropole only",
                "monthlyMinimumEur": 45.0,
                "includedKwh": 100.0,
                "effectiveEurPerKwh": 0.45,
                "eurPerKwhAboveIncluded": 0.45,
                "referenceNonSubscriberEurPerKwh": 0.59,
                "otherNetworksFallback": "Liberty offer",
                "generalNationalTariff": False,
            }
        },
        "fees": {
            "networkWideIdleOrPostChargeFee": None,
            "networkWideIdleFeeStatus": "not_asserted_from_current_first_party_sources",
            "parking": {
                "status": "local_network_or_site_specific",
            },
        },
        "representativeNetworkChecks": [
            {
                "network": "Saint-Louis Agglomeration",
                "operator": "e-Totem",
                "sourceType": "official_local_authority",
                "evidenceStatus": "current_revalidated" if saint_current else "last_validated_official_source_runner_timeout",
                "tariffs": {
                    "eCityEco3_7KwEurPerKwh": 0.30,
                    "eCityNormalBoost7_4To22KwEurPerKwh": 0.39,
                    "eFast50To99KwEurPerKwh": 0.45,
                    "eFast100To180KwEurPerKwh": 0.49,
                },
                "postCharge": {
                    "graceMinutes": 10,
                    "eCityEurPer15Min": 1.0,
                    "eFastEurPer15Min": 3.0,
                    "overnightCapEur": 2.0,
                    "overnightWindow": "22:00-08:00",
                },
            }
        ],
        "managedNetworkIdsObserved": found_ids,
    }

    fp = hashlib.sha256(json.dumps(facts, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    payload = {
        "schemaVersion": "1.0.0",
        "dataset": "etotem-official-france",
        "generatedAt": now_iso(),
        "operator": "e-Totem",
        "country": "FR",
        **facts,
        "sourceEvidence": {
            "firstPartyCurrentSources": ["users", "mobility", "home"],
            "officialLocalAuthorityValidation": ["saintLouis"],
            "publicNetworkTopologyEvidence": ["dataGouvOrg"],
            "sources": [{"key": k, "url": u, "httpStatus": statuses.get(k), "error": errors.get(k)} for k, u in SOURCES.items()],
            "relevantTariffFingerprintSha256": fp,
        },
        "publicationStatus": "candidate_validated_source",
        "notes": [
            "This validator intentionally does not build a national station database.",
            "Do not reuse the historical 2024 0.39/0.49 CPO or 0.49/0.59 partner-network announcements as universal current tariffs without current first-party confirmation.",
            "SEMOB is a regional offer and must not be shown as a nationwide e-Totem subscription.",
            "Saint-Louis Agglomeration demonstrates that e-Totem-managed direct tariffs and post-charge fees can be local-network specific.",
        ],
    }

    (out / "etotem_official_france.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = (
        "# e-Totem France official check\n\n"
        "- Validation model: **operator rules only** (Powerdot/IZIVIA/Fastned style), no national station extract.\n"
        "- One guaranteed France-wide CPO-direct tariff: **no**; exact direct price is network/site specific.\n"
        f"- Direct badge commission / monthly fee: {'confirmed zero' if commission_confirmed and fee_confirmed else 'not fully reconfirmed; unknown values remain null'}.\n"
        "- Liberté: billed in **kWh**; one exact current nationwide rate is **not exposed on current first-party HTML pages**.\n"
        "- SEMOB local subscription: **45 EUR/month minimum for 100 kWh**, then **0.45 EUR/kWh**; page compares against **0.59 EUR/kWh**.\n"
        "- Saint-Louis sample: **0.30 / 0.39 / 0.45 / 0.49 EUR/kWh** depending power, with local post-charge rules.\n"
        f"- Managed network IDs observed on data.gouv: **{len(found_ids)}**.\n"
        f"- Fingerprint: `{fp}`\n"
    )
    (out / "SUMMARY.md").write_text(summary, encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()

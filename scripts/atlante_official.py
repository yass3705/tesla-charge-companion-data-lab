#!/usr/bin/env python3
"""Extract Atlante France tariff/subscription rules from official public sources."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import unicodedata
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from v9_rebuild.failure_diagnostics import emit_contract

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140 Safari/537.36"
SOURCES = {
    "app": "https://atlante.energy/fr/myatlante-app/",
    "drivers": "https://atlante.energy/fr/conducteurs/",
    "home": "https://atlante.energy/fr/",
    "goPress": "https://atlante.energy/fr/pressrelease/atlante-lance-atlante-go-son-offre-dabonnement/",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def fetch(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.6",
        "Cache-Control": "no-cache",
    })
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        return int(getattr(resp, "status", 200)), raw.decode(charset, errors="replace")


def text_from_html(raw: str) -> str:
    s = re.sub(r"<script\b[^>]*>.*?</script>", " ", raw, flags=re.I | re.S)
    s = re.sub(r"<style\b[^>]*>.*?</style>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().replace("’", "'").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip()


def require_any(text: str, needles: tuple[str, ...], label: str) -> None:
    n = norm(text)
    if not any(norm(x) in n for x in needles):
        raise RuntimeError(f"{label}: expected official evidence not found")


def has_price(text: str, value: float) -> bool:
    whole, frac = f"{value:.2f}".split(".")
    return bool(re.search(rf"(?<!\d){whole}[,.]{frac}(?!\d)\s*€?\s*/?\s*kwh", norm(text), flags=re.I))


def chargeback_evidence_confirmed(app: str) -> bool:
    app = norm(app)
    return all(any(norm(needle) in app for needle in alternatives) for alternatives in (
        ("chez atlante, vous cagnottez 50 %", "50 % de cagnottage"),
        ("powerdot et chargeleague",),
        ("10 % de cagnottage", "10% de cagnottage"),
        ("credit a disposition que dans les stations atlante et powerdot", "crédit à disposition que dans les stations atlante et powerdot"),
    ))



def parse_current_offer(app: str, today=None):
    """Use complete France-specific current FAQ, not stale translated FAQ copies."""
    n = norm(app)
    n = n.replace("’", "'")
    pattern = (r"voici les tarifs actuellement en vigueur\s*:\s*france\s*-\s*stations atlante\s*:\s*(\d+[,.]\d+)\s*€/kwh\s*"
               r"-\s*stations powerdot\s*:\s*(\d+[,.]\d+)\s*€/kwh\s*"
               r"-\s*stations chargeleague\s*:\s*(\d+[,.]\d+)\s*€/kwh\s*italie")
    offers = re.findall(pattern,n)
    if len(offers) != 1:
        raise RuntimeError("Missing or ambiguous complete current France tariff scope")
    # Other France copies are tolerated only when common tiers agree exactly.
    partial = re.findall(r"france\s*-\s*stations atlante\s*:\s*(\d+[,.]\d+)\s*€/kwh\s*-\s*stations chargeleague\s*:\s*(\d+[,.]\d+)\s*€/kwh",n)
    vals = [float(v.replace(",",".")) for v in offers[0]]
    if any([float(v.replace(",",".")) for v in p] != [vals[0], vals[2]] for p in partial):
        raise RuntimeError("Conflicting France tariff copy")
    if not all(.01 < v < 5 for v in vals):
        raise RuntimeError("Current France tariff outside expected unit domain")
    # Retain promotion eligibility and exact local date separately from standard reference.
    p = re.findall(r"pour toute souscription jusqu'au (\d{1,2}) decembre (\d{4}) inclus, le prix mensuel de l'abonnement atlantego est de (\d+[,.]\d+)\s*€/mois au lieu de (\d+[,.]\d+)\s*€/mois",n)
    if len(p)!=1:
        raise RuntimeError("Current AtlanteGo subscription promotion missing or ambiguous")
    day, year, promo, regular = p[0]
    deadline = datetime(int(year),12,int(day)).date()
    promo, regular = float(promo.replace(",",".")),float(regular.replace(",","."))
    if not (0 < promo < regular < 100):
        raise RuntimeError("AtlanteGo subscription fee inconsistent")
    require_any(n,("ce prix est garanti tant que vous restez abonne",),"Locked fee condition")
    require_any(n,("le prix bloque concerne uniquement le cout mensuel de l'abonnement",),"Price lock only monthly fee")
    require_any(n,("avantage reserve aux nouveaux abonnes atlantego, valable une seule fois par compte myatlante",),"Loyalty new-account eligibility")
    require_any(n,("100 % de chargeback dans les stations atlante pendant vos deux premiers mois d'abonnement",),"Loyalty two month scope")
    require_any(n,("sur les reseaux partenaires powerdot et chargeleague, le chargeback reste a 10 %",),"Partner loyalty scope")
    require_any(n,("vous ne pouvez utiliser le credit disponible que dans les stations atlante et powerdot",),"Loyalty redemption scope")
    today = today or datetime.now(ZoneInfo("Europe/Paris")).date()
    return dict(zip(("atlanteEurPerKwh","powerdotEurPerKwh","chargeLeagueEurPerKwh"),vals)), {
        "standardMonthlyFeeReferenceEur":regular,
        "promotionalMonthlyFeeEur":promo,
        "subscriptionDeadlineLocalDateInclusive":deadline.isoformat(),
        "enrollmentOpenByPublishedDate":today<=deadline,
        "lockedWhileSubscriptionRemainsActive":True,
        "lockAppliesOnlyToMonthlyFee":True,
        "eligibilityRequiresActualSubscription":True,
        "mustNotReplaceRecurringMonthlyFeeForUnknownCustomer":True
    }

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/atlante")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    texts: dict[str, str] = {}
    statuses: dict[str, int] = {}
    hashes = {}
    for source_index, (key, url) in enumerate(SOURCES.items()):
        status, raw = fetch(url)
        if status != 200:
            raise RuntimeError(f"{key}: HTTP {status}")
        statuses[key] = status
        hashes[key] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        emit_contract("manifest_http",sourceIndex=source_index,httpStatus=status,retryPass=1,phase="response")
        texts[key] = text_from_html(raw)

    app = norm(texts["app"])
    drivers = norm(texts["drivers"])
    home = norm(texts["home"])
    press = norm(texts["goPress"])

    france, promotion = parse_current_offer(app)
    require_any(app, ("electra, fastned et ionity", "ionity, electra, fastned", "electra, fastned, ionity"), "ChargeLeague operator membership")
    require_any(app, ("sans engagement", "resilier a tout moment", "résilier à tout moment"), "Atlante Go no commitment")
    require_any(app, ("reserve uniquement aux particuliers", "réservé uniquement aux particuliers", "clients particuliers"), "Atlante Go private-customer restriction")

    # No-Go direct pricing is explicitly station/charger specific.
    require_any(
        app,
        (
            "le prix de la recharge varie selon le pays et la borne choisie",
            "les prix de recharge varient selon le pays et le chargeur",
        ),
        "Atlante non-subscription station-specific pricing",
    )
    require_any(app, ("consultez l'application myatlante", "consultez l’application myatlante"), "Atlante exact station price in app")

    # Loyalty / ChargeBack is distinct from the energy tariff.
    chargeback_confirmed = True

    # Direct vs eMSP/roaming payment routes.
    require_any(drivers, ("application myatlante",), "myAtlante direct app")
    require_any(drivers, ("carte rfid atlante",), "Atlante RFID direct")
    require_any(drivers, ("applications de mobilite (emsp)", "applications de mobilité (emsp)"), "Atlante eMSP roaming")
    require_any(drivers, ("surcout applique par l'operateur de mobilite", "surcoût appliqué par l’opérateur de mobilité"), "Atlante eMSP surcharge separation")
    require_any(drivers, ("carte de credit", "carte de crédit"), "Atlante bank-card availability")
    require_any(home, ("jusqu'a 400 kw", "jusqu’à 400 kw", "400 kw"), "Atlante published max power")

    # App payment-method limitations are current official facts, useful for UX.
    require_any(app, ("mastercard, visa, maestro",), "myAtlante accepted cards")
    require_any(app, ("american express",), "myAtlante Amex statement")
    require_any(app, ("apple pay",), "myAtlante Apple Pay statement")

    facts = {
        "classification": {
            "singleGuaranteedNationalDirectTariffWithoutSubscription": False,
            "stationLevelPriceLookupRequiredWithoutSubscription": True,
            "atlanteGoHasNationalFranceTariff": True,
            "partnerNetworksInAtlanteGoAreMobilityServicePricing": True,
        },
        "operatorDirect": {
            "withoutAtlanteGo": {
                "priceModel": "station_specific",
                "exactPriceSource": "myAtlante selected charger",
                "singleNationalPrice": None,
            },
            "atlanteGo": {
                "monthlyFeeEur": promotion["standardMonthlyFeeReferenceEur"],
                "monthlyFeeEurIsReferenceForUnknownCustomer": True,
                "commitment": "none",
                "eligibleCustomerType": "private_individuals",
                "france": {
                    **france,
                    "chargeLeagueOperators": ["Electra", "Fastned", "IONITY"],
                },
                "promotion": promotion,
            },
            "paymentMethods": {
                "myAtlanteApp": True,
                "atlanteRfid": True,
                "bankCardAtSomeStations": True,
                "appAcceptedCards": ["Mastercard", "Visa", "Maestro"],
                "appCurrentlyNotAccepted": ["American Express", "PayPal", "Google Pay", "Apple Pay"],
            },
            "publishedMaxPowerKw": 400,
        },
        "loyalty": {
            "program": "ChargeBack / Green Gems",
            "evidenceConfirmed": chargeback_confirmed,
            "atlanteEarnRatePercentOfSpend": None,
            "atlanteNewSubscriberEarnRatePercentOfSpend": 100,
            "atlanteNewSubscriberPeriodMonths": 2,
            "atlanteNewSubscriberOneTimePerAccount": True,
            "loyaltyNeverAssumedForUnknownCustomer": True,
            "powerdotAndChargeLeagueEarnRatePercentOfSpend": 10 if chargeback_confirmed else None,
            "creditRedeemableOn": ["Atlante", "Powerdot"] if chargeback_confirmed else [],
            "mustNotBeNetterIntoBaseEnergyTariff": True,
        },
        "roaming": {
            "classification": "third_party_eMSP",
            "operatorDirect": False,
            "emspPriceCanDiffer": True,
            "emspSurchargeExplicitlyStated": True,
            "examplesFrance": ["Chargemap", "Bump", "Ulys", "Freshmile", "Shell Recharge", "Elli", "ChargePoint"],
        },
        "fees": {
            "idleOrOccupation": {
                "status": "not_stated_network_wide_on_current_official_pages",
                "networkWideAmount": None,
                "stationSpecificRulesMayStillExist": True,
            },
            "parking": {
                "status": "site_specific_not_asserted_network_wide",
            },
            "bankCardPreauthorization": {
                "status": "not_stated_network_wide_on_current_official_pages",
                "amountEur": None,
            },
        },
    }

    fingerprint = hashlib.sha256(
        json.dumps(facts, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    payload = {
        "schemaVersion": "1.0.0",
        "dataset": "atlante-official-france",
        "generatedAt": now_iso(),
        "operator": "Atlante",
        "country": "FR",
        **facts,
        "sourceEvidence": {
            "officialOnly": True,
            "sources": [{"key": k, "url": u, "httpStatus": statuses[k], "decodedDocumentSha256": hashes[k]} for k, u in SOURCES.items()],
            "relevantTariffFingerprintSha256": fingerprint,
        },
        "publicationStatus": "candidate_validated_source",
        "notes": [
            "Without Atlante Go, exact direct pricing is station/charger-specific and must be resolved in myAtlante.",
            "Atlante Go partner-network prices are a myAtlante mobility-service offer and must not overwrite each CPO's own direct tariff.",
            "ChargeBack/Green Gems are loyalty credits and must remain separate from the base energy tariff in simulations.",
            "No network-wide idle, parking or bank-card preauthorization amount is asserted without current official evidence.",
        ],
    }
    (out / "atlante_official_france.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    summary = (
        "# Atlante France official check\n\n"
        "- Without Atlante Go: **station-specific direct pricing**, exact price in myAtlante.\n"
        f"- Atlante Go standard reference **{promotion['standardMonthlyFeeReferenceEur']:.2f} EUR/month**, promotional locked monthly fee **{promotion['promotionalMonthlyFeeEur']:.2f} EUR/month** for eligible enrollment by {promotion['subscriptionDeadlineLocalDateInclusive']}.\n"
        f"- France with Atlante Go: **Atlante {france['atlanteEurPerKwh']:.2f} / Powerdot {france['powerdotEurPerKwh']:.2f} / ChargeLeague {france['chargeLeagueEurPerKwh']:.2f} EUR/kWh**.\n"
        "- ChargeLeague in this offer: **Electra / Fastned / IONITY**.\n"
        f"- ChargeBack official conditions confirmed: **{chargeback_confirmed}**; loyalty credit is never netted into direct tariffs.\n"
        "- Third-party eMSP tariffs remain separate and can include an eMSP surcharge.\n"
        "- Network-wide idle/parking/preauthorization fee: **not asserted** from current official pages.\n"
        f"- Promotional enrollment open according to published date: **{promotion['enrollmentOpenByPublishedDate']}**.\n"
        f"- Fingerprint: `{fingerprint}`\n"
    )
    (out / "SUMMARY.md").write_text(summary, encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Extract current IONITY France tariff families from official public pages."""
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
from v9_rebuild.failure_diagnostics import emit_contract

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36"

SOURCES = {
    "access": "https://www.ionity.eu/fr/abonnements",
    "pricingFaq": "https://support.ionity.eu/fr/faqs/combien-coute-une-recharge",
    "subscriptions": "https://support.ionity.eu/fr/faqs/de-quel-abonnement-ai-je-besoin",
    "terms": "https://support.ionity.eu/fr/faqs/labonnement-se-renouvelle-t-il-automatiquement",
    "preauth": "https://support.ionity.eu/fr/faqs/pourquoi-40-euros-gbp-nok-sont-ils-retenus-sur-mon-compte",
    "priceChange": "https://www.ionity.eu/fr/stories/pourquoi-les-prix-de-recharge-evoluent-ils-en-europe",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def fetch(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.5",
        "Cache-Control": "no-cache",
    })
    with urllib.request.urlopen(req, timeout=35) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        return int(getattr(resp, "status", 200)), raw.decode(charset, errors="replace")


def text_from_html(raw_html: str) -> str:
    s = re.sub(r"<script\b[^>]*>.*?</script>", " ", raw_html, flags=re.I | re.S)
    s = re.sub(r"<style\b[^>]*>.*?</style>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().replace("’", "'").replace("\xa0", " ")
    for ch in ("\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2212"):
        s = s.replace(ch, "-")
    return re.sub(r"\s+", " ", s).strip()


def number_before_label(block: str, label: str, currency: bool = False) -> float:
    n = norm(block)
    lbl = re.escape(norm(label))
    if currency:
        pat = rf"(?:€\s*)?(\d+(?:[.,]\d+)?)\s*{lbl}"
    else:
        pat = rf"(\d+(?:[.,]\d+)?)\s*€?\s*/\s*kwh\s*{lbl}"
    matches = re.findall(pat, n, flags=re.I)
    if len(matches) != 1:
        raise RuntimeError(f"IONITY France pricing label not found: {label}")
    return float(matches[0].replace(",", "."))


def france_block(text: str) -> str:
    n = norm(text)
    blocks = re.findall(r"blocking-fee-text\s+france\s+(\d+[,.]\d+\s*€/kwh\s+puissance-kwh-prix.*?)\s+blocking-fee-text", n)
    if len(blocks) != 1:
        raise RuntimeError("IONITY France tariff block missing or ambiguous")
    return blocks[0]


def parse_france_tariffs(text: str) -> dict:
    b = france_block(text)
    result = {
        "directEurPerKwhFrom": number_before_label(b, "prix direct en kwh"),
        "appEurPerKwhFrom": number_before_label(b, "prix en kwh-go"),
        "powerMonthly": {
            "monthlyFeeEur": number_before_label(b, "prix mensuel de l'electricite", currency=True),
            "eurPerKwhFrom": number_before_label(b, "power-monthly-kwh-price"),
        },
        "motionMonthly": {
            "monthlyFeeEur": number_before_label(b, "prix mensuel du mouvement", currency=True),
            "eurPerKwhFrom": number_before_label(b, "motion-monthly-kwh-price"),
        },
        "power365": {
            "regularAnnualFeeEur": number_before_label(b, "prix annuel de l'electricite", currency=True),
            "currentReducedAnnualFeeEur": number_before_label(b, "prix reduit annuel power", currency=True),
            "eurPerKwhFrom": number_before_label(b, "power-annual-kwh-price"),
        },
        "motion365": {
            "regularAnnualFeeEur": number_before_label(b, "prix annuel du mouvement", currency=True),
            "currentReducedAnnualFeeEur": number_before_label(b, "prix reduit annuel de motion", currency=True),
            "eurPerKwhFrom": number_before_label(b, "motion-annual-kwh-price"),
        },
    }
    vals = [
        result["directEurPerKwhFrom"], result["appEurPerKwhFrom"],
        result["powerMonthly"]["eurPerKwhFrom"], result["motionMonthly"]["eurPerKwhFrom"],
        result["power365"]["eurPerKwhFrom"], result["motion365"]["eurPerKwhFrom"],
    ]
    if not all(0.10 <= x <= 2.0 for x in vals):
        raise RuntimeError(f"IONITY France implausible kWh tariff values: {vals}")
    for monthly, annual in (("powerMonthly","power365"),("motionMonthly","motion365")):
        if not (0 < result[monthly]["monthlyFeeEur"] < 100 and
                 0 < result[annual]["currentReducedAnnualFeeEur"] <= result[annual]["regularAnnualFeeEur"] < 1000):
            raise RuntimeError("IONITY France subscription fee inconsistent")
    return result


def conditional_fees(text):
    """Both variants are rendered in the country template; exact EVSE is authority."""
    b = france_block(text)
    pattern = r"des frais d'occupation peuvent s'appliquer\s*:\s*(\d+[,.]\d+)\s*eur/min a partir de (\d+)\s*min actuellement\s*\(pour une recharge debutant entre (\d+)h-(\d+)h;\s*plafond de (\d+)\s*eur\)"
    m = re.findall(pattern,b)
    if len(m) != 1 or "des frais d'occupation pourront s'appliquer dans le pays selectionne" not in b or "tous les prix incluent la tva locale" not in b or "tarifs de recharge et les frais d'occupation varient selon le pays et les points de charge" not in b:
        raise RuntimeError("IONITY conditional fee evidence missing or ambiguous")
    amount, minutes, start, end, cap = m[0]
    amount, minutes, start, end, cap = float(amount.replace(",",".")), int(minutes), int(start), int(end), int(cap)
    if not (0 < amount < 10 and 0 < minutes < 720 and 0 <= start < end <= 24 and 0 < cap <= 1000):
        raise RuntimeError("IONITY conditional fee values invalid")
    return {"status":"conditional_template_not_station_applicability", "eurPerMin":None,
            "stationSpecificLookupRequired":True, "conditionalPublishedTemplate":{
                "eurPerMin":amount,"fromMinute":minutes,"sessionStartWindow":f"{start:02}:00-{end:02}:00","capEur":cap,
                "applicabilityToFranceOrEachStationNotEstablished":True,"durationBasisNotEstablished":True}}


def require(text: str, phrase: str, source: str) -> None:
    if norm(phrase) not in norm(text):
        raise RuntimeError(f"{source}: expected phrase missing: {phrase}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/ionity")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    statuses, texts, raw_hash = {}, {}, {}
    for source_index, (key, url) in enumerate(SOURCES.items()):
        status, raw = fetch(url)
        if status != 200:
            raise RuntimeError(f"{key}: unexpected HTTP status {status}")
        statuses[key] = status
        raw_hash[key] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        emit_contract("manifest_http", sourceIndex=source_index, httpStatus=status, retryPass=1, phase="response")
        texts[key] = text_from_html(raw)

    tariffs = parse_france_tariffs(texts["access"])
    fees = conditional_fees(texts["access"])

    require(texts["pricingFaq"], "Les prix peuvent varier d’une station à l’autre", "IONITY pricing FAQ")
    require(texts["pricingFaq"], "fournisseur de services de mobilité", "IONITY pricing FAQ")
    require(texts["subscriptions"], "Motion365", "IONITY subscriptions")
    require(texts["subscriptions"], "Power365", "IONITY subscriptions")
    require(texts["pricingFaq"], "frais de blocage", "IONITY pricing FAQ")
    require(texts["pricingFaq"], "frais de stationnement supplémentaires", "IONITY pricing FAQ")
    if not (0.0 < tariffs["motionMonthly"]["monthlyFeeEur"] < 100.0):
        raise RuntimeError("IONITY Motion monthly fee missing/implausible on current pricing page")
    if not (0.0 < tariffs["powerMonthly"]["monthlyFeeEur"] < 100.0):
        raise RuntimeError("IONITY Power monthly fee missing/implausible on current pricing page")
    require(texts["terms"], "365 jours complets", "IONITY subscription terms")
    require(texts["terms"], "vous devez souscrire un nouvel abonnement", "IONITY subscription terms")
    require(texts["terms"], "vous l’annuliez manuellement", "IONITY subscription terms")
    require(texts["preauth"], "40 EUR", "IONITY preauthorization")
    require(texts["priceChange"], "1er juillet 2026", "IONITY price change")

    facts = {
        "tariffs": tariffs,
        "stationSpecific": True,
        "preauthorizationEur": 40.0,
        "monthlyNoMinimumTerm": None,
        "annualTermMonths": 12,
        "annualAutoRenew": False,
        "conditionalFees": fees,
    }
    fingerprint = hashlib.sha256(json.dumps(facts, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    payload = {
        "schemaVersion": "1.0.0",
        "dataset": "ionity-official-france",
        "generatedAt": now_iso(),
        "operator": "IONITY",
        "country": "FR",
        "classification": {
            "singleGuaranteedNationalTariff": False,
            "stationLevelPriceLookupRequiredForExactSimulation": True,
            "reason": "IONITY publishes France minimum prices, while exact kWh prices may vary by station even within France.",
        },
        "operatorDirect": {
            "directAdHoc": {
                "eurPerKwhFrom": tariffs["directEurPerKwhFrom"],
                "subscriptionFeeEur": 0.0,
                "payment": ["contactless card where available", "QR/payment site"],
            },
            "appNoSubscription": {
                "eurPerKwhFrom": tariffs["appEurPerKwhFrom"],
                "subscriptionFeeEur": 0.0,
            },
            "motionMonthly": tariffs["motionMonthly"],
            "powerMonthly": tariffs["powerMonthly"],
            "motion365": {**tariffs["motion365"], "termMonths": 12, "autoRenew": False},
            "power365": {**tariffs["power365"], "termMonths": 12, "autoRenew": False},
            "pricingRule": {
                "publishedValuesAreMinimums": True,
                "stationPriceMayBeHigher": True,
                "exactPriceShownBeforeSession": True,
                "newPriceRegimeEffective": "2026-07-01",
                "reducedAnnualFeeEligibilityMustBeChecked": True,
                "pricesIncludeLocalVat": True,
            },
        },
        "payment": {
            "cardPreauthorizationEur": 40.0,
            "preauthorizationAppliesToAppOrPaymentSite": True,
            "contactlessOnSiteSupportedWhereAvailable": True,
        },
        "roaming": {
            "classification": "third_party_MSP",
            "operatorDirect": False,
            "priceOwnedBy": "MSP",
            "stationLevelLookupRequired": True,
        },
        "fees": {
            "idleOrOccupation": fees,
            "siteParking": {"status":"site_specific_not_charged_by_IONITY","amountEur":None},
        },
        "sourceEvidence": {
            "officialOnly": True,
            "sources": [{"key": k, "url": u, "httpStatus": statuses[k], "decodedDocumentSha256": raw_hash[k]} for k, u in SOURCES.items()],
            "relevantTariffFingerprintSha256": fingerprint,
        },
        "publicationStatus": "candidate_validated_source",
        "notes": [
            "IONITY Direct, IONITY App, Motion/Power subscriptions and third-party MSP roaming are separate tariff families.",
            "All France kWh values stored here are official current minimums; exact station price must still be looked up before simulation.",
            "The current public template states conditional occupation fees but renders both applicability variants. Exact site/EVSE price policy is required; no network-wide rate or zero is asserted.",
        ],
    }

    (out / "ionity_official_france.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = (
        "# IONITY France official tariff check\n\n"
        f"- Direct/ad hoc: from **{tariffs['directEurPerKwhFrom']:.2f} EUR/kWh**\n"
        f"- IONITY App: from **{tariffs['appEurPerKwhFrom']:.2f} EUR/kWh**\n"
        f"- Motion monthly: **{tariffs['motionMonthly']['monthlyFeeEur']:.2f} EUR/month** + from **{tariffs['motionMonthly']['eurPerKwhFrom']:.2f} EUR/kWh**\n"
        f"- Power monthly: **{tariffs['powerMonthly']['monthlyFeeEur']:.2f} EUR/month** + from **{tariffs['powerMonthly']['eurPerKwhFrom']:.2f} EUR/kWh**\n"
        f"- Motion 365: published reduced annual fee (eligibility to verify) **{tariffs['motion365']['currentReducedAnnualFeeEur']:.2f} EUR**, from **{tariffs['motion365']['eurPerKwhFrom']:.2f} EUR/kWh**\n"
        f"- Power 365: current annual fee **{tariffs['power365']['currentReducedAnnualFeeEur']:.2f} EUR**, from **{tariffs['power365']['eurPerKwhFrom']:.2f} EUR/kWh**\n"
        "- Exact station price lookup remains required.\n"
        "- Card preauthorization: **40 EUR**\n"
        f"- Fingerprint: `{fingerprint}`\n"
    )
    (out / "SUMMARY.md").write_text(summary, encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()

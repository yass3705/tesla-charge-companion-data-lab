#!/usr/bin/env python3
"""Extract Zunder France tariff rules from current official public sources."""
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

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140 Safari/537.36"
SOURCES = {
    "drivers": "https://www.zunder.com/fr/utilisateur-ve/",
    "subscriptions": "https://www.zunder.com/fr/suscripciones/",
    "leasingSocial": "https://www.zunder.com/fr/leasing-social",
    "leasingTerms": "https://www.zunder.com/_landings/leasing-social/Conditions_Legales_Club_Social_Leasing_13042026.html",
    "payment": "https://www.zunder.com/fr/faqs/comment-puis-je-payer-pour-un-chargement-sur-zunder/",
    "activation": "https://www.zunder.com/fr/faqs/comment-activer-une-charge-sur-zunder/",
    "dynamic": "https://www.zunder.com/fr/zunder-deploie-de-nouveaux-tarifs-dynamiques-dans-laube-et-les-vosges/",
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
    return re.sub(r"\s+", " ", s.lower().replace("’", "'")).strip()


def has_price(text: str, value: float) -> bool:
    """Match a €/kWh amount by numeric value, independent of decimal formatting."""
    n = norm(text)
    for token in re.findall(r"(?<!\d)(\d+(?:[,.]\d{1,3})?)(?!\d)\s*€?\s*/?\s*kwh", n, flags=re.I):
        try:
            if abs(float(token.replace(",", ".")) - value) < 0.0005:
                return True
        except ValueError:
            pass
    return False


def require(text: str, needles: tuple[str, ...], label: str) -> None:
    n = norm(text)
    if not any(norm(x) in n for x in needles):
        raise RuntimeError(f"{label}: expected official evidence not found")


def france_grid(drivers: str) -> dict:
    """Parse only the country-specific sections; never use the generic teaser."""
    n = norm(drivers)
    blocks = re.split(r"\bfrance\s+tva\s+20\s*%\s*incl\.?", n)[1:]
    blocks = [re.split(r"\bportugal\s+tva\s+23\s*%\s*incl\.?", b, maxsplit=1)[0] for b in blocks]
    detail = [b for b in blocks if all(re.search(r"\b"+name+r"\b", b) for name in ("alicorne","vinci","a63","risle","troyes","charmes"))]
    summary = [b for b in blocks if "sans abonnement" in b and "easy" in b and "pro" in b and b not in detail]
    if len(detail) != 1 or len(summary) != 1:
        raise RuntimeError("Zunder France country-specific sections missing or ambiguous")
    sections = re.split(r"\b(alicorne|vinci|a63|risle|troyes|charmes)\b", detail[0])
    if sections[1::2] != ["alicorne","vinci","a63","risle","troyes","charmes"]:
        raise RuntimeError("Zunder France concession order or identity ambiguous")
    by_name = dict(zip(sections[1::2],sections[2::2]))
    amount = r"(\d+[,.]\d{1,3})\s*€\s*/\s*kwh"
    def rate(text, label, optional=False):
        vals = re.findall(label+r"\s*"+amount, text)
        if not vals and optional and not re.search(label, text):
            return None
        if not vals or len(set(vals)) != 1:
            raise RuntimeError("Zunder France price missing or ambiguous for a scoped band")
        v = float(vals[0].replace(",","."))
        if not .05 <= v <= 2:
            raise RuntimeError("Zunder France price outside sanity range")
        return v
    def grid(text, optional_mid=False):
        return {"acEurPerKwh":rate(text,r"\bcharge ac"),
                "upTo150KwEurPerKwh":rate(text,r"\bcharge rapide\s*·\s*jusqu'a\s*150\s*kw",optional_mid),
                "above150KwEurPerKwh":rate(text,r"\bcharge rapide\s*·\s*plus de\s*150\s*kw")}
    def dynamic_range(text):
        vals = re.findall(r"tarif horaire\s*·\s*selon la plage\s*(\d+[,.]\d{1,3})\s*[–-]\s*"+amount,text)
        if len(vals) != 1:
            raise RuntimeError("Zunder France dynamic range missing or ambiguous")
        lo,hi = [float(v.replace(",",".")) for v in vals[0]]
        if not .05 <= lo <= hi <= 2:
            raise RuntimeError("Zunder France dynamic range invalid")
        return [lo,hi]
    standard = {"upTo50KwEurPerKwh":rate(sections[0],r"\bcharge rapide\s*·\s*jusqu'a\s*50\s*kw",True),
                "above50KwEurPerKwh":rate(sections[0],r"\bcharge rapide\s*·\s*plus de\s*50\s*kw"),
                "exactPriceSource":"Zunder app selected charging point"}
    if rate(summary[0],r"\bsans abonnement") != standard["above50KwEurPerKwh"]:
        raise RuntimeError("Zunder France reference price conflict")
    return {"standard":standard,"grids":{
        "alicorne":grid(by_name["alicorne"],True),"vinci":grid(by_name["vinci"]),"a63":grid(by_name["a63"]),
        "risle":{"upTo50KwEurPerKwh":rate(by_name["risle"],r"\bjusqu'a\s*50\s*kw"),
                 "above50KwEurPerKwh":rate(by_name["risle"],r"\bplus de\s*50\s*kw")},
        "troyes":{"dynamicRangeEurPerKwh":dynamic_range(by_name["troyes"])},
        "charmes":{"dynamicRangeEurPerKwh":dynamic_range(by_name["charmes"])}},
        "easy":rate(summary[0],r"\beasy"),"pro":rate(summary[0],r"\bpro")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/zunder")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    texts: dict[str, str] = {}
    statuses: dict[str, int] = {}
    for key, url in SOURCES.items():
        status, raw = fetch(url)
        if status != 200:
            raise RuntimeError(f"{key}: HTTP {status}")
        statuses[key] = status
        texts[key] = text_from_html(raw)

    drivers = norm(texts["drivers"])
    subs = norm(texts["subscriptions"])
    leasing = norm(texts["leasingSocial"])
    leasing_terms = norm(texts["leasingTerms"])
    payment = norm(texts["payment"])
    activation = norm(texts["activation"])
    dynamic = norm(texts["dynamic"])

    # Country-specific evidence takes precedence over generic legacy teaser.
    current = france_grid(drivers)
    require(drivers, ("prix exact de chaque point s'affiche toujours dans l'app",), "Zunder exact station price source")

    # Subscription monthly fee and credit from the plan page, energy rate
    # only from the France country-specific table (not Spain hourly prices).
    require(subs, ("1,99 €/mois", "1,99€/mois"), "Zunder Easy monthly fee")
    require(subs, ("11,99 €/mois", "11,99€/mois"), "Zunder Pro monthly fee")
    require(subs, ("1%",), "Zunder no-plan credit")
    require(subs, ("3%",), "Zunder Easy credit")
    require(subs, ("5%",), "Zunder Pro credit")
    require(subs, ("sans engagement",), "Zunder no commitment")

    # Roaming layer: Zunder as eMSP on third-party CPOs.
    require(drivers, ("0,99 €/session", "0,99€/session"), "Zunder roaming service fee")
    require(drivers, ("prix fixe par l'operateur du point", "prix fixé par l’opérateur du point", "prix fixe par l'operateur"), "Zunder roaming CPO component")

    # Social leasing special eligibility-limited offer.
    if not has_price(leasing_terms, 0.39) or not has_price(leasing_terms, 0.45):
        raise RuntimeError("Zunder Social Leasing power-band prices missing")
    require(leasing_terms, ("31 decembre 2026", "31/12/2026"), "Zunder Social Leasing deadline")
    require(leasing, ("leasing social",), "Zunder Social Leasing program")

    # Payment methods and card prepayment model.
    require(activation, ("tpe", "terminal"), "Zunder payment terminal")
    require(activation, ("pass rfid",), "Zunder RFID")
    require(activation, ("plug & charge", "plug&charge", "autocharge"), "Zunder Plug&Charge")
    require(payment, ("montant que vous indiquez",), "Zunder card prepayment user-chosen amount")

    # Dynamic tariff proof for current France exceptions.
    if not has_price(dynamic, 0.49) or not has_price(dynamic, 0.40):
        raise RuntimeError("Zunder Troyes current dynamic tariff evidence missing")
    require(dynamic, ("8h et 18h",), "Zunder Troyes daytime window")
    require(dynamic, ("18h et 8h",), "Zunder Troyes off-peak window")

    if current["grids"]["troyes"]["dynamicRangeEurPerKwh"] != [0.40, 0.49]:
        raise RuntimeError("Zunder Troyes range changed; requalify time bands")
    current["grids"]["troyes"].update(day0800To1800EurPerKwh=0.49, night1800To0800EurPerKwh=0.40)

    facts = {
        "classification": {
            "singleFlatNationalPublicTariff": False,
            "stationLevelPriceLookupRequiredForExactPublicPrice": True,
            "subscriptionPricesApplyAcrossZunderFrance": True,
            "specialConcessionAndDynamicTariffsExist": True,
        },
        "operatorDirect": {
            "franceReferencePublic": current["standard"],
            "specialFranceGrids": current["grids"],
            "subscriptions": {
                "none": {"monthlyFeeEur": 0.0, "creditPercent": 1},
                "easy": {"monthlyFeeEur": 1.99, "eurPerKwh": current["easy"], "creditPercent": 3, "commitment": "none"},
                "pro": {"monthlyFeeEur": 11.99, "eurPerKwh": current["pro"], "creditPercent": 5, "commitment": "none"},
            },
            "paymentMethods": ["Zunder app", "TPE bank card", "Zunder RFID/eZCard", "Plug&Charge/Autocharge"],
            "bankCardPrepayment": {"fixedNetworkWideAmountEur": None, "model": "user_selects_prepaid_amount_then_unused_balance_refunded"},
        },
        "specialPrograms": {
            "socialLeasing2026": {
                "generalPublicTariff": False,
                "eligibilityLimited": True,
                "upTo50KwEurPerKwh": 0.39,
                "above50KwEurPerKwh": 0.45,
                "validUntil": "2026-12-31",
                "mustNotReplaceGeneralPublicTariff": True,
            }
        },
        "loyalty": {
            "classification": "future_charge_credit",
            "mustRemainSeparateFromBaseEnergyTariff": True,
            "noPlanPercent": 1,
            "easyPercent": 3,
            "proPercent": 5,
        },
        "roaming": {
            "classification": "Zunder_eMSP_on_third_party_CPO",
            "operatorDirect": False,
            "zunderServiceFeeEurPerSession": 0.99,
            "plusCpoPrice": True,
            "mustNotOverwriteThirdPartyCpoDirectTariff": True,
        },
        "fees": {
            "idleOrOccupation": {
                "status": "not_stated_network_wide_on_current_checked_official_pricing_pages",
                "networkWideAmount": None,
            },
            "parking": {"status": "site_specific_not_asserted_network_wide"},
        },
    }

    fingerprint = hashlib.sha256(json.dumps(facts, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    payload = {
        "schemaVersion": "1.0.0",
        "dataset": "zunder-official-france",
        "generatedAt": now_iso(),
        "operator": "Zunder",
        "country": "FR",
        **facts,
        "sourceEvidence": {
            "officialOnly": True,
            "sources": [{"key": k, "url": u, "httpStatus": statuses[k]} for k, u in SOURCES.items()],
            "relevantTariffFingerprintSha256": fingerprint,
        },
        "publicationStatus": "candidate_validated_source",
        "notes": [
            "Zunder public France pricing is not represented as one national flat price because power, concession and location-specific tariffs exist.",
            "Easy/Pro subscription pricing and loyalty credit are kept separate from the public station grid.",
            "Social Leasing is eligibility-limited and must never be shown as a general-public default.",
            "When Zunder is used on another CPO through roaming, the 0.99 EUR/session eMSP fee is added to that CPO's price.",
            "No network-wide idle/occupation fee is asserted without current official evidence.",
        ],
    }

    (out / "zunder_official_france.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = (
        "# Zunder France official check\n\n"
        f"- France public reference: {current['standard']}; unknown bands are null, exact station lookup required.\n"
        f"- Easy: {current['easy']} EUR/kWh + 1.99 EUR/month + 3% credit.\n"
        f"- Pro: {current['pro']} EUR/kWh + 11.99 EUR/month + 5% credit.\n"
        "- No plan: **1% future-charge credit**.\n"
        "- Social Leasing 2026: **<=50 kW 0.39; >50 kW 0.45 EUR/kWh**, eligibility-limited through 2026-12-31.\n"
        "- Roaming via Zunder on third-party CPO: **0.99 EUR/session + CPO price**.\n"
        "- Troyes dynamic public tariff: **0.49 EUR/kWh 08:00-18:00; 0.40 EUR/kWh 18:00-08:00**.\n"
        "- Network-wide idle/parking fee: **not asserted**.\n"
        f"- Fingerprint: `{fingerprint}`\n"
    )
    (out / "SUMMARY.md").write_text(summary, encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Extract current Belib' Paris tariff rules and official network observations."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import subprocess
import tempfile
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from belib_pdf_cells import parse_charging, parse_booking

UA = "TeslaChargeCompanion/9 belib-official-tariff"
SOURCES = {
    "offers": "https://belib.paris/fr/offers?accountType=PERSONAL",
    "faq": "https://belib.paris/fr/assistance/faq",
    "home": "https://belib.paris/fr/home",
    "bookingPdf": "https://belib.paris/assets/pdf/belib-booking-tariffs-fr-en.pdf",
    "chargingPdf": "https://belib.paris/assets/pdf/belib-charging-tariffs-fr-en.pdf",
    "staticApi": "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/belib-points-de-recharge-pour-vehicules-electriques-donnees-statiques/records?limit=20",
    "liveApi": "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/belib-points-de-recharge-pour-vehicules-electriques-disponibilite-temps-reel/records?limit=20",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def request_bytes(url: str) -> tuple[int, bytes, str | None]:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "*/*",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.6",
        "Cache-Control": "no-cache",
    })
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw=resp.read(5*1024*1024+1)
        if len(raw)>5*1024*1024:raise ValueError("Belib response bound")
        return int(getattr(resp, "status", 200)), raw, resp.headers.get_content_charset()


def html_text(url: str) -> tuple[int, str]:
    status, raw, charset = request_bytes(url)
    s = raw.decode(charset or "utf-8", errors="replace")
    s = re.sub(r"<script\b[^>]*>.*?</script>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<style\b[^>]*>.*?</style>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return status, re.sub(r"\s+", " ", html.unescape(s)).strip()


def optional_html_text(url: str) -> tuple[int, str]:
    # Refusals stop this path; do not retry using other routes or credentials.
    return html_text(url)

def json_get(url: str) -> tuple[int, dict]:
    status, raw, _ = request_bytes(url)
    return status, json.loads(raw.decode("utf-8"))


def pdf_layout_and_sha(url: str) -> tuple[int, bytes, str]:
    status, raw, _ = request_bytes(url)
    if status != 200 or not raw.startswith(b"%PDF-") or len(raw)>5*1024*1024:
        raise ValueError("Belib official PDF response contract")
    sha = hashlib.sha256(raw).hexdigest()
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(raw);f.flush()
        result=subprocess.run(["pdftotext","-bbox-layout",f.name,"-"],check=True,capture_output=True,timeout=30)
    if not 0<len(result.stdout)<=3*1024*1024:raise ValueError("Belib PDF layout bound")
    return status,result.stdout,sha


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s.lower().replace("’", "'")).strip()


def require(text: str, needles: tuple[str, ...], label: str) -> None:
    n = norm(text)
    if not any(norm(x) in n for x in needles):
        raise RuntimeError(f"{label}: expected official evidence not found")


def numeric_tokens(text: str) -> list[float]:
    out = []
    for m in re.finditer(r"(?<![\d,.])(\d+(?:[,.]\d+)?)(?![\d,.])", norm(text)):
        try:
            out.append(float(m.group(1).replace(",", ".")))
        except ValueError:
            pass
    return out


def has_value(text: str, value: float, tol: float = 0.0005) -> bool:
    return any(abs(x - value) <= tol for x in numeric_tokens(text))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/belib")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    statuses: dict[str, int] = {}
    # The PDF is the tariff-cell authority, independently from HTML plan/access
    # metadata. Preserve exact public layout evidence first.
    statuses["chargingPdf"],charging_bbox,charging_sha=pdf_layout_and_sha(SOURCES["chargingPdf"])
    statuses["bookingPdf"],booking_bbox,booking_sha=pdf_layout_and_sha(SOURCES["bookingPdf"])
    scoped=out/"pdf-scoped";scoped.mkdir()
    (scoped/"charging.bbox.xml").write_bytes(charging_bbox)
    (scoped/"booking.bbox.xml").write_bytes(booking_bbox)
    proof={"schemaVersion":1,"status":"held","publication":False,"source":"FR:belib_pdf_scoped","observedAt":now_iso(),
           "pdfs":{
               "charging":{"sourceUrl":SOURCES["chargingPdf"],"pdfSha256":charging_sha,"bboxSha256":hashlib.sha256(charging_bbox).hexdigest(),"bboxSize":len(charging_bbox)},
               "booking":{"sourceUrl":SOURCES["bookingPdf"],"pdfSha256":booking_sha,"bboxSha256":hashlib.sha256(booking_bbox).hexdigest(),"bboxSize":len(booking_bbox)}},
           "scope":{"country":"FR","city":"Paris","operator":"Belib'","parkingIncluded":False,"htmlAndInventoryRefreshed":False}}
    try:
        charging=parse_charging(charging_bbox);booking=parse_booking(booking_bbox)
    except ValueError as exc:
        code=str(exc)
        proof["reason"]=code if re.fullmatch(r"pdf_[a-z0-9_]{1,90}",code) else "pdf_contract"
        (scoped/"receipt.json").write_text(json.dumps(proof,indent=2,ensure_ascii=False)+"\n")
        raise
    proof.update(status="verified_public_pdf_tariffs",charging=charging,booking=booking)
    (scoped/"receipt.json").write_text(json.dumps(proof,indent=2,ensure_ascii=False)+"\n")
    grid=charging["rows"]
    # Preserve the normal planned HTML/IRVE reads; no fallback after refusal.
    # A complete source manifest is emitted only if these other contracts pass.
    statuses["offers"], offers = optional_html_text(SOURCES["offers"])
    statuses["faq"], faq = optional_html_text(SOURCES["faq"])
    statuses["home"], home = optional_html_text(SOURCES["home"])
    statuses["staticApi"], static_data = json_get(SOURCES["staticApi"])
    statuses["liveApi"], live_data = json_get(SOURCES["liveApi"])
    if any(v!=200 for v in statuses.values()):raise RuntimeError("Belib official source HTTP failure")
    def unique_price(text,pattern,label):
        values={float(v.replace(",",".")) for v in re.findall(pattern,text,re.I)}
        if len(values)!=1 or not 0<next(iter(values))<=100:raise ValueError("Belib "+label+" scope missing or ambiguous")
        return next(iter(values))
    annual_non=unique_price(offers,r"Offre\s+non\s+r[ée]sident\s+([0-9]+(?:[,.][0-9]+)?)\s*€\s*/\s*an","nonresident annual")
    annual_res=unique_price(offers,r"Offre\s+r[ée]sident\s+([0-9]+(?:[,.][0-9]+)?)\s*€\s*/\s*an","resident annual")
    annual_faq=unique_price(faq,r"co[uû]tent\s+([0-9]+(?:[,.][0-9]+)?)\s*€\s*TTC\s+par\s+an","FAQ annual")
    if annual_non!=annual_res or annual_faq!=annual_res:raise ValueError("Belib annual plan divergence")
    annual=annual_res
    roaming=unique_price(faq,r"frais d['’]itin[ée]rance sortante sont au prix d['’]\s*([0-9]+(?:[,.][0-9]+)?)\s*€\s*TTC\s+par session","outgoing roaming")
    preauth=unique_price(faq,r"pr[ée]lev[ée]\s+d['’]\s*([0-9]+(?:[,.][0-9]+)?)\s*€","signup preauthorization")
    valid=unique_price(faq,r"valable pendant\s+(\d+)\s+ans?\b","subscription duration")
    if valid!=1: raise ValueError("Belib subscription duration not supported")
    require(offers, ("tarif de la réservation est offert la nuit",), "resident booking free")
    require(offers, ("entre 20h et 8h",), "resident booking window")
    require(offers, ("20h - 23h", "20h-23h"), "resident peak window")
    require(offers, ("23h - 08h", "23h-08h"), "resident offpeak window")
    require(faq, ("renouvellement de votre abonnement est automatique",), "auto renewal")
    require(faq, ("carte bancaire directement sur le totem",), "visitor bank-card access")
    require(faq, ("qr code disponible sur la borne",), "visitor QR access")
    require(faq, ("pré-autorisation", "pre-autorisation"), "signup preauthorization")
    require(faq, ("n'est pas débitée",), "preauthorization not charged")
    require(faq, ("bornes Flex ou Moto",), "resident tariff scope")
    require(home, ("temps branche = temps facture", "temps branché = temps facturé"), "connected-time billing")
    # HTML has to corroborate each actual PDF tariff number; no fixed old
    # values or arbitrary page number used as the primary source.
    for values in (v for row in grid.values() for cell in row.values() for v in cell.values() if v>0):
        if not has_value(offers,values):raise ValueError("Belib official PDF and offer page diverge")

    static_count = int(static_data.get("total_count") or 0)
    live_count = int(live_data.get("total_count") or 0)
    samples = []
    seen = set()
    for row in static_data.get("results") or []:
        name = row.get("nom_station") or row.get("name") or row.get("adresse_station") or row.get("adresse")
        addr = row.get("adresse_station") or row.get("adresse")
        evse = row.get("id_pdc_itinerance") or row.get("id_pdc")
        key = (name, addr)
        if key in seen:
            continue
        seen.add(key)
        samples.append({
            "stationName": name,
            "address": addr,
            "evseId": evse,
            "powerKw": row.get("puissance_nominale") or row.get("puiss_max"),
        })
        if len(samples) >= 3:
            break

    live_status_counts: dict[str, int] = {}
    for row in live_data.get("results") or []:
        s = str(row.get("statut_pdc") or "unknown")
        live_status_counts[s] = live_status_counts.get(s, 0) + 1

    facts = {
        "classification": {
            "network": "Belib'",
            "localPublicConcession": True,
            "operator": "Total Marketing France / TotalEnergies Charging Services",
            "geography": "Paris",
            "singleFlatTariff": False,
            "tariffDependsOnCustomerAndChargerClass": True,
        },
        "chargerClasses": {
            "moto": {"publishedPowerKw": 3.7},
            "flex": {"publishedPowerKw": 7},
            "boost": {"publishedPowerKw": 22},
            "boostPlus": {"publishedPowerKw": 50},
        },
        "visitor":{"subscriptionRequired":False,"paymentMethods":["bank card at totem","QR code","Belib app"],**grid["visitor"]},
        "subscriptions":{"annualFeeEur":annual,"validityYears":int(valid),"autoRenewal":True,
            "nonResident":grid["nonResident"],
            "residentParis":{"day":grid["day"],"night2000To2300":grid["night2000To2300"],"night2300To0800":grid["night2300To0800"]},
            "cardPreauthorizationDuringSignupEur":preauth,"cardPreauthorizationIsNotCharged":True},
        "reservation":{"subscriberOnly":True,**{k:v for k,v in booking.items() if k!="effectiveFrom"},
                       "residentParisFreeBetween2000And0800":True},
        "fees":{"longConnection":charging["longConnection"]},
        "roaming": {
            "incomingThirdPartyBadge": {
                "classification": "third_party_eMSP",
                "operatorDirect": False,
                "interoperabilityAgreementRequired": True,
                "priceSetByThirdPartyProvider": True,
            },
            "outgoingBelibBadge": {
                "classification": "Belib_eMSP_on_third_party_CPO",
                "operatorDirect": False,
                "serviceFeeEurPerSession": roaming,
                "plusCpoPrice": True,
            },
        },
        "inventory": {
            "officialStaticDataset": True,
            "staticPointCountObserved": static_count,
            "officialLiveAvailabilityDataset": True,
            "livePointCountObserved": live_count,
            "liveStatusSampleCountsFirst20": live_status_counts,
            "samples": samples,
            "volatileCountsExcludedFromTariffFingerprint": True,
        },
    }

    tariff_signature = {
        k: facts[k]
        for k in ("classification", "chargerClasses", "visitor", "subscriptions", "reservation", "fees", "roaming")
    }
    tariff_signature["bookingPdfSha256"] = booking_sha
    tariff_signature["chargingPdfSha256"] = charging_sha
    fingerprint = hashlib.sha256(json.dumps(tariff_signature, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    payload = {
        "schemaVersion": "1.0.0",
        "dataset": "belib-official-paris",
        "generatedAt": now_iso(),
        "operator": "Belib'",
        "country": "FR",
        "city": "Paris",
        **facts,
        "sourceEvidence": {
            "officialOnly": True,
            "tariffEffectiveFrom": charging["effectiveFrom"],
            "bookingEffectiveFrom": booking["effectiveFrom"],
            "chargingPdfBBoxSha256":hashlib.sha256(charging_bbox).hexdigest(),
            "bookingPdfBBoxSha256":hashlib.sha256(booking_bbox).hexdigest(),
            "pdfProof":"out/belib/pdf-scoped/receipt.json",
            "bookingPdfSha256": booking_sha,
            "chargingPdfSha256": charging_sha,
            "sources": [{"key": k, "url": u, "httpStatus": statuses[k]} for k, u in SOURCES.items()],
            "relevantTariffFingerprintSha256": fingerprint,
        },
        "publicationStatus": "candidate_validated_source",
        "notes": [
            "Belib is a Paris local public charging concession and must not be replaced by a generic TotalEnergies national tariff.",
            "Moto/Flex daytime prices combine energy and connected-time components; billing continues until unplugging.",
            "Resident night energy-only rates apply to Moto/Flex; Boost and Boost+ retain their time tariffs.",
            "Parking prices and parking credits are intentionally outside the TCC Belib pricing scope.",
            "Official Paris Open Data provides both static IRVE data and live EVSE availability; volatile live counts are excluded from the tariff fingerprint.",
            "Current charging and booking amounts are read from exact official table cells; PDF evidence is separate from other HTML and inventory checks. If other source scope is blocked, retain only the qualified PDF evidence, not an importable full collection.",
        ],
    }

    (out / "belib_official_paris.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary="# Belib Paris official check\n\n"
    summary+=f"- Charging tariff effective: **{charging['effectiveFrom']}**; reservation effective: **{booking['effectiveFrom']}**.\n"
    for plan,cells in grid.items():summary+=f"- {plan}: {json.dumps(cells,ensure_ascii=False,sort_keys=True)}\n"
    summary+=f"- Subscription: {annual:g} EUR/year; outgoing roaming: {roaming:g} EUR/session plus CPO.\n"
    summary+=f"- Long connection: {charging['longConnection']['eurPerHourAfterThreshold']:g} EUR/hour after {charging['longConnection']['thresholdHours']} h.\n"
    summary+=f"- Official static/live point counts observed: **{static_count}/{live_count}**.\n- Fingerprint: `{fingerprint}`\n"
    (out / "SUMMARY.md").write_text(summary, encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()

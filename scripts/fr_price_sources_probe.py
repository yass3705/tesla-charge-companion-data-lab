#!/usr/bin/env python3
"""One look at public French sources that may hold prices for networks still without a direct price. Counts and samples only."""
import collections, csv, io, json, sys, urllib.request

PREFIXES = set("""FROTH FRVIA FR505 FRALN FRFR1 FRSSD FRLMS FRQPK FRETI FREVC FREVZ FRTCB FRBE3 FREFL FRHXW FRWGO FRY55 FRCG0 FRQOV FRR3M FRQVI FRIKA FRVIR FRP01 FRENT FRGSP FRDRV FRE04 FRWA2 FRV75 FRIIM FRPD1 FRMBZ FRADP FRZEE FRPKG FRAIR FRS81 FR5GS FRATL FRSGA FRS91 FRGYM FRIGF FROSC FRG10 FRSEV FR0NX FRE11 FRDLM FRSYS FRTLS FRSRG FRS27 FRLIB FRM38 FRBMP FRS84 FRAUT FRLUM FRPY2 FRZP1 FRESE FRROS FRC36 FRWII FRMW1 FRIXL FRZWO FRCPI FRURW FRONE FRGFX FR0CU FRBHM FRFZD FREMO FR911 FRIMX FRZPE FRTDA FRION FRORV FRSOR FRS82 FR55C FRMIL FRQWT FRPLN FRZTL FRACA FREVA FREVE FRDJB FRBPE FRHPC FRILF FRIZM FREPI FRMOT FRS32 FRPVD FRALS FRS54 FRERA FRPL1 FRAU1 FRPRP FRSEA FRMAP FRYAW FREVB FRLE2 FRZMA FRBEZ FREF1 FREVM FROZE FRS29 FRZIM FREVT FRC01 FRECH FRM06 FRMAU FRIDX FRELY BEDRV FRELC FRATN FRRVE FRRSE FRS23 ESZUN FRNDA FRSMI DKMON FRAGX FRH01 FRS44 FRS49 FRVIS FRJRC FRZET FRHOP FRLST FRECP FRS88 FRSHE FR3R3 FRALD FRM29 FRE10 FRM13 FRPAM FRS30 FR073 FREMS FRRYM FRZKA FRTNM FRS35 FRCHA FRBFC FREKL FRG51 FRHDT FRUBI FR62B FRMBI FRCAG FR190 FRSEO FRZSU FRE00 FRHPB FRS22 NLLMS FRCTS""".split())
UA = {"User-Agent": "tcc-data-lab/1.0"}


def get(url, limit=400_000_000):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.status, r.geturl(), r.read(limit)


def show(*parts):
    print("P|" + "|".join(str(p).replace("\n", " ")[:300] for p in parts))


def irve():
    _, _, raw = get("https://www.data.gouv.fr/api/1/datasets/685965d0ab901919e14a4a1b/")
    resources = json.loads(raw)["resources"]
    for r in resources:
        show("resource", r["id"], r["title"], r.get("format"), r.get("filesize"), r["url"])
    chosen = [r for r in resources if (r.get("format") or "").startswith("csv") and "dynam" not in (r["title"] + r["url"]).lower()][:1]
    for r in chosen:
        _, url, raw = get(r["latest"])
        rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";" if raw[:3000].count(b";") > raw[:3000].count(b",") else ",")
        show("columns", rows.fieldnames)
        texts, owners, total, priced = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter), collections.Counter(), collections.Counter()
        for row in rows:
            code = (row.get("id_pdc_itinerance") or "").replace("*", "").replace(" ", "").upper()[:5]
            total[code] += 1
            text = " ".join((row.get("tarification") or "").split())
            if code in PREFIXES:
                owners[code][(row.get("datagouv_organization_or_owner") or "", row.get("datagouv_dataset_id") or "", row.get("datagouv_resource_id") or "")] += 1
                if text:
                    priced[code] += 1
                    texts[code][text[:140]] += 1
        for code in sorted(PREFIXES, key=lambda c: -priced[c]):
            if total[code]:
                show("irve", code, total[code], priced[code], owners[code].most_common(1)[0], texts[code].most_common(4))


def monta():
    _, _, raw = get("https://monta.imgix.net/roaming-data/monta-as-a-cpo-pricing.json")
    data = json.loads(raw)
    show("monta", len(raw), type(data).__name__, len(data), list(data)[:5] if isinstance(data, dict) else "")
    rows = data if isinstance(data, list) else next((v for v in data.values() if isinstance(v, list)), [])
    show("row", json.dumps(rows[0])[:290] if rows else "none")
    codes = collections.Counter()
    for row in rows:
        for v in row.values() if isinstance(row, dict) else ():
            if isinstance(v, str) and v.upper().replace("*", "").startswith("FR") and len(v) > 7:
                codes[v.upper().replace("*", "")[:5]] += 1
    show("fr", codes.most_common(40))


def izivia():
    sys.path.insert(0, "scripts")
    from izivia_fast_probe import request
    for path in ("marketing-networks", "networks", "filters", "map/filters", "map/marketing-networks", "configuration"):
        status, body = request(path)
        show("path", path, status, json.dumps(body, ensure_ascii=False)[:290])
    empty = {"chargingConnectors": [], "supportsAutocharge": False, "onlyTwentyFourSeven": False, "onlyAvailable": False, "capabilityTypes": [], "marketingNetworkIds": []}
    status, markers = request("map/markers", "POST", {"square": {"centerLng": 2.2, "centerLat": 46.2, "zoom": 5}, "filters": empty})
    show("markers", status, len(markers), json.dumps(markers[:2])[:280])
    if status != 200:
        return
    families, texts = collections.Counter(), collections.defaultdict(collections.Counter)
    step = max(1, len(markers) // 260)
    for marker in markers[::step]:
        status, d = request(f"charging-locations/{marker['id']}", "POST", {"filters": empty})
        if status != 200:
            families[f"HTTP {status}"] += 1
            continue
        family = "*".join(str(d.get("legacyId") or "none").split("*")[:4])
        families[family] += 1
        if sum(families.values()) < 3:
            show("detail", json.dumps(d, ensure_ascii=False)[:290])
        import urllib.parse
        q = {k: v for k, v in (("legacyId", d.get("legacyId")), ("stationEmipId", d.get("firstStationEmipId"))) if v}
        status, items = request(f"charging-locations/{marker['id']}/pricing-info-items?" + urllib.parse.urlencode(q)) if q else (0, [])
        for item in items if isinstance(items, list) else []:
            for t in item.get("rawPricingInfos") or item.get("pricingInfos") or ["(rien)"]:
                texts[family][(item.get("itemType"), str(t)[:110])] += 1
    for f, n in families.most_common(40):
        show("family", f, n, texts[f].most_common(3))


{"irve": irve, "monta": monta, "izivia": izivia}[sys.argv[1]]()

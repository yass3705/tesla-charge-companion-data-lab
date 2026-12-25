"""Powerdot France: the operator's own pay-as-you-go price of every charger (public ad-hoc service, read only).

Method of the 2026-10 national extraction, kept as is: charger names come from the national register,
the message carries only that name, and no session or payment is ever opened.
"""
import re, struct, time, urllib.error, urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

ENDPOINT = "https://api.pwrdt.com/powerdot.adhoc.v1.AdhocAPI/GetChargerInfo"
HEADERS = {"User-Agent": "Mozilla/5.0 TCC-Powerdot-national-direct-extractor", "Content-Type": "application/grpc-web+proto", "Accept": "application/grpc-web+proto",
           "X-Grpc-Web": "1", "Origin": "https://adhoc.pwrdt.com", "Referer": "https://adhoc.pwrdt.com/"}
PARTS = {0: "UNSPECIFIED", 1: "ENERGY", 2: "FLAT", 3: "PARKING_TIME", 4: "TIME"}


def varint(data, pos):
    value = shift = 0
    while True:
        if pos >= len(data):
            raise ValueError("truncated message")
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7


def fields(data):
    """Field number -> values, in order (protobuf wire format)."""
    out, pos = defaultdict(list), 0
    while pos < len(data):
        tag, pos = varint(data, pos)
        wire = tag & 7
        if wire == 0:
            value, pos = varint(data, pos)
        elif wire in (1, 5):
            size = 8 if wire == 1 else 4
            [value] = struct.unpack("<d" if wire == 1 else "<f", data[pos:pos + size])
            pos += size
        elif wire == 2:
            size, pos = varint(data, pos)
            value = data[pos:pos + size]
            if len(value) != size:
                raise ValueError("truncated message")
            pos += size
        else:
            raise ValueError(f"unknown wire type {wire}")
        out[tag >> 3].append(value)
    return out


def boxed(message, number, text=False):
    """Optional wrapped value: absent box -> None, empty box -> zero."""
    if number not in message:
        return None
    inner = fields(message[number][0])
    value = inner[1][0] if 1 in inner else (b"" if text else 0)
    return value.decode("utf-8", "replace") if text else value


def seconds(message, number):
    if number not in message:
        return None
    inner = fields(message[number][0])
    return (inner[1][0] if 1 in inner else 0) + (inner[2][0] if 2 in inner else 0) / 1e9


def element(raw):
    outer = fields(raw)
    parts = []
    for item in outer[1]:
        part = fields(item)
        code = part[1][0] if 1 in part else 0
        parts.append({"type": PARTS.get(code, str(code)), "pricePerUnit": boxed(part, 2)})
    limits = {}
    if 2 in outer and outer[2][0]:
        inner = fields(outer[2][0])
        limits = {name: boxed(inner, n) for n, name in {1: "minKwh", 2: "maxKwh", 3: "minPowerKw", 4: "maxPowerKw"}.items() if n in inner}
        limits.update({name: seconds(inner, n) for n, name in {5: "minDurationSec", 6: "maxDurationSec"}.items() if n in inner})
        limits.update({f"field{n}": True for n in inner if n > 6})
    return {"priceComponents": parts, "restrictions": limits or None}


def connector(raw):
    m = fields(raw)
    out = {"connectorNumber": boxed(m, 1), "status": m[3][0] if 3 in m else None, "type": m[6][0] if 6 in m else None,
           "maxPowerKw": boxed(m, 9), "evseNumber": boxed(m, 10), "tariff": None}
    if 11 in m:
        t = fields(m[11][0])
        vat = boxed(t, 5)
        out["tariff"] = {"id": boxed(t, 1, True), "currencyCode": boxed(t, 2, True), "elements": [element(e) for e in t[4]],
                         "isVatIncluded": None if vat is None else bool(vat), "subscriptionActive": boxed(t, 6)}
    return out


def answer(raw):
    pos, body, trailer = 0, None, ""
    while pos + 5 <= len(raw):
        flag, size = raw[pos], struct.unpack(">I", raw[pos + 1:pos + 5])[0]
        part = raw[pos + 5:pos + 5 + size]
        pos += 5 + size
        if flag & 0x80:
            trailer += part.decode("utf-8", "replace")
        elif body is None:
            body = part
    return body, trailer


def charger_name(code):
    """FRPD1E + site (3+3) + hardware + connector digit -> SIT_CIT_HARDWARE, as the operator writes it."""
    match = re.fullmatch(r"FRPD1E(.{3})(.{3})(.+)\d", code)
    return "_".join(match.groups()) if match else None


def read(name, stop, halt):
    raw = name.encode()
    if len(raw) >= 128:
        raise ValueError("unexpected charger name")
    message = b"\x0a" + bytes([len(raw)]) + raw
    request = urllib.request.Request(ENDPOINT, data=b"\x00" + struct.pack(">I", len(message)) + message, headers=HEADERS, method="POST")
    for attempt in range(3):
        if halt:
            raise halt[0]
        try:
            with urllib.request.urlopen(request, timeout=20) as reply:
                body, trailer = answer(reply.read(3_000_000))
                trailer += f"grpc-status: {reply.headers.get('grpc-status') or ''}"
            if body is None:
                code = re.search(r"grpc-status:\s*(\d+)", trailer)
                code = int(code[1]) if code else None
                if code in (7, 16):  # permission denied, unauthenticated
                    halt.append(stop(403))
                    raise halt[0]
                if code == 8:  # resource exhausted
                    halt.append(stop(429))
                    raise halt[0]
                return {"chargerName": name, "error": f"grpc {code}"}
            message = fields(body)
            charger, place = fields(message[1][0]), fields(message[2][0]) if 2 in message else {}
            return {"chargerName": name, "connectors": [connector(c) for c in charger[5]],
                    "location": {label: boxed(place, n, n < 9) for n, label in {1: "name", 2: "address", 3: "zipcode", 4: "city", 8: "id", 9: "latitude", 10: "longitude"}.items()}}
        except urllib.error.HTTPError as error:
            if error.code in (401, 403, 429):
                wait = error.headers.get("Retry-After") if error.headers else None
                halt.append(stop(error.code, int(wait) if wait and wait.isdigit() else None))
                raise halt[0] from None
            if error.code < 500:
                return {"chargerName": name, "error": f"HTTP {error.code}"}
            failure = f"HTTP {error.code}"
        except (OSError, ValueError, IndexError, struct.error) as error:
            failure = type(error).__name__
        time.sleep(1 + attempt)
    return {"chargerName": name, "error": failure}


def collect(rows, stop):
    codes, unnamed = defaultdict(set), 0
    for row in rows:
        code = re.sub(r"[^A-Z0-9]", "", str(row.get("id_pdc_itinerance") or "").upper())
        if code.startswith("FRPD1E"):
            name = charger_name(code)
            if name:
                codes[name].add(code)
            else:
                unnamed += 1
    if not 1500 <= len(codes) <= 20000:
        raise ValueError(f"Powerdot register scope: {len(codes)} chargers")
    halt = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        found = list(pool.map(lambda name: read(name, stop, halt), sorted(codes)))
    good = [{**r, "evseIds": sorted(codes[r["chargerName"]])} for r in found if "error" not in r]
    errors = Counter(r["error"] for r in found if "error" in r)
    priced = [c for r in good for c in r["connectors"] if c["tariff"] and c["tariff"]["elements"]]
    if len(good) < 0.75 * len(codes) or len(priced) < 5000:
        raise ValueError(f"Powerdot coverage: {len(good)} chargers of {len(codes)}, {len(priced)} prices, {dict(errors)}")
    report = {"registerPoints": sum(map(len, codes.values())), "chargers": len(codes), "read": len(good), "notAnswered": dict(errors), "unnamedPoints": unnamed, "pricedConnectors": len(priced),
              "energyPrices": dict(sorted(Counter(p["pricePerUnit"] for c in priced for e in c["tariff"]["elements"] for p in e["priceComponents"] if p["type"] == "ENERGY").items()))}
    return {"schemaVersion": 1, "dataset": "powerdot-direct-france", "country": "FR", "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "source": {"endpoint": ENDPOINT, "sourceType": "direct_cpo_public_adhoc_api", "roaming": False}, "report": report, "chargers": good}, report

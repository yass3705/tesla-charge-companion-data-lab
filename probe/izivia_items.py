"""Read-only: every place of the IZIVIA map left without a price, with its price items and its lines of the national register."""
import base64, gzip, json, os, re, sys, tempfile, time, urllib.parse
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, "scripts")
import daily_direct as d, izivia_fast_probe, izivia_map_weekly as w
izivia_fast_probe._MIN_INTERVAL_SECONDS = 1.0
kept = d.last_reading("iziviamap", "izivia-map-france.json.gz")
empty = [p for p in kept["places"] if not p["texts"]]
print("places", len(kept["places"]), "without words", len(empty), Counter(p["family"] for p in empty))
with tempfile.TemporaryDirectory() as t: rows = list(d.register(Path(t)))
lines = defaultdict(list); prefix = defaultdict(list)
for p in empty: prefix[p["family"]].append(p)
for r in rows:
    code = d.key(r.get("id_pdc_itinerance")); m = w.CODE.fullmatch(code)
    if not m: continue
    digits = code[len("FRXXXE") + len(m[1]):]
    for p in prefix.get(m[1], ()):
        if digits.startswith(p["number"]) and digits != p["number"]:
            try: at = d.spot(r)
            except Exception: continue
            if w.metres(p["lat"], p["lon"], *at) < 150:
                lines[p["id"]].append([code, r.get("puissance_nominale"), r.get("prise_type_2"), r.get("prise_type_combo_ccs"), r.get("id_pdc_local"), r.get("id_station_local"), r.get("nom_station")])
start = time.time(); out = []
for p in empty:
    if time.time() - start > 420: print("cut at", len(out)); break
    q = {"legacyId": "", }
    s, det = w.ask(d.Stop, f"charging-locations/{p['id']}", "POST", {"filters": w.FILTERS})
    if s != 200: out.append([p, s, None, None]); continue
    q = {k: v for k, v in (("legacyId", det.get("legacyId")), ("stationEmipId", det.get("firstStationEmipId"))) if v}
    s, items = w.ask(d.Stop, f"charging-locations/{p['id']}/pricing-info-items?" + urllib.parse.urlencode(q))
    out.append([p, s, det.get("chargingConnectorsStats"), items, lines[p["id"]]])
raw = base64.b64encode(gzip.compress(json.dumps(out, ensure_ascii=False).encode(), 9)).decode()
for i in range(0, len(raw), 4000): print("B64", raw[i:i + 4000])

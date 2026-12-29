"""Read-only: how the public IZIVIA map writes the price of stations with several powers."""
import json, sys, time, urllib.parse
sys.path.insert(0, "scripts")
import izivia_fast_probe, izivia_map_weekly as w
izivia_fast_probe._MIN_INTERVAL_SECONDS = 1.0
class Stop(Exception):
    def __init__(self, status, _): super().__init__(status)
SITES = {"Laxou GF": (48.69308, 6.13735), "Montlucon GF (priced)": None}
import gzip
rows = json.loads(gzip.open("data/national/france-irve-static-v9/all.json.gz").read())
want = [r for r in rows if r[0] in ("FRIGFPFRAI23",)] + [r for r in rows if any("EFRAI" in c for g in r[8] for c in g[6]) and ("MONTLU" in r[1].upper() or "COLMAR" in r[1].upper() or "ROMANS" in r[1].upper())]
want += [r for r in rows if any(c.startswith("FR") and "EOTHR" in c for g in r[8] for c in g[6])][:0]
def cut(v, n=1500): return json.dumps(v, ensure_ascii=False)[:n]
for r in want[:4]:
    print("=====", r[0], r[1], r[3], r[4], [(g[3], g[6]) for g in r[8]])
    status, answer = w.ask(Stop, "map/markers", "POST", {"square": {"centerLng": r[4], "centerLat": r[3], "zoom": 13}, "filters": w.FILTERS})
    near = sorted((w.metres(r[3], r[4], m["pos"][1], m["pos"][0]), m["id"]) for m in answer if len(m.get("pos") or []) == 2)[:3]
    print("near", near)
    for gap, ident in near:
        if gap > 150: continue
        status, d = w.ask(Stop, f"charging-locations/{ident}", "POST", {"filters": w.FILTERS})
        print("PLACE", ident, round(gap), status, d.get("legacyId"), d.get("name"), "keys", sorted(d)); print(cut(d, 5000))
        q = {k: v for k, v in (("legacyId", d.get("legacyId")), ("stationEmipId", d.get("firstStationEmipId"))) if v}
        status, items = w.ask(Stop, f"charging-locations/{ident}/pricing-info-items?" + urllib.parse.urlencode(q))
        print("ITEMS", status, cut(items, 5000))

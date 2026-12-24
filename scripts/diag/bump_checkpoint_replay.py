"""Offline comparison of retained Bump texts. Bounded output, no provider call."""
import collections, gzip, json, re, sys
from pathlib import Path
root = Path(sys.argv[1])
old = {}
for f in (root / "collection-1209").rglob("*"):
    if f.is_file():
        b = f.read_bytes()
        try: j = json.loads(gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b)
        except Exception: continue
        if isinstance(j, dict) and j.get("dataset") == "bump-direct-public-graphql-tariffs-france": old = j["tariffGroups"]
new = {}
for d in ("state-1216a", "state-1224"):
    s = json.loads((root / d / "checkpoint/checkpoint.json").read_bytes())
    new[d] = {g: u["value"]["tariff"] for g, u in s["phases"]["tariff"]["successes"].items()}
keep = lambda t: t and {k: t[k] for k in ("tariffId", "energyEurPerKwh", "timeEurPerHour", "flatFeeEur", "minPriceEur", "isTariffChangingInTime", "parkingText", "long")}
n = new["state-1224"]
for g, t in sorted(n.items()):
    if t and t["isTariffChangingInTime"]:
        print("PAIR " + json.dumps({"g": g, "old": keep(old.get(g)), "new": keep(t)}, ensure_ascii=False))
for g, t in sorted(new["state-1216a"].items()):
    if t and t["isTariffChangingInTime"] and (g not in n or n[g]["long"] != t["long"]):
        print("PAIR16 " + json.dumps({"g": g, "old": keep(old.get(g)), "new": keep(t)}, ensure_ascii=False))
shape = lambda s: re.sub(r"[0-9]+(?:[.,][0-9]+)?", "N", s or "")
c, ex = collections.Counter(), {}
for d, rows in (("old", old), ("new", n)):
    for g, t in rows.items():
        if t and not t["isTariffChangingInTime"]:
            k = (d, shape(t["long"]), shape(t["parkingText"])); c[k] += 1; ex.setdefault(k, keep(t))
for k, v in c.items(): print("STATIC", v, json.dumps([k, ex[k]], ensure_ascii=False))
print("null", [g for g, t in n.items() if not t], "missing-old", len(set(old) - set(n)), "added", len(set(n) - set(old)))

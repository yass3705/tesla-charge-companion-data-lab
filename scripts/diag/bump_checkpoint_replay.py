"""Offline proof of the Bump correction on every retained tariff. No provider call."""
import collections, gzip, json, sys
from pathlib import Path
root = Path(sys.argv[1]); sys.path.insert(0, sys.argv[2] + "/scripts")
from bump_variable_tariff_parser import parse_tariff
old = {}
for f in (root / "collection-1209").rglob("*"):
    if f.is_file():
        b = f.read_bytes()
        try: j = json.loads(gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b)
        except Exception: continue
        if isinstance(j, dict) and j.get("dataset") == "bump-direct-public-graphql-tariffs-france": old = j["tariffGroups"]
NUM = ("energyEurPerKwh", "timeEurPerHour", "flatFeeEur", "minPriceEur")
bad = 0
for d in ("state-1216a", "state-1224"):
    s = json.loads((root / d / "checkpoint/checkpoint.json").read_bytes()); c = collections.Counter()
    for g, u in s["phases"]["tariff"]["successes"].items():
        t = u["value"]["tariff"]; kind = "variable" if t["isTariffChangingInTime"] else "static"
        try: rules = parse_tariff(t)["rules"]
        except Exception as e:
            c[kind + "_rejected"] += 1; print("REJECT", d, kind, g, repr(e)[:300]); bad += kind == "variable"; continue
        c[kind + "_read"] += 1
        if kind == "static":
            v = {"energy": "energyEurPerKwh", "flat_fee": "flatFeeEur", "minimum_total": "minPriceEur"}
            got = {v[r["kind"]]: r.get("eurPerKwh", r.get("amountEur")) for r in rules}
            same = all((t[k] is None) == (k not in got) and (t[k] is None or abs(t[k] - got[k]) < 1e-3) for k in NUM)
            c["static_matches_api"] += same; bad += not same
            if not same: print("DIFF", d, g, t["long"], rules, {k: t[k] for k in NUM})
        o = old.get(g)
        if o and all(o[k] == t[k] for k in NUM) and o["tariffId"] == t["tariffId"]:
            try: before = parse_tariff(o)["rules"]
            except Exception: c["old_unreadable"] += 1; continue
            c["same_rules_as_0912"] += before == rules; bad += before != rules
            if before != rules: print("CHANGED", d, g, before, rules)
        else: c["new_or_repriced"] += 1
    print("RESULT", d, json.dumps(c, sort_keys=True))
sys.exit(bool(bad))

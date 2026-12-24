"""Offline replay of retained Bump states. Bounded output, no provider call, no publication."""
import collections, gzip, hashlib, json, sys
from pathlib import Path
root, code = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(code / "scripts"))
from bump_variable_tariff_parser import parse_tariff

def tariffs_report(items):
    c, fails = collections.Counter(), collections.Counter()
    samples = {}
    for gid, t in items:
        c["groups"] += 1
        if not isinstance(t, dict):
            c["null"] += 1; continue
        if t.get("isTariffChangingInTime"):
            c["variable"] += 1
            try: parse_tariff(t)
            except Exception as e:
                k = type(e).__name__ + ": " + str(e)[:200]
                fails[k] += 1; samples.setdefault(k, (gid, t.get("long")))
        else: c["static"] += 1
    print(" ", dict(c), "parseFailures", sum(fails.values()))
    for k, n in fails.items(): print("   FAIL", n, k, "\n   SAMPLE", json.dumps(samples[k], ensure_ascii=False)[:1500])

states = {}
for d in sorted(root.glob("state-*")):
    p = json.loads((d / "proof.json").read_bytes())
    print("==", d.name, json.dumps({k: v for k, v in p.items() if k != "checkpointManifestSha256"}, sort_keys=True)[:3500])
    cp = d / "checkpoint/checkpoint.json"
    if cp.is_file():
        s = json.loads(cp.read_bytes()); states[d.name] = s
        print("  binding", s["binding"][:12], "notBefore", s["notBefore"], {k: (v["plan"][:12], len(v["successes"])) for k, v in s["phases"].items()})
        groups = {str(e["tariffGroupId"]) for u in s["phases"]["map"]["successes"].values() for l in u["value"]["locations"] for e in l["evses"] if e["tariffGroupId"]}
        got = set(s["phases"].get("tariff", {}).get("successes", {}))
        print("  mapGroups", len(groups), "saved", len(got), "notSaved", len(groups - got))
        tariffs_report((g, u["value"]["tariff"]) for g, u in s["phases"].get("tariff", {}).get("successes", {}).items())
for d in sorted(root.glob("collection-*")):
    for f in sorted(d.rglob("*")):
        if not f.is_file(): continue
        b = f.read_bytes()
        try: j = json.loads(gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b)
        except Exception: continue
        if isinstance(j, dict) and j.get("dataset") == "bump-direct-public-graphql-tariffs-france":
            print("==", d.name, json.dumps(j["counts"]), json.dumps({k: v for k, v in j["source"].items() if k != "headers"}))
            tariffs_report(j["tariffGroups"].items())

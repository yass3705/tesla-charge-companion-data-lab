"""Bind the reviewed dynamic gate and G5 ledger to an immutable preview bundle."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from scripts.g66b3_quote_gate import QuoteGate, SCOPE
from scripts.g66b5e_dynamic_gate import DynamicPlannerGate

RECOVERY_SHA = "cc8f947aaf9946a9c08e650d43f186a3f55816418f2a18b740adc1ad1f667bd4"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare(restored, bundle, destination):
    restored, bundle, destination = (p.resolve() for p in (restored, bundle, destination))
    checkout = Path(__file__).resolve().parents[1]
    if destination.exists() or checkout in destination.parents:
        raise ValueError("New private directory outside checkout required")
    raw = (restored / "manifest.json").read_bytes()
    if sha(raw) != RECOVERY_SHA:
        raise ValueError("Recovery manifest mismatch")
    archives = {e["artifact"]: e for e in json.loads(raw)["artifacts"]}

    def member(artifact, name):
        data = (restored / f"{artifact}.zip").read_bytes()
        if sha(data) != archives[artifact]["zipSha256"]:
            raise ValueError(f"Artifact {artifact} digest mismatch")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return z.read(name)

    manifest = (bundle / "manifest.json").read_bytes()
    if sha(manifest) != bundle.name:
        raise ValueError("Candidate manifest mismatch")
    national, = [e for e in json.loads(manifest)["sources"] if e["source"] == "FR:irve_static"]
    if national["path"] != "FR__irve_static.json":
        raise ValueError("Unexpected canonical path")
    raw = (bundle / national["path"]).read_bytes()
    lineage = json.loads(member(15156287580, "g66b6c-bump-report.json"))["lineage"]
    if sha(raw) != national["sha256"]:
        raise ValueError("Candidate national SHA differs")
    served = json.loads(raw)
    raw = gzip.decompress(member(15137656729, "g66b2-national-active-canonical.json.gz")) + b"\n"
    if sha(raw) != lineage["nationalCanonicalSha256"]:
        raise ValueError("Gate national SHA differs")
    canonical = json.loads(raw)
    if served["source"]["artifactSha256"] != canonical["source"]["artifactSha256"]:
        raise ValueError("Different national source generations")
    for name, keys in (("stations", ("sourceStationId","cpoId","publicAccessDecision")),
                       ("evses", ("stationId","sourceEvseId","officialEvseId")),
                       ("connectors", ("evseId","plugType","powerKw","kind","officialConnectorId"))):
        index = {r["id"]:r for r in served[name]}
        if any(r["id"] not in index or any(r.get(k)!=index[r["id"]].get(k) for k in keys) for r in canonical[name]):
            raise ValueError("Audited scope missing in complete national catalogue: "+name)
    del served, index
    del raw
    crosswalk = json.loads(gzip.decompress(member(15137656729, "g66b2-november-crosswalk.json.gz")))
    offers = member(lineage["rawArtifact"], "g6-refined-offers.csv.gz")
    if sha(offers) != lineage["rawExportSha256"]:
        raise ValueError("Refined offer generation differs")
    offers = list(csv.DictReader(io.StringIO(gzip.decompress(offers).decode())))
    original = json.loads(member(15138409570, "g66b3-report.json"))["lineage"]
    legacy = QuoteGate(offers, crosswalk, canonical, lineage["candidateSha256"], original)
    gate = DynamicPlannerGate(legacy, lineage)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp) / "gate"
        stage.mkdir()
        database = stage / "ledger.sqlite"
        # Stream the private ledger rather than allocating its full size in memory.
        archive = restored / "15059529583.zip"
        if sha(archive.read_bytes()) != archives[15059529583]["zipSha256"]:
            raise ValueError("G5 artifact mismatch")
        import shutil
        with zipfile.ZipFile(archive) as z, z.open("g5-matching-v6.sqlite") as src, database.open("xb") as out:
            shutil.copyfileobj(src, out)
        with sqlite3.connect(database.as_uri()+"?mode=ro&immutable=1", uri=True) as db:
            approved = {(str(n), str(s)) for n, s in db.execute("SELECT national_id,source_id FROM v6_identity_matches")}
        if approved != {(r["national_id"],r["source_id"]) for r in crosswalk}:
            raise ValueError("Ledger identities differ from the candidate projection")
        rows = [{k:r[k] for k in (*SCOPE,"national_id","evse_id","national_mode","national_kw")}
                for r in legacy.bound.values()]
        descriptor = dict(bundleId=bundle.name, nationalCanonicalSha256=lineage["nationalCanonicalSha256"],
                          catalogueSha256=national["sha256"],
                          gateCodeSha=lineage["codeSha"], recoverySha256=RECOVERY_SHA,
                          ledgerArtifact=15059529583, matched=len(approved), bound=len(rows),
                          unbound=len(approved)-len(rows), signatures=len(legacy.registry))
        for name, obj in (("descriptor",descriptor),("bindings",rows),("registry",legacy.registry),
                          ("legacy-lineage",original),("lineage",lineage)):
            (stage / (name+".json")).write_text(json.dumps(obj, ensure_ascii=False,separators=(",",":")))
        stage.rename(destination)
    return descriptor


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("restored","bundle","out"):
        parser.add_argument("--"+arg, type=Path, required=True)
    args=parser.parse_args()
    print(json.dumps(prepare(args.restored,args.bundle,args.out)))

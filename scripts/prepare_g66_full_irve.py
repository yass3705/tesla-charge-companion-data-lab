"""Rebuild the entire national catalogue from the same signed static IRVE input as the gate."""
import argparse
import gzip
import hashlib
import json
import tempfile
import zipfile
from pathlib import Path

from scripts.prepare_g66_preview_gate import RECOVERY_SHA
from v9_rebuild.canonical import normalize_france_irve_compact
from v9_rebuild.snapshot import prepare

ROOT = Path(__file__).resolve().parents[1]


def full_irve(restored, destination):
    digest = lambda data: hashlib.sha256(data).hexdigest()
    manifest = (restored / "manifest.json").read_bytes()
    if digest(manifest) != RECOVERY_SHA:
        raise ValueError("Recovery manifest mismatch")
    pins = {r["artifact"]: r["zipSha256"] for r in json.loads(manifest)["artifacts"]}
    def archive(number):
        path = restored / f"{number}.zip"
        if digest(path.read_bytes()) != pins[number]:
            raise ValueError("Recovery archive mismatch")
        return zipfile.ZipFile(path)
    with archive(15137656729) as audit:
        pin = json.loads(audit.read("g66b2-report.json"))["sourcePin"]
    with archive(pin["national"]["artifact"]) as national:
        def read(suffix):
            name, = [n for n in national.namelist() if n.endswith("/france-irve-static-v9/" + suffix)]
            return national.read(name)
        compact = read("all.json.gz")
        metadata = read("manifest.json")
    if digest(compact) != pin["allSha256"] or json.loads(metadata)["allSha256"] != pin["allSha256"]:
        raise ValueError("Static national source mismatch")
    access = (ROOT / "reports/france/irve-public-access-validation-ledger.json").read_bytes()
    data = normalize_france_irve_compact(json.loads(gzip.decompress(compact)), artifact_sha256=pin["allSha256"],
        access_ledger=json.loads(access), access_ledger_sha256=digest(access), source_manifest_bytes=metadata)
    destination = destination.resolve()
    if ROOT == destination or ROOT in destination.parents:
        raise ValueError("Use isolated storage")
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        path = Path(tmp) / "full.json"
        path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))+"\n")
        del data
        return prepare({"FR:irve_static": path}, destination)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--restored",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    print(full_irve(args.restored,args.out))

"""Share the exact public OICP response between historical Swiss collectors."""
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import urllib.request

URL = "https://data.geo.admin.ch/ch.bfe.ladestellen-elektromobilitaet/data/oicp/ch.bfe.ladestellen-elektromobilitaet.json"


def validate(raw):
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("Invalid OICP document")
    groups = payload.get("EVSEData")
    if not isinstance(groups, list) or any(not isinstance(g, dict) or not g.get("OperatorID")
            or not isinstance(g.get("EVSEDataRecord"), list) for g in groups):
        raise ValueError("Malformed Swiss OICP operator groups")


    if not groups or not any(g["EVSEDataRecord"] for g in groups):
        raise ValueError("Swiss OICP empty: keep last verified generation")
    if any(not isinstance(row, dict) or not str(row.get("EvseID") or "").strip()
           for g in groups for row in g["EVSEDataRecord"]):
        raise ValueError("Invalid Swiss OICP identity")


def operator_records(groups, operator):
    """Return exact national records and keys that cannot uniquely identify one PDC."""
    records = {}
    seen = set()
    repeated = set()
    for group in groups:
        for row in group["EVSEDataRecord"]:
            key = row.get("EvseID")
            if not isinstance(key, str) or not key.strip():
                if group["OperatorID"] == operator:
                    raise ValueError("Missing national EVSE identifier")
                continue
            if key in seen:
                repeated.add(key)
            seen.add(key)
            if group["OperatorID"] == operator:
                records[key] = row
    return records, repeated.intersection(records)


def open_national(request, timeout):
    path, sha = os.environ.get("TCC_CH_OICP_FILE"), os.environ.get("TCC_CH_OICP_SHA256")
    if request.full_url != URL:
        raise ValueError("Unexpected national input URL")
    if path is None and sha is None:
        return urllib.request.urlopen(request, timeout=timeout)
    if not path or not re.fullmatch(r"[a-f0-9]{64}", sha or "") or Path(path).is_symlink():
        raise ValueError("Incomplete Swiss input pin")
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("Swiss national input SHA mismatch")
    validate(raw)
    return io.BytesIO(raw)


def acquire(destination):
    destination.mkdir()  # A new acquisition cannot replace a prior snapshot.
    request = urllib.request.Request(URL, headers={"User-Agent": "Tesla-Charge-Companion/9", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as response:
        if response.status != 200:
            raise ValueError("Swiss national acquisition failed")
        raw = response.read()
        headers = {k:response.headers.get(k) for k in ("Content-Length","Content-Encoding","Date","Last-Modified","ETag","Age","Cache-Control","X-Cache","Content-Type")}
        transport = dict(status=response.status, headers=headers, size=len(raw), wireSha256=hashlib.sha256(raw).hexdigest())
        print("TRANSPORT", json.dumps(transport))
        if headers["Content-Length"] and len(raw)!=int(headers["Content-Length"]):
            raise ValueError("truncated OICP response")
    if raw.startswith(b"\x1f\x8b"):
        raw = gzip.decompress(raw)
    print("DECODED",len(raw),hashlib.sha256(raw).hexdigest())
    validate(raw)
    sha = hashlib.sha256(raw).hexdigest()
    (destination / "national.json").write_bytes(raw)
    manifest = {"transport":transport,"source": URL, "sha256": sha, "bytes": len(raw),
                "retrievedAt": datetime.now(timezone.utc).isoformat(), "runId": os.environ.get("GITHUB_RUN_ID")}
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return sha


if __name__ == "__main__":
    print(acquire(Path(sys.argv[1])))

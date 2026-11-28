#!/usr/bin/env python3
"""Restore only the two previously independently reviewed immutable source packages."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from v9_rebuild.orchestrator import artifact_digest, validated_dependency
REPO = "yass3705/tesla-charge-companion-data-lab"
REPO_ID = 1339783323
RECEIPTS = {
    "waat": ("FR_waat_inventory.json", "cwd_script", 52705),
    "e55c": ("FR_electric55_chain.json", "electric55_chain", 369529),
}

def api(path):
    return subprocess.check_output(["gh", "api", "repos/" + REPO + "/" + path])

def sha(data):
    return hashlib.sha256(data).hexdigest()

def restore(kind, out, get=api):
    receipt_name, module, zip_size = RECEIPTS[kind]
    receipt = json.loads((ROOT / "docs/v9-rebuild/evidence/renewal-20261128/" / receipt_name).read_bytes())
    if receipt["technicalValidation"] != "PASS" or receipt["jobConclusion"] != "success":
        raise ValueError("No qualified source receipt")
    out = out.resolve()
    if out.exists() or out == ROOT or ROOT in out.parents:
        raise ValueError("New isolated dependency directory required")
    run_id = receipt["runId"]
    run = json.loads(get(f"actions/runs/{run_id}"))
    if (run["id"] != run_id or run["head_sha"] != receipt["runHeadSha"]
            or run["head_branch"] != receipt["runBranch"] or run["workflow_id"] != receipt["workflowId"]
            or run["repository"]["id"] != REPO_ID or run["repository"]["full_name"] != REPO
            or run["status"] != "completed" or run["conclusion"] != receipt["runConclusion"]
            or run["event"] != receipt["event"] or run["run_attempt"] != 1):
        raise ValueError("Reviewed run origin mismatch")
    jobs = json.loads(get(f"actions/runs/{run_id}/jobs?per_page=100"))["jobs"]
    job = [j for j in jobs if j["id"] == receipt["jobId"]]
    if len(job) != 1 or job[0]["status"] != "completed" or job[0]["conclusion"] != "success":
        raise ValueError("Reviewed job not successful")
    artifacts = json.loads(get(f"actions/runs/{run_id}/artifacts?per_page=100"))["artifacts"]
    matches = [a for a in artifacts if a["id"] == receipt["artifactId"]]
    if len(matches) != 1:
        raise ValueError("Reviewed dependency unavailable")
    a = matches[0]
    origin = a["workflow_run"]
    if (a["expired"] or a["name"] != "tcc-v9-tariff-renewal-0"
            or a["size_in_bytes"] != zip_size or a["digest"] != "sha256:" + receipt["artifactZipSha256"]
            or origin["id"] != run_id or origin["repository_id"] != REPO_ID
            or origin["head_repository_id"] != REPO_ID or origin["head_sha"] != receipt["runHeadSha"]
            or origin["head_branch"] != receipt["runBranch"]):
        raise ValueError("Reviewed ZIP metadata mismatch")
    raw = get(f"actions/artifacts/{a['id']}/zip")
    if len(raw) != zip_size or sha(raw) != receipt["artifactZipSha256"]:
        raise ValueError("Reviewed ZIP integrity mismatch")
    source = receipt["sourceId"]
    prefix = "objects/" + source.replace(":", "_") + "/" + receipt["artifactSetSha256"] + "/"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        expected = {"manifest.json"} | {prefix + f["path"] for f in receipt["files"]}
        if (len(names) != len(set(names)) or set(names) != expected or z.testzip() is not None
                or any(stat.S_ISLNK(i.external_attr >> 16) for i in z.infolist())):
            raise ValueError("Unexpected ZIP entries or CRC mismatch")
        manifest = json.loads(z.read("manifest.json"))
        rows = manifest["sources"]
        if manifest["schema_version"] != 1 or manifest["status"] != "complete" or len(rows) != 1:
            raise ValueError("Unexpected dependency manifest")
        row = rows[0]
        if (row["source"] != source or row["module"] != module or row["status"] != "ok"
                or row["artifact_set_sha256"] != receipt["artifactSetSha256"]
                or row["files"] != receipt["files"] or row["artifact"] not in expected):
            raise ValueError("Reviewed manifest mismatch")
        digest = hashlib.sha256()
        for f in sorted(receipt["files"], key=lambda f: f["path"]):
            p = PurePosixPath(f["path"])
            if p.is_absolute() or ".." in p.parts:
                raise ValueError("Unsafe path")
            data = z.read(prefix + f["path"])
            if len(data) != f["bytes"] or sha(data) != f["sha256"]:
                raise ValueError("Reviewed file integrity mismatch")
            digest.update(f["path"].encode() + b"\0" + f["sha256"].encode("ascii") + b"\n")
        if digest.hexdigest() != receipt["artifactSetSha256"]:
            raise ValueError("Reviewed set integrity mismatch")
        for name in sorted(expected):
            target = out / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(name))
    state = validated_dependency(out, source, module)
    if artifact_digest(state) != (receipt["artifactSetSha256"], receipt["files"]):
        raise ValueError("Restored file set mismatch")
    return {"source": source, "runId": run_id, "artifactId": a["id"], "artifactSetSha256": receipt["artifactSetSha256"],
            "artifactZipSha256": receipt["artifactZipSha256"], "status": "PASS", "supplierRequests": 0}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=RECEIPTS)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    print(json.dumps(restore(args.kind, args.out), sort_keys=True))

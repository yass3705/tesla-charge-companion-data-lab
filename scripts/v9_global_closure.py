#!/usr/bin/env python3
"""One bounded G2 closure: historical evidence inventory, isolated per-source action, final accounting."""
from __future__ import annotations
import argparse
import concurrent.futures
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import traceback
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from v9_rebuild.orchestrator import artifact_digest, read_sources, run_source, validated_dependency, previous_electroverse_state
from v9_rebuild.failure_diagnostics import process_failure, contract_rows, safe_contract_row
from v9_rebuild.electroverse import validate_state

REPO = "yass3705/tesla-charge-companion-data-lab"
REPO_ID = 1339783323
EVIDENCE = ROOT / "docs/v9-rebuild/evidence/renewal-20261128/g2-global-closure"
PLAN = EVIDENCE / "global-plan.json"
SOURCE_ID = re.compile(r"^[A-Z]{2}:[a-z0-9_]+$")
SHA = re.compile(r"^[0-9a-f]{64}$")
TESTS = {
    "operator_manifest": ["test_v9_orchestrator.py"],
    "delmonicos_watch": ["test_v9_delmonicos_watch.py"],
    "swiss_avia_guest": ["test_v9_swiss_avia_guest.py"],
    "suc_tracker": ["test_v9_suc_tracker.py"],
    "loadmotion_france": ["test_v9_loadmotion_france.py"],
    "france_fixed_core": ["test_v9_france_fixed_core.py"],
    "spain_fixed_core": ["test_v9_spain_fixed_core.py"],
    "uk_open_feeds": ["test_v9_uk_open_feeds.py"],
    "swiss_easy_closeouts": ["test_v9_swiss_easy_closeouts.py"],
    "uk_ubitricity": ["test_v9_uk_ubitricity.py"],
    "isolated_script": ["test_v9_atlante_adapter.py"],
    "uk_connected_kerb_app": ["test_v9_uk_connected_kerb_app.py"],
    "electroverse": ["test_v9_electroverse.py", "test_v9_electroverse_resume.py"],
}
DEPENDENCIES = {
    "GB:connected_kerb_app": ("GB:connected_kerb_operator", "uk_connected_kerb_operator", "input_dependencies/GB_connected_kerb_operator"),
    "FR:electroverse_daily": ("FR:electroverse_full", "electroverse", "input_state"),
}

def now():
    return datetime.now(timezone.utc).isoformat()

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temp.replace(path)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def gh(path, *, binary=False):
    data = subprocess.run(["gh", "api", "repos/" + REPO + "/" + path], check=True,
                          capture_output=True, timeout=180).stdout
    return data if binary else json.loads(data)

def pages(path, key):
    rows = []
    for p in range(1, 101):
        joiner = "&" if "?" in path else "?"
        result = gh(path + joiner + f"per_page=100&page={p}")
        chunk = result[key]
        rows.extend(chunk)
        if len(chunk) < 100:
            if len(rows) != result["total_count"]:
                raise ValueError("metadata_pagination_incomplete")
            return rows
    raise ValueError("metadata_pagination_limit")

def plan():
    p = json.loads(PLAN.read_bytes())
    raw = json.loads((ROOT / "v9_rebuild/sources.json").read_bytes())["sources"]
    registry = {s["id"]: s for s in raw}
    assert len(raw) == len(registry) == p["registered"] == 135
    assert {s["sourceId"] for s in p["sources"]} == set(registry)
    assert len(p["sources"]) == 135
    assert sum(s["github_handoff"] == "unverified" for s in raw) == p["pendingHandoffs"] == 25
    assert all(s["handoff"] == registry[s["sourceId"]]["github_handoff"] for s in p["sources"])
    assert all(SOURCE_ID.fullmatch(s["sourceId"]) for s in p["sources"])
    assert all(s["mode"] in ("live_candidate","diagnose_only","audit_only") for s in p["sources"])
    assert all(s["mode"] != "audit_only" for s in p["sources"] if s["handoff"] == "unverified")
    return p, registry

def safe_path(raw):
    p = PurePosixPath(raw)
    if p.is_absolute() or not p.parts or ".." in p.parts or "\\" in raw:
        raise ValueError("unsafe_artifact_path")
    return p

def receipt(spec):
    if not spec.get("evidence"):
        return None
    return json.loads((ROOT / safe_path(spec["evidence"])).read_bytes())

def check_zip(raw, digest):
    if not SHA.fullmatch(digest) or sha(raw) != digest:
        raise ValueError("artifact_zip_sha_mismatch")
    z = zipfile.ZipFile(io.BytesIO(raw))
    if len(set(z.namelist())) != len(z.namelist()) or z.testzip() is not None:
        raise ValueError("artifact_zip_integrity")
    for item in z.infolist():
        safe_path(item.filename)
        if stat.S_ISLNK(item.external_attr >> 16):
            raise ValueError("artifact_zip_symlink")
    return z

def restore(spec, out):
    """Only restore the exact reviewed receipt, never silently fall back."""
    r = receipt(spec)
    if not r or r.get("technicalValidation") != "PASS" or r.get("sourceId") != spec["id"]:
        raise ValueError("qualified_dependency_receipt_missing")
    run = gh(f"actions/runs/{r['runId']}")
    if (run["head_sha"] != r["runHeadSha"] or run["head_branch"] != r["runBranch"]
            or run["workflow_id"] != r["workflowId"] or run["repository"]["id"] != REPO_ID
            or run["status"] != "completed" or run["conclusion"] != r["runConclusion"]):
        raise ValueError("dependency_run_origin_mismatch")
    jobs = pages(f"actions/runs/{r['runId']}/jobs", "jobs")
    if len([j for j in jobs if j["id"] == r["jobId"] and j["conclusion"] == "success"]) != 1:
        raise ValueError("dependency_job_not_successful")
    arts = pages(f"actions/runs/{r['runId']}/artifacts", "artifacts")
    a = next((a for a in arts if a["id"] == r["artifactId"]), None)
    if not a or a.get("expired"):
        raise ValueError("dependency_artifact_missing_or_expired")
    if a.get("digest") != "sha256:" + r["artifactZipSha256"]:
        raise ValueError("dependency_artifact_digest_mismatch")
    origin = a.get("workflow_run") or {}
    if origin.get("id") != r["runId"] or origin.get("head_sha") != r["runHeadSha"] or origin.get("repository_id") != REPO_ID:
        raise ValueError("dependency_artifact_origin_mismatch")
    raw = gh(f"actions/artifacts/{a['id']}/zip", binary=True)
    if len(raw) != a["size_in_bytes"]:
        raise ValueError("dependency_artifact_size_mismatch")
    with check_zip(raw, r["artifactZipSha256"]) as z:
        manifest = json.loads(z.read("manifest.json"))
        source = spec["id"]
        rows = [s for s in manifest["sources"] if s.get("source") == source and s.get("status") == "ok"]
        if manifest.get("status") != "complete" or len(rows) != 1:
            raise ValueError("dependency_manifest_not_complete")
        row = rows[0]
        if row.get("artifact_set_sha256") != r["artifactSetSha256"] or row.get("files") != r["files"]:
            raise ValueError("dependency_file_manifest_mismatch")
        prefix = "objects/" + source.replace(":","_") + "/" + r["artifactSetSha256"] + "/"
        expected = {"manifest.json"} | {prefix + f["path"] for f in r["files"]}
        if set(z.namelist()) != expected:
            raise ValueError("dependency_zip_entries_mismatch")
        for f in r["files"]:
            b = z.read(prefix + f["path"])
            if len(b) != f["bytes"] or sha(b) != f["sha256"]:
                raise ValueError("dependency_file_digest_mismatch")
        if out.exists():
            raise ValueError("dependency_output_already_exists")
        for name in sorted(expected):
            target = out / safe_path(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(name))
    state = out / prefix
    if artifact_digest(state) != (r["artifactSetSha256"], r["files"]):
        raise ValueError("dependency_set_digest_mismatch")
    if spec["module"] == "electroverse":
        validate_state(state)
    elif spec["module"] == "swisscharge":
        from v9_rebuild.swisscharge import validate_output
        validate_output(state)
    else:
        validated_dependency(out, spec["id"], spec["module"])
    return {"sourceId":spec["id"],"runId":r["runId"],"jobId":r["jobId"],"artifactId":a["id"],
            "zipSha256":r["artifactZipSha256"],"setSha256":r["artifactSetSha256"],"status":"verified_exact_receipt"}

def safe_process(row):
    """Retain structured old diagnostics, not any old arbitrary stdout/stderr."""
    if not isinstance(row, dict):
        return {}
    result = {}
    for key in ("attempt","processExitCode","timeoutSeconds","schemaVersion"):
        if type(row.get(key)) is int:
            result[key] = row[key]
    typ = row.get("exceptionType")
    if isinstance(typ,str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,80}(?:Error|Exception)",typ):
        result["exceptionType"] = typ
    result["httpStatuses"] = [s for s in row.get("httpStatuses",[]) if type(s) is int and 100 <= s <= 599]
    result["frames"] = [{"file":f["file"],"line":f["line"],"function":f["function"]} for f in row.get("frames",[])
        if isinstance(f,dict) and isinstance(f.get("file"),str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}\.(?:py|mjs|js)",f["file"])
        and type(f.get("line")) is int and 0 < f["line"] < 1000000 and isinstance(f.get("function"),str)
        and re.fullmatch(r"[A-Za-z0-9_.<>-]{1,80}",f["function"])]
    result["contractDiagnostics"] = [v for x in row.get("contractDiagnostics",[]) if (v := safe_contract_row(x))]
    result["progress"] = [{k:v for k,v in x.items() if k in {"page","offset","locations","nextOffset","runningLocations","runningEvses"} and (type(v) is int or v is None)} for x in row.get("progress",[]) if isinstance(x,dict)]
    result["rawLogsStored"] = False
    return result

def historical_artifact(a):
    row = {k:a.get(k) for k in ("artifactId","name","bytes","digest","expired","createdAt","expiresAt")}
    if a.get("expired"):
        row["proofStatus"] = "expired"
        return row
    if not re.search(r"failure|diagnostic|checkpoint", str(a.get("name")), re.I):
        row["proofStatus"] = "metadata_only_not_diagnostic"
        return row
    if not isinstance(a.get("digest"),str) or not re.fullmatch(r"sha256:[0-9a-f]{64}",a["digest"]):
        row["proofStatus"] = "digest_missing"
        return row
    # Resource bound for historical ZIP review, never a station/EVSE acceptance threshold.
    if not isinstance(a.get("bytes"),int) or a["bytes"] > 80_000_000:
        row["proofStatus"] = "large_archive_requires_independent_review"
        return row
    try:
        raw = gh(f"actions/artifacts/{a['artifactId']}/zip", binary=True)
        if len(raw) != a["bytes"]:
            raise ValueError("size_mismatch")
        with check_zip(raw,a["digest"].split(":",1)[1]) as z:
            row["proofStatus"] = "zip_sha_crc_verified"
            row["diagnostics"] = []
            for name in z.namelist():
                if name == "manifest.json":
                    doc = json.loads(z.read(name))
                    row["manifestSources"] = [{"source":s.get("source"),"status":s.get("status"),"reason":s.get("reason"),"attempts":s.get("attempts")} for s in doc.get("sources",[]) if isinstance(s,dict) and SOURCE_ID.fullmatch(str(s.get("source",""))) and s.get("status") in {"ok","failed"} and (s.get("reason") is None or re.fullmatch(r"[a-z0-9_]{1,80}",str(s.get("reason"))))]
                elif re.fullmatch(r"failures/[A-Z]{2}_[a-z0-9_]+/attempt-[0-9]+/process\.json",name):
                    row["diagnostics"].append({"path":name,"process":safe_process(json.loads(z.read(name)))})
            if not row.get("diagnostics") and not row.get("manifestSources"):
                row["detailStatus"] = "no_supported_structured_diagnostic_found"
    except Exception as exc:
        row["proofStatus"] = "unavailable_or_invalid"
        row["exceptionType"] = type(exc).__name__
    return row

UNIT_KEYS = {"failures","unresolved","mapErrors","detailErrors","persistentErrors","erreursPersistantes","failedMapTiles","failedTariffGroups","missingEvseIds","unpricedNationalEvseIds","missingTariffIds","unresolvedConnectors","unresolvedLocations","errors"}
UNIT_ID_KEYS = {"physicalReference","evseId","stationId","locationId","operatorLocationId","connectorId","page","offset","shardIndex","pk","httpStatus","statusCode"}
def safe_unit(row):
    if not isinstance(row,dict):
        return {}
    out={}
    for key in UNIT_ID_KEYS:
        value=row.get(key)
        if type(value) is int:
            out[key]=value
        elif key in ("evseId","physicalReference","stationId","locationId","operatorLocationId","connectorId","pk") and isinstance(value,str):
            # Keep public EVSE identifiers or numeric references; UUID/location
            # IDs only when structurally recognizable. Never arbitrary strings.
            if re.fullmatch(r"[A-Z]{2}\*[A-Z0-9]{2,5}\*[A-Za-z0-9*_.-]{1,60}|[0-9]{1,24}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}",value):
                out[key]=value
    for key in ("stage","reason","status"):
        value=row.get(key)
        if isinstance(value,str) and value in {"map","detail","simulate","price","http_error","no_tariff","not_found","noTariff","no_unique_exact_qr_and_geo_match","detail_location_mismatch","no_physical_reference","failed","partial","timeout","unchanged","source_context_changed_review_required"}:
            out[key]=value
    return out

def report_units(doc):
    records=[]
    # Inspect explicit diagnostic lists in known JSON reports only, not raw
    # HTTP payloads. Preserve list positions even when no public ID survives.
    def walk(node, path, depth):
        if depth>8 or not isinstance(node,dict):
            return
        for key,value in node.items():
            if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9_]{1,80}",key):
                continue
            label=path+[key]
            if key in UNIT_KEYS:
                if isinstance(value,list):
                    records.append({"field":".".join(label),"count":len(value),"units":[{"index":i,**safe_unit(v)} for i,v in enumerate(value)],"classification":"requires_incident_or_scope_review"})
                elif type(value) is int:
                    records.append({"field":".".join(label),"count":value,"classification":"counter_only"})
            elif isinstance(value,dict):
                walk(value,label,depth+1)
    walk(doc,[],0)
    return records

def review_receipt_artifact(spec,r):
    result={"sourceId":spec["id"],"evidencePath":spec.get("evidence"),"status":"unknown"}
    if not r or not isinstance(r.get("artifactId"),int):
        result["status"]="receipt_artifact_reference_missing"
        return result
    result.update({"artifactId":r["artifactId"],"runId":r.get("runId"),"zipSha256":r.get("artifactZipSha256")})
    digest=r.get("artifactZipSha256")
    if not isinstance(digest,str) or not SHA.fullmatch(digest):
        result["status"]="receipt_digest_missing"
        return result
    try:
        a=gh(f"actions/artifacts/{r['artifactId']}")
        if a.get("expired"):
            result["status"]="expired"
            return result
        if a.get("digest")!="sha256:"+digest or (a.get("workflow_run") or {}).get("id")!=r.get("runId"):
            result["status"]="metadata_mismatch"
            return result
        if a.get("size_in_bytes",0)>80_000_000:
            result["status"]="large_archive_review_pending"
            return result
        raw=gh(f"actions/artifacts/{r['artifactId']}/zip",binary=True)
        if len(raw)!=a["size_in_bytes"]:
            raise ValueError("zip_size_mismatch")
        reports=[]
        with check_zip(raw,digest) as z:
            for name in z.namelist():
                lower=name.lower()
                if not re.search(r"(?:report|diagnostic|failure|unresolved|finalization|progress|swisscharge-tariffs|collection-latest)",lower) or not lower.endswith((".json",".json.gz")):
                    continue
                info=z.getinfo(name)
                if info.file_size>50_000_000:
                    reports.append({"path":name,"status":"large_report_review_pending"})
                    continue
                try:
                    data=z.read(name)
                    if lower.endswith(".gz"):
                        data=gzip.decompress(data)
                    doc=json.loads(data)
                    reports.append({"path":name,"sha256":sha(z.read(name)),"status":"reviewed_structured_fields","diagnostics":report_units(doc)})
                except (OSError,ValueError,TypeError):
                    reports.append({"path":name,"status":"not_parseable"})
        result["status"]="zip_sha_crc_verified_reports_reviewed"
        result["reports"]=reports
    except Exception as exc:
        result["status"]="unavailable_or_invalid"
        result["exceptionType"]=type(exc).__name__
    return result

def metadata_for_run(r, cached_jobs, cached_arts):
    rid = r["runId"]
    out = {"runId":rid,"branch":r["branch"],"headSha":r["headSha"],"conclusion":r["conclusion"]}
    try:
        # Cached failed-job indexes are complete for their snapshots; refresh active lot and
        # inspect successful runs too, so partial internal outcomes cannot disappear.
        if rid in cached_jobs and rid != 46177503762:
            out["jobs"] = cached_jobs[rid]["jobs"]
        else:
            out["jobs"] = [{"jobId":j["id"],"name":j["name"],"status":j["status"],"conclusion":j["conclusion"],"startedAt":j.get("started_at"),"completedAt":j.get("completed_at"),"steps":[{"number":s["number"],"name":s["name"],"conclusion":s["conclusion"],"status":s["status"]} for s in j.get("steps",[])]} for j in pages(f"actions/runs/{rid}/jobs","jobs")]
        if rid in cached_arts and rid != 46177503762:
            arts = cached_arts[rid]["artifacts"]
        else:
            arts = [{"artifactId":a["id"],"name":a["name"],"bytes":a["size_in_bytes"],"digest":a.get("digest"),"expired":a["expired"],"createdAt":a["created_at"],"expiresAt":a["expires_at"]} for a in pages(f"actions/runs/{rid}/artifacts","artifacts")]
        out["artifacts"] = [historical_artifact(a) for a in arts]
        out["metadataStatus"] = "reviewed"
    except Exception as exc:
        out["metadataStatus"] = "incomplete"
        out["exceptionType"] = type(exc).__name__
    return out

def audit(out, *, get_run=metadata_for_run):
    p, registry = plan()
    index = json.loads((EVIDENCE / "run-index-draft.json").read_bytes())["runs"]
    cache_jobs, cache_arts = {}, {}
    for path in EVIDENCE.glob("job-index-*.json"):
        cache_jobs.update({r["runId"]:r for r in json.loads(path.read_bytes())["records"] if "jobs" in r})
    for path in EVIDENCE.glob("artifact-index-*.json"):
        cache_arts.update({r["runId"]:r for r in json.loads(path.read_bytes())["records"] if "artifacts" in r})
    # Existing immutable 219-run snapshot is the historical horizon; refresh the
    # actual final lot 5 and retain gaps if an API request or artifact expired.
    for r in index:
        if r["runId"] == 46177503762:
            r["status"],r["conclusion"] = "completed","failure"
    out.mkdir(parents=True,exist_ok=True)
    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for record in pool.map(lambda r:get_run(r,cache_jobs,cache_arts),index):
            rows.append(record)
            write(out/"history"/f"{record['runId']}.json",record)
    source_rows = []
    for entry in p["sources"]:
        source = entry["sourceId"]
        spec = registry[source]
        try:
            r = receipt(spec)
            receipt_status = "available" if r else "absent"
        except (OSError, ValueError, TypeError, KeyError):
            r = None
            receipt_status = "unavailable_or_invalid"
        incidents = list(entry["incidents"])
        known = {(i["runId"],i["jobId"]) for i in incidents}
        for h in rows:
            for j in h.get("jobs",[]):
                if source in (re.findall(r"\b[A-Z]{2}:[a-z0-9_]+", j["name"])) and j["conclusion"] in ("failure","cancelled","timed_out") and (h["runId"],j["jobId"]) not in known:
                    incidents.append({"runId":h["runId"],"jobId":j["jobId"],"conclusion":j["conclusion"],"failedSteps":[s["name"] for s in j.get("steps",[]) if s["conclusion"]=="failure"]})
                    known.add((h["runId"],j["jobId"]))
        for inc in incidents:
            h = next((h for h in rows if h["runId"] == inc["runId"]),{})
            matching = [a for a in h.get("artifacts",[]) if any(s.get("source")==source for s in a.get("manifestSources",[])) or any("/"+source.replace(":","_")+"/" in d["path"] for d in a.get("diagnostics",[]))]
            inc["evidenceArtifacts"] = [{"artifactId":a["artifactId"],"digest":a["digest"],"proofStatus":a["proofStatus"]} for a in matching]
            # Do not infer a resolved incident from a later PASS.
            inc["incidentStatus"] = "needs_evidence_reconciliation"
        scope = {}
        if r:
            for key in ("scopeCounts","counts"):
                if isinstance(r.get(key),dict):
                    scope.update({k:v for k,v in r[key].items() if re.fullmatch(r"[A-Za-z0-9_]{1,80}",k) and type(v) in (int,float,bool)})
        item = {"sourceId":source,"module":spec["module"],"handoffBefore":entry["handoff"],"plannedMode":entry["mode"],"planReason":entry["reason"],"historicalIncidents":incidents,"evidencePath":spec.get("evidence"),"receipt":{"runId":r.get("runId"),"jobId":r.get("jobId"),"artifactId":r.get("artifactId"),"zipSha256":r.get("artifactZipSha256"),"scopeCounts":scope,"technicalValidation":r.get("technicalValidation")} if r else None,"status":"diagnostic_inventory_only" if entry["mode"]!="live_candidate" else "awaiting_source_gate","resolutionClaim":False,"receiptStatus":receipt_status}
        source_rows.append(item)
    # Review every registered receipt's available ZIP, with a resource guard
    # that yields an explicit unresolved status rather than a silent omission.
    def review_item(item):
        spec=registry[item["sourceId"]]
        try:
            r=receipt(spec)
        except (OSError,ValueError,TypeError,KeyError):
            r=None
        return review_receipt_artifact(spec,r)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for item,proof in zip(source_rows,pool.map(review_item,source_rows)):
            item["receiptArtifactReview"]={"status":proof["status"],"path":"receipts/"+item["sourceId"].replace(":","_")+".json"}
            write(out/"receipts"/(item["sourceId"].replace(":","_")+".json"),proof)
    # Exact Swisscharge unresolved units from the reviewed successful artifact.
    try:
        folder = out.parent/"swisscharge-reviewed-restore"
        r = registry["CH:swisscharge_full"]
        proof = restore(r,folder)
        state = folder/"objects/CH_swisscharge_full"/proof["setSha256"]
        data = json.loads((state/"data/swisscharge/swisscharge-tariffs.json").read_bytes())
        units = []
        for cls, values in data.get("unresolvedByClass",{}).items():
            if cls not in {"notFound","noTariff","other4xx","serverError","transport","other"}:
                continue
            for v in values:
                key = str(v.get("physicalReference",""))
                units.append({"physicalReference":key if re.fullmatch(r"[A-Za-z0-9*_.-]{1,80}",key) else None,"classification":cls,"httpStatus":v.get("httpStatus") if type(v.get("httpStatus")) is int else None,"status":"source_gap" if cls in {"notFound","noTariff"} else "technical_incident_unresolved"})
        write(out/"swisscharge-unresolved.json",{"receipt":proof,"units":units,"semanticScopePending":True,"supplierRequests":0})
        shutil.rmtree(folder)
    except Exception as exc:
        write(out/"swisscharge-unresolved.json",{"status":"proof_unavailable","exceptionType":type(exc).__name__,"supplierRequests":0})
    write(out/"inventory.json",{"schemaVersion":1,"registered":135,"pendingHandoffs":25,"sourceRows":source_rows,"unassignedHistoricalIncidents":p["unassignedIncidents"],"historicalRuns":len(rows),"metadataIncompleteRuns":[r["runId"] for r in rows if r.get("metadataStatus")!="reviewed"],"limitations":["Historic artifacts may have expired; metadata-only records and source receipts are not proof of unit-level resolution.","Every registered receipt is individually reviewed when available within the archive resource guard; unsupported, expired or oversized ZIPs and unknown report schemas remain explicit gaps. Residual incident closure requires independent reconciliation.","No new supplier requests in audit."]})
    matrix = [{"source":s["sourceId"],"slug":s["sourceId"].replace(":","_")} for s in p["sources"] if s["mode"]=="live_candidate"]
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
            f.write("matrix="+json.dumps({"include":matrix},separators=(",",":"))+"\n")
    print(json.dumps({"registered":135,"pending":25,"historicalRuns":len(rows),"liveCandidates":len(matrix),"metadataIncomplete":sum(r.get("metadataStatus")!="reviewed" for r in rows)}))

def active_overlap(source):
    # A running known REVE-only or FX-only job is not a conflict for a different
    # source. Unknown jobs, matrix not expanded yet, or same-provider work block.
    for status in ("in_progress","queued","waiting"):
        r=gh("actions/runs?branch=main&status="+status+"&per_page=100")
        for run in r.get("workflow_runs",[]):
            if run.get("name") == "V9 REVE bounded stream" and not source.startswith("ES:reve"):
                continue
            jobs = pages(f"actions/runs/{run['id']}/jobs","jobs")
            active=[j for j in jobs if j.get("status") in ("in_progress","queued","waiting")]
            if not active:
                return True
            for j in active:
                name=j["name"]
                found=re.findall(r"\b[A-Z]{2}:[a-z0-9_]+",name)
                if not found and name not in ("reve","fx","import","import / import"):
                    return True
                if source in found or ("reve" in name.lower() and source.startswith("ES:reve")):
                    return True
    return False

def run_candidate(source, out, results):
    p, registry=plan()
    entry=next(s for s in p["sources"] if s["sourceId"]==source)
    if entry["mode"]!="live_candidate":
        raise ValueError("source_not_authorized_for_live")
    out.mkdir(parents=True,exist_ok=True)
    results.mkdir(parents=True,exist_ok=True)
    spec=next(s for s in read_sources() if s["id"]==source)
    start=now()
    record={"sourceId":source,"mode":entry["mode"],"reason":entry["reason"],"startedAt":start,
            "runId":os.environ.get("GITHUB_RUN_ID"),"runAttempt":os.environ.get("GITHUB_RUN_ATTEMPT"),"job":os.environ.get("GITHUB_JOB"),"headSha":os.environ.get("GITHUB_SHA"),"attempts":0,"lastGoodEvidence":entry.get("evidence"),"priorIncidents":entry["incidents"],"publication":False,"status":"blocked"}
    events=results/"typed-events.jsonl"
    stage="source_tests"
    try:
        # A failing fixture suite blocks only its own source. Never output raw test logs.
        test_env=dict(os.environ)
        for key in {"GH_TOKEN","GITHUB_TOKEN","TCC_G2_DIAGNOSTIC_PATH"} | {n for s in registry.values() for n in s["secret_names"]}:
            test_env.pop(key,None)
        for test in TESTS[spec["module"]]:
            test_run=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",test],cwd=ROOT,env=test_env,capture_output=True,text=True,timeout=900)
            record.setdefault("tests",[]).append({"suite":test,"exitCode":test_run.returncode})
            if test_run.returncode:
                record["blockReason"]="source_offline_tests_failed"
                write(results/"test-process.json",safe_process(process_failure(test_run)))
                return
        stage="dependency_guard"
        if active_overlap(source):
            record["blockReason"]="concurrent_main_run_no_provider_overlap_proof"
            return
        if spec.get("renewal_block"):
            record["blockReason"]="documented_provider_block"
            return
        if source in DEPENDENCIES:
            dep,module,target=DEPENDENCIES[source]
            record["dependency"]=restore(registry[dep],out/target)
        missing=[name for name in spec["secret_names"] if not os.environ.get(name)]
        if missing:
            record["blockReason"]="missing_required_secret"
            record["missingSecretNames"]=missing
            return
        # Never pass the GitHub token to supplier processes.
        os.environ.pop("GH_TOKEN",None)
        os.environ.pop("GITHUB_TOKEN",None)
        os.environ["TCC_G2_DIAGNOSTIC_PATH"]=str(events)
        stage="collection"
        record["attempts"]=1
        # Preserve historical child budgets. Only Load Motion and UK/CK chains
        # need a longer outer process budget than the old generic 2400 seconds.
        timeout={"FR:loadmotion":12600,"UK:validated_open_feeds":3300,"GB:connected_kerb_app":3900,"CH:avia_guest":3400,"CH:easy_closeouts":3600}.get(source,2400)
        record["timeoutSeconds"]=timeout
        item=run_source(spec,out,attempts=1,timeout_s=timeout)
        manifest={"schema_version":1,"created_at":now(),"status":"complete" if item["status"]=="ok" else "partial_failure","sources":[item]}
        write(out/"manifest.json",manifest)
        record["collectorStatus"]=item["status"]
        record["collectorReason"]=item.get("reason")
        record["status"]="candidate_success_pending_independent_artifact_review" if item["status"]=="ok" else "collection_failed"
        if item["status"]=="ok":
            record["artifactSetSha256"]=item["artifact_set_sha256"]
            record["fileCount"]=len(item["files"])
        else:
            for path in (out/"failures").rglob("process.json") if (out/"failures").exists() else []:
                write(results/"process.json",safe_process(json.loads(path.read_bytes())))
            # Retain only a validated Electroverse checkpoint, never raw failed data.
            cp=out/"checkpoints"/source.replace(":","_")
            if source=="FR:electroverse_daily" and cp.is_dir():
                try:
                    validate_state(cp,require_complete=False)
                    record["checkpoint"]={"status":"validated_partial","setSha256":artifact_digest(cp)[0]}
                    shutil.copytree(cp,results.parent/"checkpoint")
                except Exception:
                    record["checkpoint"]={"status":"invalid_not_uploaded"}
    except Exception as exc:
        record["status"]="blocked" if stage!="collection" else "collection_failed"
        record["blockReason"]="dependency_or_preflight_exception" if stage!="collection" else "collector_exception"
        record["exceptionType"]=type(exc).__name__
        # Convert only controlled traceback coordinates; arbitrary messages never persist.
        write(results/"exception.json",safe_process(process_failure(subprocess.CompletedProcess([],1,"",traceback.format_exc()))))
    finally:
        record["finishedAt"]=now()
        record["phase"]=stage
        if events.exists():
            record["typedEventCount"]=len(contract_rows(events.read_text(encoding="utf-8")))
        write(results/"result.json",record)
        print(json.dumps({"source":source,"status":record["status"],"reason":record.get("blockReason") or record.get("collectorReason")}))
        os.environ.pop("TCC_G2_DIAGNOSTIC_PATH",None)

def summarize(inventory, results, out):
    p, registry=plan()
    inv = json.loads(inventory.read_bytes()) if inventory.is_file() else {}
    by_source={s["sourceId"]:s for s in inv.get("sourceRows",[])}
    rows=[]
    for entry in p["sources"]:
        source=entry["sourceId"]; slug=source.replace(":","_")
        files=list(results.glob(f"tcc-v9-g2-global-result-{slug}/result.json"))
        row=by_source.get(source,{"sourceId":source,"handoffBefore":entry["handoff"],"historicalIncidents":entry["incidents"],"planReason":entry["reason"]})
        if len(files)==1:
            action=json.loads(files[0].read_bytes())
            if action.get("sourceId")!=source:
                raise ValueError("result_identity_mismatch")
            row["actionResult"]=action
            row["status"]=action["status"]
        elif entry["mode"]=="live_candidate":
            row["status"]="source_job_not_executed_or_result_unavailable"
        elif not inv:
            row["status"]="preflight_inventory_unavailable"
        else:
            row["status"]="diagnostic_only_unresolved" if entry["mode"]=="diagnose_only" else "receipt_inventory_only"
        rows.append(row)
    summary={"schemaVersion":1,"registered":135,"pendingBefore":25,"sourceRows":rows,"unassignedHistoricalIncidents":p["unassignedIncidents"],"historicalMetadataIncomplete":inv.get("metadataIncompleteRuns"),"status":"partial_pending_independent_review","newVerifiedHandoffs":0,"publication":False}
    write(out,summary)
    print(json.dumps({"registered":135,"pendingBefore":25,"statusCounts":{s:sum(r["status"]==s for r in rows) for s in sorted({r["status"] for r in rows})},"newVerifiedHandoffs":0}))

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="action",required=True)
    a=sub.add_parser("audit");a.add_argument("--out",type=Path,required=True)
    r=sub.add_parser("collect");r.add_argument("--source",required=True);r.add_argument("--out",type=Path,required=True);r.add_argument("--results",type=Path,required=True)
    s=sub.add_parser("summary");s.add_argument("--inventory",type=Path,required=True);s.add_argument("--results",type=Path,required=True);s.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if args.action=="audit": audit(args.out)
    elif args.action=="collect": run_candidate(args.source,args.out,args.results)
    else: summarize(args.inventory,args.results,args.out)

if __name__=="__main__":
    main()

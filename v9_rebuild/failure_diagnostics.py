"""Public-safe process diagnostics: keep structure, never arbitrary log text."""
from __future__ import annotations
import json
import os
import time
import re
from pathlib import PurePath

PROGRESS_FIELDS = {'page', 'offset', 'locations', 'nextOffset', 'runningLocations', 'runningEvses'}

# Only exact, reviewed codes and typed fields may pass through nested errors.
# No source text, arbitrary exception message, URL, account or credential.
CONTRACT_FIELDS = {
    "manifest_rule": ("sourceIndex", "ruleIndex", "ruleKind", "matched"),
    "manifest_source_failure": ("sourceIndex", "reasonKind", "httpStatus"),
    "shell_sample_failure": ("stationIndex", "reasonKind", "httpStatus"),
    "shell_contract_rule": ("ruleIndex", "matched"),
    "shell_review_price": ("observedPriceMicros", "archivedPriceMicros", "sampleCount"),
    "suc_response": ("httpStatus", "responseBytes", "declaredType", "bodyClass"),
    "suc_contract_rule": ("ruleIndex", "matched"),
    "bump_request_failure": ("sourceIndex", "phase", "tileKey", "httpStatus", "reasonKind"),
    "waat_request_failure": ("stationIndex", "unitIndex", "phase", "httpStatus", "reasonKind"),
    "manifest_http": ("sourceIndex", "httpStatus", "retryPass", "phase", "delaySeconds"),
    "loadmotion_phase": ("tenant", "phase", "elapsedSeconds", "exitCode"),
    "fixed_core_status": ("sourceIndex", "operator", "status"),
    "fixed_core_failure": ("sourceIndex", "operator", "reasonKind", "httpStatus"),
    "fixed_core_report_unavailable": (),
    "connected_kerb_guest_failure": ("stationIndex", "reasonKind", "httpStatus"),
    "ubitricity_identity_failure": ("stationIndex", "evseIndex", "connectorIndex", "previousStationIndex", "previousEvseIndex", "previousConnectorIndex", "reasonKind", "publicEvseId"),
    "fixed_core_schema": ("expected", "observed"),
    "fixed_core_seed_changed": ("sourceIndex",),
    "fixed_core_history_created": (),
    "uk_open_feed_failure": ("sourceIndex", "httpStatus"),
    "soc_detail_failure": ("stationIndex", "unitIndex", "httpStatus"),
    "collector_timeout": ("elapsedSeconds",),
    "delmonicos_seed_changed": (),
    "delmonicos_country": (),
    "delmonicos_sources_schema": (),
    "delmonicos_sources_count": ("expected", "observed"),
    "delmonicos_source_keys": (),
    "delmonicos_source_status": ("sourceIndex", "status"),
    "delmonicos_last_result": ("status",),
    "delmonicos_tariff_mismatch": ("stationIndex",),
    "delmonicos_resolved_count": ("expected", "observed"),
    "avia_missing_credential": (),
    "avia_unit_failure": ("stage", "unitIndex", "httpStatus", "priceReason", "observed", "evseId", "stationUuid", "bbox", "locationStatus"),
    "avia_recovery": ("retryPass", "previousFailures", "remainingFailures", "stationUuid"),
    "avia_summary": ("mapLocations", "pricedConnectors", "uniquePricedEvses", "failures", "mapErrors"),
}
STATUS_VALUES = {"unchanged", "baseline_established", "source_context_changed_review_required", "fetch_failed_keep_last_valid", "validated", "unknown", "changed", "failed_keep_last_valid"}
NUMERIC_FIELDS = {"sourceIndex", "stationIndex", "unitIndex", "expected", "observed", "retryPass", "previousFailures", "remainingFailures", "mapLocations", "pricedConnectors", "uniquePricedEvses", "failures", "mapErrors", "ruleIndex", "elapsedSeconds", "exitCode", "delaySeconds", "evseIndex", "connectorIndex", "previousStationIndex", "previousEvseIndex", "previousConnectorIndex", "observedPriceMicros", "archivedPriceMicros", "sampleCount", "responseBytes"}
DIAG_PREFIX = "TCC_CONTRACT_DIAGNOSTIC "

def safe_contract_row(row):
    if not isinstance(row, dict):
        return None
    code = row.get("code")
    if not isinstance(code, str) or code not in CONTRACT_FIELDS:
        return None
    out = {"code": code}
    for key in CONTRACT_FIELDS[code]:
        value = row.get(key)
        if key in NUMERIC_FIELDS and type(value) is int and 0 <= value <= 1000000000:
            out[key] = value
        elif key == "httpStatus" and type(value) is int and 100 <= value <= 599:
            out[key] = value
        elif key in ("declaredType", "bodyClass") and isinstance(value, str) and value in {"json", "html", "text", "gzip", "empty", "other", "unknown", "not_read"}:
            out[key] = value
        elif key == "matched" and type(value) is bool:
            out[key] = value
        elif key == "tenant" and value in ("yes55", "loadstations", "reveo", "mobisdec", "compile"):
            out[key] = value
        elif key == "phase" and value in ("started", "finished", "failed", "timeout", "retry", "response", "map", "tariff", "detail", "children"):
            out[key] = value
        elif key == "ruleKind" and value in ("phrase", "any", "number", "regex"):
            out[key] = value
        elif key == "status" and isinstance(value, str) and value in STATUS_VALUES:
            out[key] = value
        elif key == "operator" and isinstance(value, str) and value in {"Lidl France", "STATIONS-E", "eborn", "Repsol", "Eranovum", "Wenea", "Zunder", "ACCIONA"}:
            out[key] = value
        elif key == "reasonKind" and isinstance(value, str) and value in {
            "http_error", "missing_or_ambiguous_value", "value_out_of_range", "section_missing", "unknown",
            "collection_budget_reached", "app_http_error", "app_response_invalid", "app_retry_limit",
            "invalid_location_search_response", "guest_record_no_scope",
            "non_public_location", "unknown_timezone", "missing_evse_id", "missing_connector_id",
            "duplicate_within_location", "duplicate_across_locations",
            "validation_failed", "transport_or_parse_error", "rendered_price_missing",
            "render_failed", "graphql_error", "request_failed"}:
            out[key] = value
        elif key == "tileKey" and isinstance(value, str) and re.fullmatch(r"-?\d{1,3}:-?\d{1,3}", value):
            out[key] = value
        elif key == "publicEvseId" and isinstance(value, str) and re.fullmatch(r"GB\*UBI\*[A-Za-z0-9*_-]{1,60}", value):
            out[key] = value
        elif key == "stage" and isinstance(value, str) and value in {"map", "detail", "simulate", "price"}:
            out[key] = value
        elif key == "priceReason" and isinstance(value, str) and value in {"unexpected_simulated_location_count", "missing_price_per_kwh"}:
            out[key] = value
        elif key == "locationStatus" and isinstance(value, str) and value in {"AVAILABLE", "NOT_AVAILABLE"}:
            out[key] = value
        elif key == "evseId" and isinstance(value, str) and re.fullmatch(r"CH\*AVI\*[A-Za-z0-9*_-]{1,60}", value):
            out[key] = value
        elif key == "stationUuid" and isinstance(value, str) and re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", value):
            out[key] = value
        elif key == "bbox" and isinstance(value, list) and len(value) == 4 and all(type(v) in (float, int) and -180 <= v <= 180 for v in value):
            out[key] = value
    return out

def contract_line(code, **fields):
    row = safe_contract_row({"code": code, **fields})
    if row is None:
        raise ValueError("Unregistered diagnostic code")
    return DIAG_PREFIX + json.dumps(row, sort_keys=True, separators=(",", ":"))

def emit_contract(code, **fields):
    """Persist only typed progress, outside the immutable output set."""
    line = contract_line(code, **fields)
    destination = os.environ.get("TCC_G2_DIAGNOSTIC_PATH")
    if destination:
        with open(destination, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    return line

def contract_rows(stderr):
    rows = []
    for line in stderr.splitlines():
        # A first marker can be preceded by an exception class/message;
        # nested helper emits each marker on a distinct subsequent line.
        if not line.startswith(DIAG_PREFIX):
            continue
        try:
            row = safe_contract_row(json.loads(line[len(DIAG_PREFIX):]))
        except (ValueError, TypeError):
            continue
        if row is not None:
            rows.append(row)
    return rows

def observed_http_statuses(text):
    # Numeric statuses only, from known urllib/curl diagnostic patterns.
    return [int(x) for x in re.findall(r"HTTP Error ([1-5][0-9]{2})(?=[:\s]|$)|curl: \(22\) The requested URL returned error: ([1-5][0-9]{2})(?=[:\s]|$)", str(text)) for x in x if x]

def record_fixed_core_report(report, expected):
    """Emit only reviewed fields; never export the raw provider error."""
    rows = report.get("results") if isinstance(report, dict) else None
    if isinstance(rows, list):
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            status = row.get("status")
            fields = {"sourceIndex": index, "operator": row.get("operator")}
            emit_contract("fixed_core_status", **fields,
                          status=status if isinstance(status, str) and status in STATUS_VALUES else "unknown")
            if status == "failed_keep_last_valid":
                error = row.get("error")
                error = error if isinstance(error, str) else ""
                statuses = observed_http_statuses(error)
                reason = ("http_error" if statuses else
                          "missing_or_ambiguous_value" if ": expected one value, got " in error else
                          "value_out_of_range" if error.startswith("value out of range:") else
                          "section_missing" if error.startswith("section not found:") else "unknown")
                emit_contract("fixed_core_failure", **fields, reasonKind=reason,
                              httpStatus=statuses[0] if statuses else None)
    emit_contract("fixed_core_schema", expected=expected, observed=len(rows) if isinstance(rows, list) else None)
    return rows


def record_failed_fixed_core_report(path, expected):
    """The historical script can exit 2 after writing its report."""
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        emit_contract("fixed_core_report_unavailable")
        return
    record_fixed_core_report(report, expected)


def process_failure(completed) -> dict:
    stderr = str(getattr(completed, 'stderr', None) or '')
    stdout = str(getattr(completed, 'stdout', None) or '')
    exceptions = re.findall(r'^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception)):', stderr, re.M)
    statuses = observed_http_statuses(stderr)
    frames = [{'file': PurePath(path).name, 'line': int(line), 'function': function}
              for path, line, function in re.findall(
                  r'File "([^"\n]+\.py)", line ([0-9]+), in ([A-Za-z_][A-Za-z0-9_]*|<module>)', stderr)]
    progress = []
    for line in stdout.splitlines():
        try:
            row = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(row, dict) or not isinstance(row.get('offset'), int):
            continue
        safe = {k: v for k, v in row.items() if k in PROGRESS_FIELDS
                and (v is None or isinstance(v, int) and not isinstance(v, bool))}
        progress.append(safe)
    return {'schemaVersion': 1, 'processExitCode': completed.returncode,
            'exceptionType': exceptions[-1] if exceptions else None,
            'httpStatuses': statuses, 'frames': frames[-12:], 'progress': progress,
            'rawLogsStored': False, 'contractDiagnostics': contract_rows(stderr)}


def historical_failure(label, completed, *, source_file=None):
    """Carry numeric HTTP evidence and optional bounded source-frame coordinates."""
    diagnostic = process_failure(completed)
    statuses = sorted(set(diagnostic["httpStatuses"]))
    suffix = " ".join(f"HTTP Error {code}:" for code in statuses)
    message = f"{label} (exit {completed.returncode}) {suffix}".rstrip()
    # Only the caller's known script filename, numeric line and restricted
    # function identifier cross this boundary, never the source error text.
    if source_file and re.fullmatch(r"[a-z0-9_]{1,80}\.py", source_file):
        for frame in diagnostic["frames"]:
            if (frame["file"] == source_file
                    and 0 < frame["line"] < 1000000
                    and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,80}|<module>", frame["function"])):
                message += '\n  File "scripts/{}", line {}, in {}'.format(
                    source_file, frame["line"], frame["function"])
    for row in diagnostic['contractDiagnostics']:
        message += '\n' + contract_line(row['code'], **{k: v for k, v in row.items() if k != 'code'})
    return RuntimeError(message)

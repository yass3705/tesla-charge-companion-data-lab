#!/usr/bin/env python3
"""Validate an operator against official HTML sources and emit a normalized JSON marker.

This runner is intentionally conservative: manifests contain the validated tariff model,
while the runner verifies that the official pages still expose the expected evidence.
If evidence disappears or changes, the run fails instead of silently publishing stale data.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import subprocess
import time
import unicodedata
import urllib.error
import urllib.request
from v9_rebuild.failure_diagnostics import emit_contract
from datetime import datetime, timezone
from pathlib import Path

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140 Safari/537.36"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().replace("’", "'").replace("–", "-").replace("—", "-")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def html_text(raw: str) -> str:
    s = re.sub(r"<script\b[^>]*>.*?</script>", " ", raw, flags=re.I | re.S)
    s = re.sub(r"<style\b[^>]*>.*?</style>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


SIGEIF_GUIDE = "https://www.sigeif.fr/sites/default/files/2025-10/GUIDE%20D%27UTILISATION%20IRVE%202025%20OCTOBRE_0.pdf"


def reviewed_pdf_text(raw: bytes) -> str:
    """Parse only the reviewed owner guide's tariff page, without shell or files."""
    if not raw.startswith(b"%PDF-") or len(raw) > 20_000_000:
        raise ValueError("Invalid reviewed PDF envelope")
    result = subprocess.run(["pdftotext", "-f", "2", "-l", "2", "-layout", "-", "-"],
                            input=raw, capture_output=True, timeout=30, check=False)
    if result.returncode or not result.stdout or len(result.stdout) > 500_000:
        raise ValueError("Reviewed PDF text extraction failed")
    return result.stdout.decode("utf-8", errors="strict")


def fetch(url: str, attempts: int = 3, source_index: int = 0) -> tuple[int, str, str]:
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept": "application/pdf" if url == SIGEIF_GUIDE else "text/html,application/xhtml+xml,*/*;q=0.8",
                "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.6",
                "Cache-Control": "no-cache",
            })
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read(20_000_001) if url == SIGEIF_GUIDE else resp.read()
                if url == SIGEIF_GUIDE:
                    text = reviewed_pdf_text(raw)
                else:
                    charset = resp.headers.get_content_charset() or "utf-8"
                    text = html_text(raw.decode(charset, errors="replace"))
                status = int(getattr(resp, "status", 200))
                emit_contract("manifest_http", sourceIndex=source_index, httpStatus=status, retryPass=attempt, phase="response")
                return status, text, hashlib.sha256(raw).hexdigest()
        except Exception as exc:  # noqa: BLE001 - surfaced after bounded retries
            last = exc
            emit_contract("manifest_http", sourceIndex=source_index, httpStatus=getattr(exc, "code", None), retryPass=attempt, phase="retry" if attempt < attempts else "failed", delaySeconds=attempt * 2 if attempt < attempts else 0)
            if attempt < attempts:
                time.sleep(attempt * 2)
    raise RuntimeError(f"Unable to fetch {url} after {attempts} attempts: {last}")


def numeric_tokens(text: str) -> list[float]:
    vals: list[float] = []
    for m in re.finditer(r"(?<!\d)(\d+(?:[,.]\d+)?)(?!\d)", norm(text)):
        try:
            vals.append(float(m.group(1).replace(",", ".")))
        except ValueError:
            pass
    return vals


def has_number(text: str, value: float, tol: float = 0.0005) -> bool:
    return any(abs(x - value) <= tol for x in numeric_tokens(text))


def validate_source(source: dict, text: str, source_index: int = 0) -> None:
    n = norm(text)
    checks = [
        ("phrase", [norm(str(phrase)) in n for phrase in source.get("requiredPhrases", [])]),
        ("any", [any(norm(str(x)) in n for x in group) for group in source.get("requiredAny", [])]),
        ("number", [has_number(text, float(value)) for value in source.get("requiredNumbers", [])]),
        ("regex", [bool(re.search(pattern, n, flags=re.I)) for pattern in source.get("requiredRegex", [])]),
    ]
    failed = []
    for kind, results in checks:
        for index, matched in enumerate(results):
            line = emit_contract("manifest_rule", sourceIndex=source_index, ruleKind=kind, ruleIndex=index, matched=matched)
            if not matched:
                failed.append(line)
    if failed:
        raise RuntimeError("Historical manifest evidence rejected\n" + "\n".join(failed))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    manifest_path = Path("config/operator_manifests") / f"{args.operator}.json"
    if not manifest_path.exists():
        raise RuntimeError(f"Unknown operator manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("key") != args.operator:
        raise RuntimeError("Manifest key does not match requested operator")

    evidence = []
    failures = []
    for source_index, source in enumerate(manifest.get("sources", [])):
        try:
            status, text, sha = fetch(source["url"], source_index=source_index)
        except Exception as exc:
            failures.append(emit_contract("manifest_source_failure", sourceIndex=source_index,
                                          reasonKind="transport_or_parse_error", httpStatus=getattr(exc, "code", None)))
            continue
        if status != 200:
            failures.append(emit_contract("manifest_source_failure", sourceIndex=source_index,
                                          reasonKind="http_error", httpStatus=status))
            continue
        try:
            validate_source(source, text, source_index)
        except RuntimeError:
            failures.append(emit_contract("manifest_source_failure", sourceIndex=source_index,
                                          reasonKind="validation_failed", httpStatus=status))
            continue
        evidence.append({
            "key": source["key"],
            "url": source["url"],
            "httpStatus": status,
            "rawSha256": sha,
        })

    if failures:
        # Collect evidence from every independent archived document, but never
        # emit a candidate when one required source or semantic rule fails.
        raise RuntimeError("Historical manifest evidence rejected\n" + "\n".join(failures))

    facts = manifest["facts"]
    fingerprint = hashlib.sha256(
        json.dumps(facts, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    payload = {
        "schemaVersion": manifest.get("schemaVersion", "1.0.0"),
        "dataset": manifest["dataset"],
        "generatedAt": now_iso(),
        "operator": manifest["operator"],
        "country": manifest.get("country", "FR"),
        **facts,
        "sourceEvidence": {
            "officialOnly": True,
            "sources": evidence,
            "relevantTariffFingerprintSha256": fingerprint,
        },
        "publicationStatus": "candidate_validated_source",
        "notes": manifest.get("notes", []),
    }

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    output_name = manifest["outputFile"]
    (out / output_name).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = [f"# {manifest['operator']} official check", ""]
    summary.extend(f"- {line}" for line in manifest.get("summaryLines", []))
    summary.append(f"- Fingerprint: `{fingerprint}`")
    (out / "SUMMARY.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("\n".join(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

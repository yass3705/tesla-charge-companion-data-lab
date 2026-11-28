#!/usr/bin/env python3
"""Reconcile the G2 registry, main schedules and recorded renewal evidence."""
import csv
import io
import json
from pathlib import Path
import re
import sys

from check_v9_neutralized_main import ROOT, SCHEDULE_PATH, WAVE_DIR, check, git, reviewed_wave

EVIDENCE = ROOT / "docs/v9-rebuild/evidence"
ARCHIVE = "migration/v9/main-workflow-backup-20261026/"
CRON = re.compile(r"""cron:\s*['"]([^'"]+)['"]""")


def read(path):
    return json.loads(path.read_bytes())


def schedules(head):
    workflow = git("show", f"{head}:{SCHEDULE_PATH}")
    direct = workflow.split("\n  direct-evidence:\n", 1)[1].split("\n    steps:", 1)[0]
    result = {source: "53 8 * * *" for source in re.findall(r"- source: (\S+)", direct)}
    result.update({"GL:fx": "37 3 * * *", "ES:reve_stream": "27 * * * *",
                   "FR:ionity_direct_family": "37 3 * * *"})
    if reviewed_wave(head):
        plan = read(WAVE_DIR / "proposed-cadences.json")
        result.update((row["source"], " / ".join(row["cronUtc"])) for row in plan["sources"])
    return result


def historical_crons(source, archive):
    values = []
    for workflow in source.get("legacy_workflows", []):
        if not workflow.startswith(".github/workflows/"):
            continue
        path = ARCHIVE + Path(workflow).name
        if path in archive:
            values.extend(CRON.findall(git("show", f"origin/main:{path}")))
    return " / ".join(dict.fromkeys(values))


def observed_schedules():
    result = {}
    for path in sorted((WAVE_DIR / "scheduled-receipts").glob("*.json")):
        receipt = read(path)
        if receipt["event"] != "schedule" or receipt["technicalValidation"] != "PASS":
            raise ValueError(f"Invalid scheduled renewal receipt {path.name}")
        source = receipt["sourceId"]
        previous = result.get(source, {})
        if receipt["runId"] > previous.get("runId", 0):
            result[source] = dict(receipt, path=str(path.relative_to(ROOT)))
    return result


def render():
    head = check()["currentMainSha"]
    active = schedules(head)
    archive = set(git("ls-tree", "-r", "--name-only", head, ARCHIVE).splitlines())
    observed = observed_schedules()
    sources = read(ROOT / "v9_rebuild/sources.json")["sources"]
    known_auto = EVIDENCE / "scheduled-confirmation-20261128.json"
    proof = str(known_auto.relative_to(ROOT))
    scheduled = {
        "FR:ionity_direct_family": ("Succès prouvé", "Validé", proof),
        "GL:fx": ("Succès prouvé", "Import dans le candidat, automatisation distincte non vérifiée", proof),
        "ES:reve_stream": ("Checkpoint partiel", "Non validé", proof),
    }
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["Source", "Pays", "Méthode", "Périmètre", "Cadence historique UTC",
                     "Transfert", "Cadence V9 active UTC", "Premier renouvellement",
                     "Dernière collecte automatique vérifiée", "Import automatique",
                     "Preuve du transfert", "Preuve du renouvellement", "Blocage"])
    for source in sorted(sources, key=lambda entry: entry["id"]):
        source_id = source["id"]
        transfer = source.get("github_handoff", "unverified")
        renewal, imported, renewal_proof = scheduled.get(source_id, ("À vérifier", "Non vérifié", ""))
        receipt = observed.get(source_id)
        latest = ""
        if receipt:
            latest = str(receipt["runId"])
            renewal_proof = receipt["path"]
            if receipt.get("firstScheduledJob") is True:
                renewal = "Succès prouvé"
        role = source.get("acquisition_scope", "")
        blocked = ""
        if transfer == "unverified":
            blocked = "Transfert GitHub à vérifier"
        if source_id == "ES:reve_stream":
            blocked = "Génération partielle conservée comme checkpoint"
        elif source_id == "GL:tesla_mac":
            blocked = "Acquisition externe sur le Mac"
        elif not active.get(source_id):
            blocked = blocked or "Éligibilité, dépendances ou cadence V9 à vérifier"
        writer.writerow([source_id, source_id.split(":", 1)[0],
                         source.get("method", source["module"]), role,
                         historical_crons(source, archive), transfer, active.get(source_id, ""),
                         renewal, latest, imported, source.get("evidence", ""), renewal_proof, blocked])
    return output.getvalue()


if __name__ == "__main__":
    sys.stdout.write(render())

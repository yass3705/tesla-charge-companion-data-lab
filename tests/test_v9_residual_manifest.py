"""Offline regression: every independent manifest source is checked, failure is closed."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
import os

from scripts import operator_manifest_runner as manifest
from v9_rebuild.failure_diagnostics import contract_rows

class ResidualManifestTests(unittest.TestCase):
    def test_reviewed_alize_new_table_and_minimum(self):
        root = Path(__file__).resolve().parents[1]
        spec=json.loads((root/"config/operator_manifests/alize_toulouse.json").read_text())
        page=("Tarif abonné Tarif public Station normale longue durée (<22 kW) Coût au kWh 0,35€/kWh 0,40€/kWh "
              "Coût à la minute Entre 7h et 22h* + 0,005€/min + 0,01€/min "
              "Station normale (<22kW) Coût au kWh 0,35€/kWh 0,40€/kWh Coût à la minute Entre 7h et 22h* "
              "+ 0,075€/min Au-delà de 3h de session + 0,10€/min au-delà de 2h de session "
              "Station rapides (<90kW) Coût au kWh 0,45/kWh à partir de 0,49 kWh Coût à la minute + 0,48€/min "
              "Au-delà de 45 min de session + 0,48€/min au delà de 45min de session "
              "Station Ultra rapides (>90kW) Coût au kWh 0,50/kWh 0,55/kWh Coût à la minute + 0,65€/min "
              "Au-delà de 30 min de session + 0,65€/min au delà de 30min de session "
              "à partir de 9h le dimanche station Musée Aéroscopia après 6 h de session "
              "Commandez (12€) et activez votre badge sans badge ni appli carte bancaire sans contact "
              "Borne 3,7 kW 1,50 €/h Plafond de facturation 4,50 € "
              "Hors surcoût éventuel de votre opérateur de mobilité autre qu’Alizé")
        manifest.validate_source(spec["sources"][0],page)
        self.assertIsNone(spec["facts"]["operatorDirect"]["alizeLibertePublic"]["ultraRapidBelow90Kw"]["eurPerKwh"])
        self.assertIsNone(spec["facts"]["operatorDirect"]["preferredSubscription"]["monthlyFeeEur"])
        with self.assertRaises(RuntimeError):
            manifest.validate_source(spec["sources"][0],page.replace("0,35€/kWh 0,40€/kWh","0,40€/kWh 0,35€/kWh",1))

    def test_actual_pdf_dependency_and_page_selection(self):
        # Minimal two-page synthetic PDF with an explicit cross-reference table.
        # No provider document or network is required for the smoke test.
        def stream(text):
            body = ("BT /F1 14 Tf 50 700 Td (" + text + ") Tj ET").encode("ascii")
            return b"<< /Length " + str(len(body)).encode() + b" >>\nstream\n" + body + b"\nendstream"
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 6 0 R >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 7 0 R >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            stream("PAGE ONE NOT TARIFF"),
            stream("PAGE TWO TARIFF 0.39 EUR/kWh"),
        ]
        pdf = b"%PDF-1.4\n"
        offsets = [0]
        for i, body in enumerate(objects, 1):
            offsets.append(len(pdf))
            pdf += str(i).encode() + b" 0 obj\n" + body + b"\nendobj\n"
        xref = len(pdf)
        pdf += ("xref\n0 " + str(len(offsets)) + "\n0000000000 65535 f \n").encode()
        pdf += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:])
        pdf += f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        text = manifest.reviewed_pdf_text(pdf)
        self.assertIn("PAGE TWO TARIFF 0.39 EUR/kWh", text)
        self.assertNotIn("PAGE ONE NOT TARIFF", text)

    def test_sigeif_reviewed_pdf_only_and_missing_price_rejected(self):
        import subprocess
        root=Path(__file__).resolve().parents[1]
        spec=json.loads((root/"config/operator_manifests/sigeif.json").read_text())
        page=("Grille tarifaire Borne douce 7 kW 22 kW 0,39 €/kWh Après 3 heures : + 0,05 €/min "
              "Plafond de nuit : 4 € de 20 h à 8 h Borne semi-rapide 24 kW 0,45 €/kWh Après 2 heures : + 0,2 €/min "
              "Borne rapide 50 kW Borne très rapide 100 kW 0,49 €/kWh Après 1 heure : + 0,3 €/min")
        with patch.object(manifest.subprocess,"run",return_value=subprocess.CompletedProcess([],0,stdout=page.encode(),stderr=b"")) as proc:
            extracted=manifest.reviewed_pdf_text(b"%PDF-1.7 fixture")
            proc.assert_called_once()
            self.assertEqual(proc.call_args.args[0],["pdftotext","-f","2","-l","2","-layout","-","-"])
        manifest.validate_source(spec["sources"][2],extracted)
        self.assertEqual(spec["sources"][2]["url"],manifest.SIGEIF_GUIDE)
        with self.assertRaises(ValueError):
            manifest.reviewed_pdf_text(b"<html>not a PDF</html>")
        with self.assertRaises(RuntimeError):
            manifest.validate_source(spec["sources"][2],extracted.replace("0,45 €/kWh","0,46 €/kWh"))

    def test_failed_required_source_does_not_prevent_later_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            directory = base / "config/operator_manifests"
            directory.mkdir(parents=True)
            data = {"key": "fixture", "sources": [
                {"key": "one", "url": "fixture-one", "requiredPhrases": ["required one"]},
                {"key": "two", "url": "fixture-two", "requiredPhrases": ["required two"]},
                {"key": "three", "url": "fixture-three", "requiredPhrases": ["required three"]}]}
            (directory / "fixture.json").write_text(json.dumps(data))
            events = base / "events.jsonl"
            out = base / "out"
            def fetch(url, source_index=0):
                if source_index == 0:
                    raise RuntimeError("fixture failure")
                return 200, "required three" if source_index == 2 else "missing", "a" * 64
            old = Path.cwd()
            try:
                os.chdir(base)
                with patch.object(manifest, "fetch", side_effect=fetch) as mocked, \
                     patch.object(sys, "argv", ["manifest", "--operator", "fixture", "--out", str(out)]), \
                     patch.dict(os.environ, {"TCC_G2_DIAGNOSTIC_PATH": str(events)}):
                    with self.assertRaisesRegex(RuntimeError, "Historical manifest evidence rejected"):
                        manifest.main()
                self.assertEqual(mocked.call_count, 3)
                rows = contract_rows(events.read_text())
                self.assertIn({"code": "manifest_source_failure", "sourceIndex": 0, "reasonKind": "transport_or_parse_error"}, rows)
                self.assertIn({"code": "manifest_rule", "sourceIndex": 2, "ruleIndex": 0, "ruleKind": "phrase", "matched": True}, rows)
                self.assertFalse(out.exists())
            finally:
                os.chdir(old)

"""Offline historical execution for Plenitude and Zunder official rule methods."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from v9_rebuild.electroverse import ROOT
from v9_rebuild.official_rules import run, validate_output
from v9_rebuild.orchestrator import read_sources, run_source

sys.path.insert(0, str(ROOT / "scripts"))
import plenitude_official as plenitude  # noqa: E402
import zunder_official as zunder  # noqa: E402

PLENITUDE = {
    "pricing": "Pay Per Use charging cost in France quick fast ultra fast 0,45 0,55. 60 minutes free parking. 0.12 0.20 0.30 between 23:00 and 07:00. Other operators may be different in app.",
    "network": "Plenitude charging points and other operators via interoperability, 600.000 points.",
    "travelPromo": "Historical promotion",
    "bilateral": "Bilateral agreement pricing scheme for mobility service providers in France, VAT excluded.",
}
FR_GRID = (
    "Sans abonnement 0,44€/kWh Avec abonnement 0,42€/kWh "
    "France TVA 20% incl. Sans abonnement 0,59 €/kWh Easy 0,51 €/kWh Pro 0,39 €/kWh "
    "Portugal TVA 23% incl. France TVA 20% incl. "
    "Charge rapide · plus de 50 kW 0,59 €/kWh "
    "Alicorne Charge AC 0,346 €/kWh Charge rapide · plus de 150 kW 0,624 €/kWh "
    "VINCI Charge AC 0,44 €/kWh Charge rapide · jusqu'à 150 kW 0,44 €/kWh Charge rapide · plus de 150 kW 0,59 €/kWh "
    "A63 Charge AC 0,408 €/kWh Charge rapide · jusqu'à 150 kW 0,408 €/kWh Charge rapide · plus de 150 kW 0,575 €/kWh "
    "Risle Jusqu'à 50 kW 0,32 €/kWh Plus de 50 kW 0,57 €/kWh "
    "Troyes Tarif horaire · selon la plage 0,40 – 0,49 €/kWh "
    "Charmes Tarif horaire · selon la plage 0,35 – 0,49 €/kWh Portugal TVA 23% incl."
)
ZUNDER = {
    "drivers": FR_GRID + " Le prix exact de chaque point s'affiche toujours dans l'app. 0,99 €/session. Prix fixé par l'opérateur du point.",
    "subscriptions": "0,51 €/kWh 0,39 €/kWh 1,99 €/mois 11,99 €/mois 1% 3% 5% sans engagement",
    "leasingSocial": "Leasing social",
    "leasingTerms": "0,39 €/kWh 0,45 €/kWh jusqu'au 31 décembre 2026",
    "payment": "Le montant que vous indiquez est prépayé.",
    "activation": "TPE, pass RFID, Plug & Charge",
    "dynamic": "Troyes 0,49 €/kWh entre 8h et 18h et 0,40 €/kWh entre 18h et 8h",
}


def runner(source):
    module, pages = (plenitude, PLENITUDE) if source == "plenitude" else (zunder, ZUNDER)
    def execute(command, **kwargs):
        def fetch(url):
            key = next(k for k, value in module.SOURCES.items() if value == url)
            return 200, pages[key]
        with patch.object(module, "fetch", side_effect=fetch), patch.object(sys, "argv", command[1:]), patch("builtins.print"):
            module.main()
        return SimpleNamespace(returncode=0)
    return execute


class PlenitudeZunderOfficialMigrationTests(unittest.TestCase):
    def test_plenitude_marketing_volume_is_not_a_gate(self):
        for text, expected in (
            (PLENITUDE["network"], 600000),
            ("Plenitude charging points and other operators via interoperability, 800.000 points.", None),
            ("Plenitude charging points and other operators via interoperability.", None),
        ):
            with self.subTest(network=text), tempfile.TemporaryDirectory() as temp:
                with patch.dict(PLENITUDE, {"network": text}):
                    run(Path(temp), "plenitude", runner=runner("plenitude"))
                self.assertEqual(validate_output(Path(temp), "plenitude")["network"]["appAccessiblePointsClaimedApprox"], expected)
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(PLENITUDE, {"network": "Plenitude charging points, 600.000 points."}):
                with self.assertRaises(RuntimeError):
                    run(Path(temp), "plenitude", runner=runner("plenitude"))

    def test_zunder_country_scope_and_missing_bands(self):
        grid = zunder.france_grid(FR_GRID)
        self.assertIsNone(grid["standard"]["upTo50KwEurPerKwh"])
        self.assertIsNone(grid["grids"]["alicorne"]["upTo150KwEurPerKwh"])
        self.assertEqual(grid["grids"]["alicorne"]["acEurPerKwh"], .346)
        self.assertEqual(grid["grids"]["a63"]["above150KwEurPerKwh"], .575)
        self.assertEqual(grid["easy"], .51)
        self.assertEqual(grid["pro"], .39)
        with self.assertRaises(RuntimeError):
            zunder.france_grid(FR_GRID.replace("0,59 €/kWh Easy", "0,60 €/kWh Easy"))
        with self.assertRaises(RuntimeError):
            zunder.france_grid(FR_GRID.replace("Alicorne Charge AC 0,346 €/kWh", "Alicorne Charge AC"))
        with self.assertRaises(RuntimeError):
            zunder.france_grid(FR_GRID.replace("France TVA 20% incl.", "Espagne TVA 21% incl."))
        with tempfile.TemporaryDirectory() as temp:
            run(Path(temp), "zunder", runner=runner("zunder"))
            payload = validate_output(Path(temp), "zunder")
            self.assertIsNone(payload["operatorDirect"]["franceReferencePublic"]["upTo50KwEurPerKwh"])
            self.assertEqual(payload["operatorDirect"]["specialFranceGrids"]["a63"]["above150KwEurPerKwh"], .575)
            self.assertFalse(payload["roaming"]["operatorDirect"])

    def test_historical_methods_and_orchestrator(self):
        for source in ("plenitude", "zunder"):
            with self.subTest(source=source), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                run(root / "source", source, runner=runner(source))
                payload = validate_output(root / "source", source)
                self.assertEqual(payload["country"], "FR")
                spec = next(row for row in read_sources() if row["id"] == f"FR:{source}_official")
                def outer(command, **kwargs):
                    run(Path(command[command.index("--out") + 1]), source, runner=runner(source))
                    return SimpleNamespace(returncode=0)
                artifact = run_source(spec, root / "artifacts", runner=outer)
                self.assertEqual(artifact["status"], "ok")
                self.assertEqual(len(artifact["files"]), 2)


if __name__ == "__main__":
    unittest.main()

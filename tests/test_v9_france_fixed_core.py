"""France Lidl, Stations-E and eborn parsers on archived-price page fixtures."""

import io
import json
import os
import runpy
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from v9_rebuild import france_fixed_core
from v9_rebuild.orchestrator import read_sources, run_source


def euro(value):
    return str(float(value)).replace(".", ",") if float(value) % 1 else str(int(value))


def seeds_and_pages(base: Path):
    seeds = {}
    archive = {}
    for path in france_fixed_core.DATA:
        data = json.loads((france_fixed_core.ROOT / path).read_text())
        seed = base / path.name
        seed.write_text(json.dumps(data))
        seeds[path] = seed
        archive[path.stem] = data
    lidl = archive["lidl_tariff_rules_france"]
    direct = lidl["directPayment"]
    promo = lidl["lidlPlusActiveOffer"]
    stations = archive["stations_e_tariff_rules_france"]["directPayment"]
    eborn = archive["eborn_easycharge_official_france"]
    classes = {row["class"]: row for row in eborn["powerClasses"]}
    ep = [f"Abonné à la carte {euro(eborn['subscription']['aLaCarteAnnualFeeEur'])} € TTC Abonnement annuel",
          f"Abonné au forfait {euro(eborn['subscription']['monthlyBundleFeeEur'])} € TTC Abonnement mensuel"]
    for label, name in (("accélérée", "accelerated"), ("rapide", "fast"), ("ultra-rapide", "ultra_fast")):
        row = classes[name]
        carte = (f"{euro(row['aLaCarteEurPerKwh'])} TTC € / kWh" if name == "ultra_fast"
                 else f"{euro(row['aLaCarteEurPerKwh'])} € TTC / kWh")
        ep.append(f"Charge {label} Abonné à la carte {carte} Non abonné {euro(row['nonSubscriberEurPerKwh'])} € TTC / kWh")
    pages = {
        "tarifs-bornes": f"AC {euro(direct['AC']['eurPerKwh'])} € par kWh DC {euro(direct['DC']['eurPerKwh'])} € par kWh",
        "e-mobilite-faq": f"En utilisant l’application Lidl Plus : Sur une borne de type AC : {euro(promo['AC']['eurPerKwh'])} € par kWh (prolongement exceptionnel du prix) Sur une borne de type DC : {euro(promo['DC']['eurPerKwh'])} € par kWh (prolongement exceptionnel du prix) Autres options : Sur une borne de type AC : {euro(direct['AC']['eurPerKwh'])} € par kWh Sur une borne de type DC : {euro(direct['DC']['eurPerKwh'])} € par kWh",
        "stations-e.com": f"Bornes 22AC ou 24DC {euro(stations['ac22OrDc24EurPerKwh'])} € / kWh Bornes 50DC {euro(stations['dc50EurPerKwh'])} € / kWh",
        "eborn.fr": " ".join(ep),
    }
    return seeds, pages


def runner_for(pages):
    def runner(command, **kwargs):
        def urlopen(request, **_):
            page = next(value for domain, value in pages.items() if domain in request.full_url)
            return io.BytesIO(page.encode())
        old = Path.cwd()
        try:
            os.chdir(kwargs["cwd"])
            with patch("urllib.request.urlopen", side_effect=urlopen), redirect_stdout(io.StringIO()):
                try:
                    runpy.run_path(command[1], run_name="__main__")
                    code = 0
                except SystemExit as error:
                    code = int(error.code)
        finally:
            os.chdir(old)
        return subprocess.CompletedProcess(command, code)
    return runner


class FranceFixedCoreTests(unittest.TestCase):
    def test_archived_pages_and_orchestrator(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            seeds, pages = seeds_and_pages(base)
            france_fixed_core.run(base / "direct", seeds=seeds, runner=runner_for(pages))
            report = france_fixed_core.validate_output(base / "direct", seeds)
            self.assertEqual([row["status"] for row in report["results"]], ["unchanged"] * 4)
            source = next(row for row in read_sources() if row["id"] == "FR:fixed_tariff_core")

            def process(command, **_):
                france_fixed_core.run(Path(command[-1]), seeds=seeds, runner=runner_for(pages))
                return subprocess.CompletedProcess(command, 0)

            self.assertEqual(run_source(source, base / "artifacts", attempts=1, runner=process)["status"], "ok")


    def test_struck_prices_excluded_from_exact_app_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);seeds,pages=seeds_and_pages(base)
            pages["e-mobilite-faq"] = """
                <p>En utilisant l'application Lidl Plus :</p>
                <p>Sur une borne de type AC : <del><strong>0,29€ par kW/h</strong></del> 0,18€ par kW/h (prolongement exceptionnel du prix)</p>
                <p>Sur une borne de type DC : <span style="text-decoration: line-through">0,39€ par kW/h</span> 0,29€ par kW/h (prolongement exceptionnel du prix)</p>
                <p>Autres options :</p><p>Sur une borne de type AC : 0,29€ par kW/h</p><p>Sur une borne de type DC : 0,39€ par kW/h</p>
            """
            out=base/"price"
            france_fixed_core.run(out,seeds=seeds,runner=runner_for(pages))
            report=france_fixed_core.validate_output(out,seeds)
            self.assertEqual([x["status"] for x in report["results"]],["changed","changed","unchanged","unchanged"])
            for p,k in [(france_fixed_core.DATA[0],["lidlPlusActiveOffer"]),(france_fixed_core.DATA[1],["operatorDirect","lidlPlusActiveOffer"])]:
                d=json.loads((out/p).read_text())
                for field in k:d=d[field]
                self.assertEqual((d["AC"]["eurPerKwh"],d["DC"]["eurPerKwh"]),(.18,.29))
            report["results"][0]["plusEvidence"]["rates"]["AC"]=.19
            (out/france_fixed_core.REPORT).write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError,"scope unverified"):
                france_fixed_core.validate_output(out,seeds)

    def test_missing_app_scope_not_filled_by_standard(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);seeds,pages=seeds_and_pages(base)
            pages["e-mobilite-faq"]=pages["tarifs-bornes"]
            with self.assertRaises(RuntimeError):
                france_fixed_core.run(base/"price",seeds=seeds,runner=runner_for(pages))
    def test_reviewed_stations_e_delta_only_with_exact_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            seeds, pages = seeds_and_pages(base)
            pages["stations-e.com"] = pages["stations-e.com"].replace("0,54", "0,59")
            out = base / "reviewed"
            france_fixed_core.run(out, seeds=seeds, runner=runner_for(pages))
            report = france_fixed_core.validate_output(out, seeds)
            self.assertEqual([row["status"] for row in report["results"]], ["unchanged", "unchanged", "changed", "unchanged"])
            candidate = out / france_fixed_core.STATIONS
            payload = json.loads(candidate.read_text())
            self.assertEqual(payload["directPayment"]["ac22OrDc24EurPerKwh"], .59)
            self.assertEqual(payload["directPayment"]["dc50EurPerKwh"], .59)
            self.assertEqual(payload["offers"], json.loads(seeds[france_fixed_core.STATIONS].read_text())["offers"])
            history = out / "data/tariff_history/stations_e_tariff_rules_france.jsonl"
            original = history.read_text()
            history.write_text(original + original)
            with self.assertRaisesRegex(ValueError, "history invalid"):
                france_fixed_core.validate_output(out, seeds)
            history.write_text(original)
            payload["offers"]["badgeUniversal"]["monthlyFeeEur"] = 1
            candidate.write_text(json.dumps(payload))
            with self.assertRaisesRegex(ValueError, "outside reviewed evidence"):
                france_fixed_core.validate_output(out, seeds)

    def test_partial_reviewed_delta_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            seeds, pages = seeds_and_pages(base)
            pages["stations-e.com"] = pages["stations-e.com"].replace("0,54", "0,59", 1)
            with self.assertRaisesRegex(ValueError, "outside reviewed evidence"):
                france_fixed_core.run(base / "price", seeds=seeds, runner=runner_for(pages))

    def test_new_price_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            seeds, pages = seeds_and_pages(base)
            pages["stations-e.com"] = pages["stations-e.com"].replace("0,54", "0,55")
            with self.assertRaisesRegex(ValueError, "price changed|archived tariff changed"):
                france_fixed_core.run(base / "price", seeds=seeds, runner=runner_for(pages))


if __name__ == "__main__":
    unittest.main()

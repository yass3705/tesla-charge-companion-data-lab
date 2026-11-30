"""Five preserved Spain core parsers on prices already archived in Data Lab."""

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

from v9_rebuild import spain_fixed_core
from v9_rebuild.orchestrator import read_sources, run_source


def decimal(value):
    return f"{float(value):.2f}".replace(".", ",")


WENEA_PAGE = ("AC · hasta 43kW Carga lenta 0,39 €/kWh Con Wenea Everyday 0,29 €/kWh "
              "DC · hasta 149kW Carga rápida 0,49 €/kWh Con Wenea Everyday 0,37 €/kWh "
              "HPC · desde 150kW Carga ultrarrápida 0,59 €/kWh Con Wenea Everyday 0,44 €/kWh "
              "Las estaciones propias de Wenea ofrecen tarifas uniformes. Las estaciones en colaboración con otras compañías pueden tener variaciones.")
WENEA_SUBS = ("Wenea Everyday Cargo en distintos puntos 25 % de descuento en el precio del kWh en los puntos adheridos. "
              "8,99 €/mes · 89,90 €/año Wenea MyStation Suelo volver a la misma estación 0,25 €/kWh en la estación compatible "
              "25 % de descuento en los demás puntos adheridos. 16,99 €/mes · 169,90 €/año Cuotas habituales")
ZUNDER_ROWS = ("El precio depende de la hora a la que cargas, sea cual sea la potencia del cargador. "
               "Horario Sin plan Easy Pro Laborables 00:00–07:00 0,55 0,47 0,39 "
               "07:00–18:00 0,66 0,57 0,47 18:00–22:00 0,69 0,61 0,49 "
               "22:00–24:00 0,66 0,57 0,47 Fines de semana y festivos Todo el día 0,55 0,47 0,39 €/kWh, IVA incluido.")
ZUNDER_PAGE = ("Ver todas las tarifas por país (potencia, ubicación e impuestos) Algunos puntos con convenio municipal o acuerdos con socios "
               "España IVA 21% incl. " + ZUNDER_ROWS + " Convenios municipales (p. ej. Bilbao) desde 0,28 €/kWh Francia IVA 20% incl.")
ZUNDER_SUBS = ("1,99 €/mes 11,99 €/mes 1% de saldo 3% de saldo 5% de saldo "
               "Ver precios por hora (España) " + ZUNDER_ROWS + " Sin permanencia")


def seeds_and_pages(base: Path):
    seeds = {}
    values = {}
    for path in spain_fixed_core.DATA:
        body = json.loads((spain_fixed_core.ROOT / path).read_text())
        seed = base / path.name
        seed.write_text(json.dumps(body))
        seeds[path] = seed
        values[path.stem.split("_")[0]] = body["publicTariffs"]
    r, e, w, z, a = (values[key] for key in ("repsol", "eranovum", "wenea", "zunder", "acciona"))
    pages = {
        "repsol.es": f"Motos {decimal(r['motorcyclesEurPerKwh'])} €/kWh coches normal {decimal(r['normalCarChargeEurPerKwh'])} €/kWh ultrarrápida {decimal(r['ultraFastCarChargeEurPerKwh'])} €/kWh",
        "eranovum.energy": f"España Hasta 22 kW {decimal(e['upTo22KwEurPerKwh'])} € 30 kW {decimal(e['30KwEurPerKwh'])} € 60 kW {decimal(e['60KwEurPerKwh'])} € 120 kW {decimal(e['120KwEurPerKwh'])} € a partir de 150 kW {decimal(e['from150KwEurPerKwh'])} € Bélgica",
        "wenea.com/tarifas": WENEA_PAGE + " " + WENEA_PAGE,
        "wenea.com/suscripciones": WENEA_SUBS,
        "zunder.com/usuario": ZUNDER_PAGE,
        "zunder.com/suscripciones": ZUNDER_SUBS,
        "acciona.com": f"hasta 22 kW {decimal(a['upTo22KwEurPerKwh'])} €/kWh más de 22 kW {decimal(a['over22KwEurPerKwh'])} €/kWh",
    }
    return seeds, pages


def runner_for(pages):
    def runner(command, **kwargs):
        def urlopen(request, **_):
            page = next(body for domain, body in pages.items() if domain in request.full_url)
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


class SpainFixedCoreTests(unittest.TestCase):
    def test_five_parsers_and_orchestrator(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            seeds, pages = seeds_and_pages(base)
            spain_fixed_core.run(base / "direct", seeds=seeds, runner=runner_for(pages))
            report = spain_fixed_core.validate_output(base / "direct", seeds)
            self.assertEqual([row["status"] for row in report["results"]], ["unchanged","unchanged","changed","changed","unchanged"])
            z=json.loads((base / "direct" / spain_fixed_core.DATA[3]).read_text())
            w=json.loads((base / "direct" / spain_fixed_core.DATA[2]).read_text())
            self.assertEqual(z["publicTariffs"],{})
            self.assertEqual(z["timeBandTariffs"]["weekday"][2]["direct"],.69)
            self.assertIsNone(z["timeBandTariffs"]["effectiveDates"])
            self.assertEqual(w["publicTariffs"]["acUpTo43KwEurPerKwh"],.39)
            self.assertEqual(w["subscriptionTariffs"]["discountPercent"],25)
            self.assertNotIn("dc50To150KwEurPerKwh",w["publicTariffs"])
            self.assertEqual(w["runtimeAdmission"],"requires_cli_qualification")
            source = next(row for row in read_sources() if row["id"] == "ES:fixed_tariff_core")

            def process(command, **_):
                spain_fixed_core.run(Path(command[-1]), seeds=seeds, runner=runner_for(pages))
                return subprocess.CompletedProcess(command, 0)

            self.assertEqual(run_source(source, base / "artifacts", attempts=1, runner=process)["status"], "ok")

    def test_reviewed_parent_continuation_does_not_duplicate_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            seeds,pages=seeds_and_pages(base)
            first=base/"first"
            spain_fixed_core.run(first,seeds=seeds,runner=runner_for(pages))
            parent={p:first/p for p in spain_fixed_core.DATA}
            second=base/"second"
            spain_fixed_core.run(second,seeds=parent,runner=runner_for(pages))
            self.assertEqual([r["status"] for r in spain_fixed_core.validate_output(second,parent)["results"]],["unchanged"]*5)
            history=second/"data/tariff_history"
            self.assertFalse(history.exists() and any(history.iterdir()), "Unchanged renewal must not write a second history entry")
            pages["repsol.es"]=pages["repsol.es"].replace("0,56","0,57")
            with self.assertRaisesRegex(ValueError,"tariff changed"):
                spain_fixed_core.run(base/"unexpected",seeds=parent,runner=runner_for(pages))

    def test_schedule_conflict_and_duplicate_band_conflict_rejected(self):
        for key, transform in (
            ("zunder.com/suscripciones",lambda s:s.replace("0,66 0,57 0,47","0,67 0,57 0,47")),
            ("wenea.com/tarifas",lambda s:s.replace("0,39 €/kWh","0,40 €/kWh",1)),
            ("zunder.com/usuario",lambda s:s.replace("07:00–18:00","08:00–18:00")),
        ):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp)
                seeds,pages=seeds_and_pages(base)
                pages[key]=transform(pages[key])
                with self.assertRaises(RuntimeError):
                    spain_fixed_core.run(base/"rejected",seeds=seeds,runner=runner_for(pages))

    def test_tampered_history_and_reviewed_prices_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            seeds,pages=seeds_and_pages(base)
            out=base/"reviewed"
            spain_fixed_core.run(out,seeds=seeds,runner=runner_for(pages))
            hist=out/"data/tariff_history/zunder_official_spain.jsonl"
            original=hist.read_text()
            hist.write_text(original+original)
            with self.assertRaisesRegex(ValueError,"history invalid"):
                spain_fixed_core.validate_output(out,seeds)
            hist.write_text(original)
            p=out/spain_fixed_core.DATA[3]
            z=json.loads(p.read_text())
            z["publicTariffs"]["standardFastOver50KwEurPerKwh"]=.59
            p.write_text(json.dumps(z))
            with self.assertRaisesRegex(ValueError,"outside reviewed evidence"):
                spain_fixed_core.validate_output(out,seeds)

    def test_price_change_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            seeds, pages = seeds_and_pages(base)
            pages["repsol.es"] = pages["repsol.es"].replace("0,56", "0,57")
            with self.assertRaisesRegex(ValueError, "tariff changed"):
                spain_fixed_core.run(base / "price", seeds=seeds, runner=runner_for(pages))


if __name__ == "__main__":
    unittest.main()

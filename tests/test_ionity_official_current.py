import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import ionity_official as io
from v9_rebuild.official_rules import validate_output, paths

# Modeled from current official country-field labels; no network access.
FR = """blocking-fee-text France 0.33 €/kWh puissance-kwh-prix €11.99 prix mensuel de l'électricité €119.99 prix annuel de l'électricité €99.99 prix réduit annuel Power 0.41 €/kWh motion-kwh-price €5.99 prix mensuel du mouvement €59.99 prix annuel du mouvement €49.99 prix réduit annuel de Motion 0.52 €/kWh prix en kwh-go 0.55 €/kWh prix direct en kWh 0.33 €/kWh power-annual-kwh-price 0.31 €/kWh power-monthly-kwh-price 0.41 €/kWh motion-annual-kwh-price 0.39 €/kWh motion-monthly-kwh-price Vrai Réduction ? Des frais d’occupation peuvent s’appliquer : 0,10 EUR/min à partir de 60 min actuellement (pour une recharge débutant entre 6h-22h; plafond de 50 EUR). Des frais d’occupation pourront s’appliquer dans le pays sélectionné. Les tarifs de recharge et les frais d’occupation varient selon le pays et les points de charge. Tous les prix incluent la TVA locale. blocking-fee-text"""
DE = FR.replace("France","Allemagne").replace("0.55","0.73")
class Official(unittest.TestCase):
    def test_select_country(self):
        p=io.parse_france_tariffs(DE+" "+FR+" "+DE)
        self.assertEqual(p["directEurPerKwhFrom"],.55)
        self.assertEqual(p["powerMonthly"],{"monthlyFeeEur":11.99,"eurPerKwhFrom":.31})
        self.assertEqual(p["motion365"]["eurPerKwhFrom"],.41)
    def test_reject_ambiguous_or_missing(self):
        for v in [DE,FR+" "+FR,FR.replace("0.31 €/kWh power-monthly-kwh-price",""),FR.replace("0.55 €/kWh prix direct en kWh","0.55 €/kWh prix direct en kWh 0.57 €/kWh prix direct en kWh")]:
            with self.assertRaises(RuntimeError): io.parse_france_tariffs(v)
    def test_fee_is_conditional_not_rankable(self):
        f=io.conditional_fees(FR)
        self.assertIsNone(f["eurPerMin"])
        self.assertTrue(f["stationSpecificLookupRequired"])
        self.assertEqual(f["conditionalPublishedTemplate"]["eurPerMin"],.10)
        self.assertEqual(f["conditionalPublishedTemplate"]["fromMinute"],60)
        with self.assertRaises(RuntimeError): io.conditional_fees(FR.replace("pourront s’appliquer","s’appliquent"))
    def test_entrypoint_native_contract(self):
        source_texts = {
            "access":FR, "pricingFaq":"Les prix peuvent varier d’une station à l’autre. fournisseur de services de mobilité. frais de blocage. frais de stationnement supplémentaires.",
            "subscriptions":"Motion365 Power365", "terms":"365 jours complets. vous devez souscrire un nouvel abonnement. vous l’annuliez manuellement.",
            "preauth":"40 EUR", "priceChange":"1er juillet 2026"
        }
        def fetched(url): return (200, source_texts[next(k for k,v in io.SOURCES.items() if v==url)])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); tmp=root/"temp"
            with patch.object(io,"fetch",side_effect=fetched) as f, patch.object(sys,"argv",["ionity","--out",str(tmp)]):
                io.main()
                self.assertEqual(f.call_count,6)
            output, report, _ = paths("ionity")
            (root/output).parent.mkdir(parents=True)
            (root/report).parent.mkdir(parents=True)
            shutil.copyfile(tmp/"ionity_official_france.json",root/output)
            shutil.copyfile(tmp/"SUMMARY.md",root/report)
            p=validate_output(root,"ionity")
            self.assertTrue(p["operatorDirect"]["pricingRule"]["publishedValuesAreMinimums"])
            self.assertTrue(p["operatorDirect"]["pricingRule"]["reducedAnnualFeeEligibilityMustBeChecked"])
            self.assertIsNone(p["fees"]["idleOrOccupation"]["eurPerMin"])
            self.assertEqual(len(p["sourceEvidence"]["sources"]),6)
if __name__=="__main__": unittest.main()

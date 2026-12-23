import json
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from email.message import Message
from scripts.operator_manifest_runner import validate_bfc_grid, fetch

def facts(name):
    return json.loads((Path("config/operator_manifests") / (name + ".json")).read_text())["facts"]

# Synthetic normalized clauses exercise exact scoped shape, not live calls.
SIE = """Les tarifs Freshmile ne sont désormais plus alignés sur ceux communiqués par les syndicats d’énergie.
SIEEEN (Nièvre) Charge accélérée 22 kW De 6h à minuit : 0,40 €/kWh entamé à partir de la 2e heure de charge 0,08 €/min puis à partir de la 3e heure de charge 0,16 €/min
De minuit à 6h : 0,25 €/ kWh entamé Charge rapide 50 kW De 6h à minuit : 0,50 € par kWh entamé à partir de la 2e heure de charge 0,08 €/min puis à partir de la 3e heure de charge 0,16 €/min De minuit à 6h : 0,35 € par kWh entamé SIED70 (Haute-Saône)
En passant par un opérateur autre qu’Electromaps, celui-ci peut ajouter une commission supplémentaire."""
BFC = """Territoire d'Energie 90 (Territoire de Belfort) Charge accélérée 22 kW 0,60 € / kWh + 0,02 € / minute (après 3h de branchement)
TARIF NUIT : Aucune tarification au temps de 19h00 au lendemain 9h00. Charge rapide 50 kW 0,60 € / kWh + 0,03 € / minute (après 1h30 de branchement) Charge ultra-rapide 100 kW 0,60 € / kWh + 0,05 € / minute (après 1h de branchement) En savoir plus Opérateur tiers
En passant par un opérateur autre qu’Electromaps, celui-ci peut ajouter une commission supplémentaire."""
LOCAL = """Si vous utilisez le badge d’un autre opérateur, c’est le tarif de ce dernier qui va s’appliquer.
Tarifs des bornes publiques de TDE 90 Bornes accélérées 22 KW 0,60 € / kWh plus 0,02 €/minute après 180 mn de branchement Tarif nuit : de 19h00 au lendemain 9h00 pas de tarification au temps. Bornes rapides 50 KW 0,60 € / kWh plus 0,03 €/minute après 90 mn de branchement Pas de tarif de nuit Bornes ultra rapides 100 KW 0,60 € / kWh plus 0,05 €/minute après 60 mn de branchement Pas de tarif de nuit"""

class Scope(unittest.TestCase):
    def match(self, op, source, value):
        return validate_bfc_grid({"key":source},value,facts(op),op,0)
    def test_scoped(self):
        for op,key,value in [("sieeen_nievre","officialBfcCurrentTariffPage",SIE),("tde90_belfort","bfcOfficialTariffs",BFC),("tde90_belfort","tde90OfficialMobility",LOCAL)]:
            self.assertTrue(self.match(op,key,value))
    def test_changed_grid_cannot_borrow_neighbor(self):
        for op,key,value,old,new in [("sieeen_nievre","officialBfcCurrentTariffPage",SIE,"0,40","0,41"),("tde90_belfort","bfcOfficialTariffs",BFC,"après 3h","après 4h"),("tde90_belfort","tde90OfficialMobility",LOCAL,"0,02","0,06")]:
            with self.assertRaises(RuntimeError):
                self.match(op,key,value.replace(old,new,1)+" Other département: "+old)
    def test_night_terms_and_units(self):
        for old,new in [("19h00","18h00"),("kWh","minute"),("de branchement","après charge")]:
            with self.assertRaises(RuntimeError): self.match("tde90_belfort","bfcOfficialTariffs",BFC.replace(old,new,1))
    def test_duplicate_grids_fail(self):
        with self.assertRaises(RuntimeError): self.match("sieeen_nievre","officialBfcCurrentTariffPage",SIE+SIE)
    def test_refusal_no_retry(self):
        for code, retry_after in [(401,None),(403,None),(429,None),(503,"120")]:
            h=Message()
            if retry_after: h["Retry-After"]=retry_after
            with patch("urllib.request.urlopen",side_effect=HTTPError("https://example.invalid",code,"redacted",h,None)) as req, patch("time.sleep") as sleep:
                with self.assertRaises(HTTPError): fetch("https://example.invalid", stop_on_refusal=True)
                self.assertEqual(req.call_count,1)
                sleep.assert_not_called()
if __name__=="__main__": unittest.main()

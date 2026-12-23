from datetime import date
import unittest
from scripts.atlante_official import parse_current_offer
PAGE="""Voici les tarifs actuellement en vigueur : France – Stations Atlante : 0,29 €/kWh – Stations Powerdot : 0,42 €/kWh – Stations ChargeLeague : 0,49 €/kWh Italie – Stations Atlante : 0,49 €/kWh
Pour toute souscription jusqu’au 31 décembre 2026 inclus, le prix mensuel de l’abonnement AtlanteGo est de 4,99 €/mois au lieu de 9,99 €/mois. Ce prix est garanti tant que vous restez abonné.
Le prix bloqué concerne uniquement le coût mensuel de l’abonnement.
Avantage réservé aux nouveaux abonnés AtlanteGo, valable une seule fois par compte myAtlante.
100 % de ChargeBack dans les stations Atlante pendant vos deux premiers mois d’abonnement.
Sur les réseaux partenaires Powerdot et ChargeLeague, le ChargeBack reste à 10 %.
Vous ne pouvez utiliser le crédit disponible que dans les stations Atlante et Powerdot.
Ancien FAQ: Italie – Stations Atlante : 0,34 €/kWh – Stations ChargeLeague : 0,49 €/kWh France – Stations Atlante : 0,29 €/kWh – Stations ChargeLeague : 0,49 €/kWh Espagne"""
class Offer(unittest.TestCase):
    def test_exact_scope(self):
        fr,p=parse_current_offer(PAGE,date(2026,12,23))
        self.assertEqual(fr,{"atlanteEurPerKwh":.29,"powerdotEurPerKwh":.42,"chargeLeagueEurPerKwh":.49})
        self.assertEqual(p["promotionalMonthlyFeeEur"],4.99)
        self.assertEqual(p["standardMonthlyFeeReferenceEur"],9.99)
        self.assertTrue(p["enrollmentOpenByPublishedDate"])
        self.assertTrue(p["lockedWhileSubscriptionRemainsActive"])
    def test_expiry_keeps_eligibility(self):
        _,p=parse_current_offer(PAGE,date(2027,1,1))
        self.assertFalse(p["enrollmentOpenByPublishedDate"])
        self.assertTrue(p["lockedWhileSubscriptionRemainsActive"])
    def test_ambiguity_fails(self):
        for v in [PAGE+PAGE, PAGE.replace("Stations Powerdot : 0,42 €/kWh", ""),PAGE.replace("France – Stations Atlante : 0,29 €/kWh – Stations ChargeLeague","France – Stations Atlante : 0,30 €/kWh – Stations ChargeLeague"),PAGE.replace("une seule fois par compte","plusieurs fois par compte"),PAGE.replace("uniquement le coût mensuel","tous les tarifs de recharge")]:
            with self.assertRaises(RuntimeError):parse_current_offer(v)
if __name__=="__main__":unittest.main()

"""Offline semantic-review guard for the already reviewed first-party scope."""
import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import v9_g2_residual_parallel as p
class SemanticTests(unittest.TestCase):
    def setUp(self):
        self.seed=json.loads((p.ROOT/p.d.DATA).read_text())
        self.pages={p.ORNE:"Communauté de Communes du Pays Orne Moselle Tarif unique 0,35 € TTC/kWh Identique sur l’ensemble du parc Application gratuite Delmonicos".encode(),p.YUTZ:"Sans abonnement 0€ /mois Tarifs de jour (de 8h à 20h) Puissance jusqu’à 25kW 0,38 €/kWh À partir de 50kW 0,53 €/kWh 15 min 0,10 € la minute 0,20 € la minute Tarifs de nuit (de 20h à 8h) Puissance jusqu’à 25kW 0,29 €/kWh À partir de 50kW 0,53 €/kWh 14h 10 €TTC/heure 1h30 0,20 € la minute 3h Avec abonnement".encode()}
    def test_exact_reviewed_scope(self):
        self.assertTrue(all(p.delmonicos_semantics(self.pages,self.seed).values()))
    def test_price_or_fee_change_not_rebased(self):
        self.pages[p.YUTZ]=self.pages[p.YUTZ].replace(b"0,38",b"0,39")
        self.assertFalse(p.delmonicos_semantics(self.pages,self.seed)["yutz_day_exact"])
        self.pages[p.ORNE]=self.pages[p.ORNE].replace(b"0,35",b"0,36")
        self.assertFalse(p.delmonicos_semantics(self.pages,self.seed)["orne_unique_ttc"])
if __name__=="__main__":unittest.main()

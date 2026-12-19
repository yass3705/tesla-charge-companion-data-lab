# Historique IRVE par prise : pilote Carrefour Fécamp

Observation du 19 décembre 2026. **Preuve de rapprochement à examiner, pas de tarif admis et pas de mise en production.** La base IRVE reste inchangée.

## Provenance

- [Publication EV CARS SAS](https://www.data.gouv.fr/datasets/irve-statique-organisation-ev-cars) : ressource `d95d848b-699b-4087-aed7-22792d30c588`, SHA-256 `03b608f1fbf86810ed5bab904b2bd080b0d7c0bf2fbc6bcef985ecb98db869e3`, date déclarée 5 mars 2026. Station `FRALLPEVCARSFCAMP`, code d’itinérance `FRALLEGO…`.
- [Publication QualiCharge](https://www.data.gouv.fr/datasets/infrastructures-de-recharge-pour-vehicules-electriques-donnees-ouvertes) : ressource `8bb0a6e2-1016-42ba-aaee-f72f55c82e9f`, SHA-256 observé `52b48e41fd118c4291ccfaf9577dbffa15c615cad7c9073ee606bacc6a98f153`. Station `FREVCP000155`, code d’itinérance `FREVCE…`, huit lignes retrouvées dans le flux source du 19 décembre. Dans le consolidé consulté, ces lignes portent le 10 décembre.
- [Consolidé statique PAN](https://transport.data.gouv.fr/resources/84013) : SHA-256 observé `41704a835bd1ab971e24d2cd95fb78e0fe1a99800d248fd0a7a412cec8a7e13c`. Les 16 identifiants sont présents une seule fois chacun, les deux fiches sont marquées `unique` et les deux déclarations ont le même point de livraison électrique (seules deux stations trouvées pour ce point de livraison dans ce fichier), le même aménageur, le même opérateur Allego, la même date de mise en service (9 août 2022), la même rue et les mêmes combinaisons de puissance et de connecteur. Les coordonnées diffèrent d’environ 52 m ; ne pas substituer un rapprochement par distance seule.
- [Fiche Allego](https://www.allego.eu/fr/trouvez-nous/france/fecamp/rue-charles-leborgne-fecamp/) : un site à cette adresse, huit points, jusqu’à 150 kW. La page publique actuelle ne montre pas les codes par prise. Pour 9004281, Electra eMSP et le cache brut Electroverse partagent la référence physique `FRALLEGO900428-1` ; le rapprochement Electroverse compilé pointe sur `FREVCE9004281`. Cette convergence ne prouve pas une date officielle de remplacement du code.

| ID EV Cars | ID QualiCharge | Profil |
| --- | --- | --- |
| FRALLEGO9004281 | FREVCE9004281 | CCS 150 kW |
| FRALLEGO9004282 | FREVCE9004282 | CCS 150 kW |
| FRALLEGO9004341 | FREVCE9004341 | CCS 150 kW |
| FRALLEGO9004342 | FREVCE9004342 | CCS 150 kW |
| FRALLEGO9007021 | FREVCE9007021 | AC 22 kW |
| FRALLEGO9007022 | FREVCE9007022 | AC 22 kW |
| FRALLEGO9007331 | FREVCE9007331 | AC 22 kW |
| FRALLEGO9007332 | FREVCE9007332 | AC 22 kW |

## Règle proposée

Conserver un identifiant TCC stable par prise et un historique d’alias pays/opérateur, avec codes bruts et normalisés, sources, date d’observation et preuve. Garder la date de remplacement inconnue tant qu’elle n’est pas donnée par une source. Distinguer « observé simultanément dans deux déclarations » d’un changement confirmé. Les écritures avec/sans tiret peuvent être normalisées ; le remplacement de `FRALLEGO` par `FREVCE` ne doit jamais être automatique. Exiger une correspondance un-à-un étayée par la preuve du site, le profil de prise et les références disponibles ; envoyer les collisions, divergences et changements de matériel en revue.

L’alias sert à chercher l’offre dans les deux canaux. Il n’autorise pas à copier un prix entre canaux ou à choisir une grille de site : EV Cars renseigne 0,49 €/kWh pour le CCS dans la déclaration de mars, ce qui ne démontre ni sa fraîcheur ni la portée du tarif **Electra eMSP**. Le jeu Electroverse déjà rapproché ne doit pas créer un devis ou une prise en double. Tests de recette à prévoir : huit prises uniques, association historique et actuelle identique sur les deux canaux, rejet d’un alias à deux cibles, conservation du tarif Electroverse exact et quarantaine Electra en l’absence de grille liée.

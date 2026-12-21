# Allemagne, Italie et preuve EVGO du 21 décembre 2026

## Allemagne

[Registre BNetzA](https://www.bundesnetzagentur.de/DE/Fachthemen/ElektrizitaetundGas/E-Mobilitaet/Ladesaeulenkarte/start.htm), millésime du 8 décembre, en-tête HTTP du 11 décembre. [Extraction](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50829058300) de 59 818 584 octets. Ignorer les compteurs de cette étape qui lisait le préambule. [Recette corrigée](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50830366637) sur les mêmes octets en UTF-8 vérifiés par SHA-256.

120 230 lignes dont 33 en maintenance, 11 644 libellés opérateur distincts. Sur 120 108 identifiants, 121 doublons identiques consolidés et un conflit isolé. Reste 120 107 équipements, 216 458 points déclarés. Le registre inclut Tesla. Les 12 766 identifiants hors base historique avant quarantaine ne sont donc pas tous des ouvertures. 107 342 identifiants communs et 3 612 anciens non retrouvés. Le fichier delta.json distingue les écarts des suppressions, sans suppression appliquée.

Sur 63 405 sites historiques hors Tesla, 59 749 retrouvent mêmes identifiants, opérateur et nombre de points, 2 031 opérateurs à vérifier, 1 572 sites avec référence absente, 53 variations d'effectif. Parmi les 5 471 avec preuve Direct historique, respectivement 5 325, 1, 141 et 4. Aucune date de prix rafraîchie à partir du registre. La comparaison porte sur les références historiques, sans validation de la grille à la prise.

[Aral pulse](https://www.aral.de/de/global/retail/pulse/tarife-bezahlmethoden.html) sans inscription, avant la grille du 1er janvier 2027, AC ≤22 kW 0,59 €/kWh, DC ≤50 kW 0,69 et DC >50 kW 0,79. Vérifier séparément les frais locaux et l'appartenance réseau. Le nom opérateur seul ne démontre pas la marque commerciale. [Reçu famille](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50787410903) du 21 décembre à 11:10 UTC, 208 sites DE dont 1 243 connecteurs à 0,72 et 468 à 0,76 €/kWh, cohérents avec le [plafond IONITY](https://www.ionity.eu/de/stories/warum-andern-sich-die-ladepreise-in-europa). Aucun transfert généralisé.

[Fastned](https://www.fastnedcharging.com/de/laden/tarife) affiche 0,69 €/kWh en Allemagne au tarif standard, sans la remise application de 10 %. La grille [EnBW](https://www.enbw.com/elektromobilitaet/produkte/ladetarife) ne constitue pas une preuve de prix Direct par EVSE. Les autres opérateurs sans preuve restent à qualifier.

## Italie

[Recette isolée](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50828729310), 832 groupes sans échec, 83 146 EVSE, 33 317 stations, 137 opérateurs. Quatre positions hors bornes à revoir. 25 068 blocs de tarifs dont 9 764 numériques, zéro prix Direct certifié classable. Date d'extraction distincte des dates de validité fournisseur.

Sur 75 025 anciens IDs et 76 163 candidats compacts, 65 835 communs, 10 328 nouveaux, 9 190 non repris dont 3 651 absents de PUN et 5 539 sans connecteur alimenté compatible selon le convertisseur. Zéro perte de conversion sur les éligibles, 124 changements de puissance et 356 changements de station parmi les communs. Ne pas remplacer les tarifs en place.

[Workflow historique réactivé](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50829876947) sur 11617312b85d655c0dcef49ec54378613dccbcaa, lancement manuel ou push ciblé sur branche historique, sans cron ni publication. Proposition à examiner séparément, une exécution quotidienne hors pointe avec verrou commun et conservation des derniers résultats valides.

Résultat natif du 21 décembre à 15:11:30 UTC, succès et état active revérifiés. [Artefact 17451355816](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50829876947/artifacts/17451355816). 832 groupes sans échec, 83 148 EVSE dont 76 165 compactes. Les deux clés supplémentaires par rapport au test isolé sont un gain net de deux dans l’intersection, sans présumer d’une création. 65 837 communes, 10 328 candidates seules, 3 649 absentes de PUN et 5 539 sans connecteur compatible alimenté. 25 069 blocs de tarifs, 9 765 numériques, zéro classable certifié. Parité de conversion technique vérifiée et parité tarifaire non certifiée.

## Maroc

[Reçu](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50755368702) du 21 décembre, 45 EVSE Type 2 sur 18 stations, référence 2 sans montant. [Android](https://play.google.com/store/apps/details?id=ma.evgo.cp.app) du 8 décembre et [iOS](https://apps.apple.com/ma/app/evgo/id6742823296) du 10 novembre sans grille publique démontrée. Capture propriétaire d’Ain Sebaa n°1, 0,50 MAD/min de durée et 0,50 MAD/min d’inactivité. Date de la capture, franchise, cumul, autres prises et restrictions non établis. Aucun montant généralisé.

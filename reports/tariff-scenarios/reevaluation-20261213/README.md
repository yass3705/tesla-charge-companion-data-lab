# TCC · Problèmes tarifaires ouverts au 13 décembre 2026

[Classeur filtrable](TCC-tarifs-20261213.xlsx) · [Relations IRVE en attente](relations-et-grilles.zip) · [Contrôles de la publication](preuves.md) · [Production #163](https://github.com/yass3705/tesla-charge-companion-production/pull/163)

Problèmes ouverts au 13 décembre 2026. Rejeu du moteur 1807e87 sur les entrées de la révision ec93b9f0b61fa3b5117801f4e399475f59eb11a0.

Diagnostic contient uniquement les lignes présentant une alerte. Les colonnes vides indiquent une donnée absente, indéterminée ou un calcul refusé.

Historique ouvert contient uniquement les cas non résolus de la matrice du 11 octobre. Les 10 offres sans énergie figurent aussi dans Diagnostic.

Les 33 changements de station IRVE sont retenus avant calcul. Ne pas additionner les deux onglets. Les montants des grilles en attente ne sont pas publiables.

A et B simulent 20 kWh en 60 min, de 20 à 70 %, débranchement immédiat. Départs le 14/12 à 09 h UTC et le 13/12 à 21 h UTC.

C commence le 14/12 à 18 h 30 UTC avec 190 min supplémentaires après charge. Les tests à 20 kW sont synthétiques et indépendants de la puissance réelle.

Les montants des scénarios réussis restent visibles pour faciliter le débogage. Devise source, hors abonnement. Les scénarios ne couvrent pas tous les créneaux.

La cause principale compte une fois par ligne tarifaire. Les codes détaillent les causes simultanées. Les liens web documentent des règles sans garantir un montant local.

Publication GitHub Pages du 13 décembre 2026, run 49097287146. Le rejeu complet des lignes est distinct des contrôles dans Chrome.

## Alertes à instruire

|Cause principale|Lignes|Contrôle|
|---|---:|---|
|Validité dépassée|186|Demander la grille en vigueur.|
|Devise incertaine|1|Vérifier la devise à Dartford avant conversion.|
|Énergie sans prix confirmé|3489|Obtenir le prix énergie ou la preuve de gratuité. Un forfait nul ne suffit pas.|
|Frais différés|1528|Vérifier le compteur de durée, les bornes des paliers et la phase facturée.|
|Horloge IZIVIA|2|Confirmer le départ du compteur de dépassement pour les sessions longues.|
|Chevauchement|16|Vérifier la priorité des règles concurrentes.|
|Créneau absent|14|Vérifier le fuseau, le jour et les trous de grille.|
|Composante absente|30|Contrôler les restrictions de puissance, de durée et le jour.|
|Après-charge sur plusieurs créneaux|37|Découper le stationnement indépendamment de la charge, contrôler les arrondis.|
|Changement de créneau|947|Vérifier le découpage des composantes et la facturation unique du forfait.|
|Supplément seul inconnu|8435|Conserver la base et confirmer franchise et prix après charge.|
|Total signalé|14685|Une cause principale par ligne|

## Documentation des cas ouverts

- [Electra](https://intercom.help/go-electra/fr/articles/13673440-les-frais-d-occupation) — Le seuil de 80 % et la fréquentation concernent les stations Electra. Ne pas généraliser aux réseaux partenaires.
- [DRIVECO](https://driveco.com/cgvu) — Montant propre au point et affiché sur place, dans le portail ou dans l’application.
- [Belib](https://belib.paris/assets/pdf/belib-charging-tariffs-fr-en.pdf) — Confirmer le tarif résident actuel et l’arrondi du quart d’heure lors du changement de plage.
- [Révéo](https://reveocharge.com/tarifs) — La durée est celle de la connexion. Il manque la grille locale sans trou et les seuils par station.
- [YES55](https://yes55.fr/faq) — Tarif propre à la station et au fournisseur. Arbitrer les chevauchements sur la borne.
- [MobiSDEC](https://www.sdec-energie.fr/app/uploads/2026/08/ctaf_irve_cgu_2026_projet_cs_du_24_fev_2026.pdf) — Vérifier la grille locale, les exceptions de nuit et les heures manquantes.
- [IZIVIA](https://izivia.com/installation-bornes-de-recharge/izivia-bornes-recharge-ultra-rapide-mcdonalds-france) — Pas de preuve du départ du compteur de dépassement ni du prix des autres sites IZIVIA via Electra.
- [Freshmile](https://www.freshmile.com/aide-contact?sa=X) — La documentation générale ne tranche pas les paliers ou les changements de station.
- [Enel On Your Way](https://www.enel.it/content/dam/asset/documenti/enel-x-way/tariffe-abbonamenti/enelx-piani-di-ricarica.pdf) — Pénalités limitées aux stations signalées dans l’application. Vérifier l’éligibilité de la prise, le délai et l’unité.
- [Duferco](https://dufercoenergia.com/dufercomobility/servizi-ricarica) — Tarif le plus élevé pendant la charge appliqué. Le supplément après charge reste à confirmer par station.
- [Ewiva](https://ewiva.com/comunicato_stampa/ewiva-nuove-tariffe-agosto-2026/) — Le tarif carte est documenté. La règle après recharge reste à confirmer.
- [Repower](https://www.repower.com/it/e-mobility/network-di-ricarica/repower-charging-net) — Aucune durée de franchise applicable à toutes les prises établie.
- [Free To X](https://freeto-x.it/colonnine-ricarica-auto/pagamento-con-carta-di-credito) — Montant et durée du stationnement après charge non établis pour cette prise.
- [Allego](https://www.allego.eu/overstay-fee/) — Le site indique 0,2178 GBP/min après 45 min et uniquement hors charge. Le flux par prise indique 12,96 GBP/h soit 0,216 GBP/min et un palier nul à 345 min. Confirmer montant et plafond.
- [Tesla](https://www.tesla.com/en_gb/support/charging/supercharging) — Dartford demande une preuve locale de la devise et du prix.
- [Stella](https://stellapower.eu/faq-items/connectietarief-wat-is-het) — Vérifier l’arrondi des minutes et le passage de créneau sur ce point.
- [PowerGo](https://www.powergo.es/tarifas-de-recarga-dinamicas) — Prix dynamique limité aux périodes publiées. Il manque le créneau de la simulation.
- [Powy](https://powy.energy/es/cargar-el-vehiculo/costi-di-ricarica) — Confirmer les fenêtres et la priorité de la règle de stationnement.
- [Santa Perpètua](https://www.staperpetua.cat/temes/vehicle-electric/preus-xarxa-publica-de-recarrega-de-vehicles-electrics) — La durée varie par station et par plage horaire. Vérifier l’identité exacte et la durée de stationnement.
- [ELECTROMAPS](https://www.electromaps.com/es/terms-and-conditions) — Vérifier l’arrondi au kWh au passage de créneau.
- [EDP](https://www.edpenergia.es/empresas/edp-charge) — Vérifier la date de validité et la règle applicable au changement de plage.

Pour les autres opérateurs, les sources consultées ne permettent pas de trancher le cas de la prise concernée. Les vérifications de relations IRVE dans le ZIP sont séparées des erreurs de calcul.


## Cas historiques par type

|Décision|Opérateur|EVSE|Site source|Station actuelle|
|---|---|---|---|---|
|1 · Station à confirmer|Freshmile|FRFR1ENMHX1|Crédit Agricole Friville-Escarbotin|FRFR1P1987847593722281676|
|1 · Station à confirmer|Freshmile|FRFR1ENMHX2|Crédit Agricole Friville-Escarbotin|FRFR1P1987847593722281676|
|1 · Station à confirmer|Freshmile|FRFR1ENMSQ1|Crédit Agricole Crecy-en-Ponthieu|FRFR1P4378597561132655189|
|1 · Station à confirmer|Freshmile|FRFR1ENMSQ2|Crédit Agricole Crecy-en-Ponthieu|FRFR1P4378597561132655189|
|1 · Station à confirmer|Freshmile|FRLE2ELTRZ1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELTRZ2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELTWG1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELTWG2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELVLS1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELVLS2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELWVN1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELWVN2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMEDB1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMEDB2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMGSW1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMGSW2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMHGW1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMHGW2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMHNS1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMHNS2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRS80EDUSC1|TE80 - Cayeux-sur-Mer - Rue Thiers|FRS80P5191581809659037644|
|1 · Station à confirmer|Freshmile|FRS80EDUSC2|TE80 - Cayeux-sur-Mer - Rue Thiers|FRS80P5191581809659037644|
|1 · Station à confirmer|Freshmile|FRS80EGMGK1|TE80 - Ault - Rue de la Plaine|FRS80P7825586715516071983|
|1 · Station à confirmer|Freshmile|FRS80EGMGK2|TE80 - Ault - Rue de la Plaine|FRS80P7825586715516071983|
|1 · Station à confirmer|Freshmile|FRS80EGSFC1|TE80 - Fressenneville - Tilleuls|FRS80P1811875366562126767|
|1 · Station à confirmer|Freshmile|FRS80EGSFC2|TE80 - Fressenneville - Tilleuls|FRS80P1811875366562126767|
|1 · Station à confirmer|Freshmile|FRS80EHMDB1|TE80 - Oust-Marest - Rue Adolphe Mihatseck|FRS80P6985950086597715258|
|1 · Station à confirmer|Freshmile|FRS80EHMDB2|TE80 - Oust-Marest - Rue Adolphe Mihatseck|FRS80P6985950086597715258|
|1 · Station à confirmer|Freshmile|FRS80ERLJP1|TE80 - Saint-Quentin-la-Motte-Croix - Rue Pierre Debroutelle|FRS80P8455266504736361464|
|1 · Station à confirmer|Freshmile|FRS80ERLJP2|TE80 - Saint-Quentin-la-Motte-Croix - Rue Pierre Debroutelle|FRS80P8455266504736361464|
|2 · Station et paliers|Freshmile|FRFR1EMGTC1|TotalEnergies, Saint-André|FRFR1P3286258510803398123|
|2 · Station et paliers|Freshmile|FRFR1ENQRV1|TotalEnergies, Bd Sud|FRFR1P5130590061179787406|
|2 · Station et paliers|Freshmile|FRFR1EVFHX1|TotalEnergies, Bd Sud|FRFR1P5130590061179787406|
|3 · Prix absent|Izivia|FROTHEOTHR54111|REPORAMA LES GARENNES - RANG DU FLIERS|FROTHPOTHR54111|
|3 · Prix absent|Izivia|FROTHEOTHR54112|REPORAMA LES GARENNES - RANG DU FLIERS|FROTHPOTHR54112|
|3 · Prix absent|Izivia|FROTHEOTHR54311|LES JARDINS DE LA MER - MERLIMONT|FROTHPOTHR54311|
|3 · Prix absent|Izivia|FROTHEOTHR54312|LES JARDINS DE LA MER - MERLIMONT|FROTHPOTHR54312|
|3 · Prix absent|Izivia|FROTHEOTHR54411|REPORAMA FLIERS - RANG DU FLIERS|FROTHPOTHR54411|
|3 · Prix absent|Izivia|FROTHEOTHR54412|REPORAMA FLIERS - RANG DU FLIERS|FROTHPOTHR54412|
|3 · Prix absent|Izivia|FROTHEOTHR5811|CCI - Oust Marest - Oust-Marest|FROTHPOTHR5811|
|3 · Prix absent|Izivia|FROTHEOTHR5821|CCI - Oust Marest - Oust-Marest|FROTHPOTHR5821|
|3 · Prix absent|Izivia|FROTHEOTHR5831|CCI - Oust Marest - Oust-Marest|FROTHPOTHR5831|
|3 · Prix absent|Izivia|FROTHEOTHR5841|CCI - Oust Marest - Oust-Marest|FROTHPOTHR5841|

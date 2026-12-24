# État courant TCC V9

**Relevé du 24 décembre 2026, 20 h 30 (Paris).** Ce fichier ne contient que l'état en vigueur : le remplacer à chaque transition utile, sans empiler les anciens relevés. Le journal daté est dans [HISTORY.md](HISTORY.md) ; les relevés détaillés d'octobre sont dans [l'archive](archive/CURRENT-2026-10.md). Les preuves complètes restent dans les PR, runs et reçus GitHub.

## Priorités et règles de travail

**Priorité décidée par Yassine : France, finaliser Electra eMSP, puis les CPO dont les tarifs ne sont pas à jour.** Tesla hors France est volontairement hors priorité, de même qu'un chantier dédié à IONITY hors de France.

- Chaque source doit réussir selon sa cadence ; les données vérifiées remontent automatiquement dans TCC dès la fin du lot.
- Distinguer inventaire/prises/statut, tarifs, collecte, recette et publication. Ne pas dater un ancien tarif sur une collecte de statut.
- Un petit delta d'inventaire ne bloque pas toute la source. En cas d'échec, préserver la dernière donnée valide ; ne pas inventer de prix, de statut ou de gratuité, ni supprimer une prise sur une absence isolée.
- Pas de règle TCC de fraîcheur de disponibilité à deux heures en plus de celle de la source.
- Un ID de référence sans reçu actuel ne démontre ni fraîcheur ni panne.
- Ne pas désactiver le contrôle de concurrence (CAS) à la publication. Pas de publication sans l'autorisation correspondante.

## Référence en production

Pointeur public (`current.json`, branche `v9-public-data` de Production) relu le 24/12 à 19:20 UTC : [révision ae0f0b631f7674255ee1659de24ac3711e167c8c](https://github.com/yass3705/tesla-charge-companion-production/blob/6677562efc6d0b8054921e31211206b866174fd1/current.json), manifeste SHA-256 `c04e583d58fa5316bbf9b9af4a5d8294d624b9a53eab34c145c856b4e6cb5e0a`, publiée à 18:17 UTC. Dates ci-dessous relues dans les [reçus servis](https://github.com/yass3705/tesla-charge-companion-production/blob/ae0f0b631f7674255ee1659de24ac3711e167c8c/snapshot-inputs/source-renewals.json). Recontrôler le pointeur à chaque session.

## France

**IRVE nationale** : extraction 24/12 08:54 UTC, 177 920 PDC, 53 999 stations.

### Electra eMSP (priorité 1)

- **En ligne** : 104 458 offres / 104 287 EVSE, vérifiées sur PC/mobile. Le 24/12 : 302 offres ajoutées et 23 prises existantes rétablies, dont [236 ajouts](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51615727030) et [10 rétablissements](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51623641955). Aucune nouvelle prise homogène admissible avec certitude dans le dernier audit brut.
- **Jointure** : IDs exacts normalisés, variantes documentées et historique. Station/puissance/type/ensemble complet + grille identique autorisent le prix commun, sans inférer une identité physique ni une disponibilité. Les cas multigrilles ou à frais ambigus restent à qualifier.
- **Revue hebdomadaire** : [Data Lab #480](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/480) fusionnée (`fdf9eeb`), exécutée avec la collecte du lundi 04:47 UTC, sans nouvel appel fournisseur.
- **Raccordement automatique** : [Production #298](https://github.com/yass3705/tesla-charge-companion-production/pull/298), **brouillon, non déployé**, en cours d'évolution, tête `d0863ac8` relevée le 24/12 (commit de 19:23 UTC). `7ef4390d` ajoute la rétention des offres lors d'une reconstruction globale ; `d0863ac8` ajoute un premier consommateur de la revue hebdomadaire. [CI hors ligne verte](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51652221414). Relire la PR avant toute reprise pour ne pas doubler un travail en cours.
- **Reste à faire** : relire cette rétention (identité, profil, accès et statut courants ; tarifs concurrents conservés ; aucune preuve dépassée ressuscitée) et le consommateur, confirmer la requalification sur le parent courant et le CAS à la publication, valider dans le navigateur et sur la première extraction hebdomadaire réelle. Prévoir une règle de revalorisation exacte et distincte : l'étape actuelle refuse les changements de prix non qualifiés. Ne pas modifier le moteur sans preuve.

### CPO à reprendre (priorité 2)

| Source | Dernier reçu servi | État et prochaine action |
| --- | --- | --- |
| Bump | 09/12, partiel | [220 prix équivalents confirmés et 1 tarif ajouté](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51634319712) (AVIA VOLT Couternon 0,46 €/kWh, minimum 0,50 €), testés PC/mobile. Checkpoint 139 map / 282 tarifs. Relance globale bloquée par la liaison d'entrée, sans refus fournisseur constaté : figer l'entrée officielle à la génération et prouver le lien de reprise, sans réinitialiser silencieusement. |
| Ze-Watt | 03/12, partiel | [Data Lab #481](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/481) fusionnée (`4168523`) : diagnostic partiel durable, respect des refus et des délais. À vérifier au prochain passage, mercredi 03:41 UTC ; pas encore de résultat frais. |
| IZIVIA FAST | 05/12, dernière donnée valide | Collecte brute du 23/12 : 663 fiches, grille complète avec plafond 50 €, plages et temps facturé. 117 prises manquantes proches de groupes exacts ; 2 146 génériques, dont 2 118 recoupées. [Production #297](https://github.com/yass3705/tesla-charge-companion-production/pull/297) en brouillon, [CI verte](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51636054593). Le moteur générique ne gère pas encore le plafond ni toutes les sémantiques : à confier à Codex, puis vérifier tous les scénarios sans tronquer le coût. |
| Zunder | — | Grilles par station et par heure ; 50 prises CCS 400 kW exactes à 0,70 €/kWh qualifiées, frais de stationnement bornés à résoudre. |
| Qwello | — | Collecte quotidienne active, tarif qualifié en recette seulement. |
| eTotem, Qovoltis, Freshmile | 23/12, périmètre officiel seulement | Preuves officielles de périmètre, sans nouveau montant exact. |
| Powerdot, LoadMotion, Stations-e, eborn, IONITY | aucun reçu tarifaire courant attesté | Grilles ou frais incomplets. |

Pour chacun : dater la vraie source tarifaire, relever le dernier run et le dernier reçu en ligne, corriger la cause, reconnecter l'import indépendant.

### CPO avec reçu récent

Partiel ne veut pas dire complet : vérifier l'étendue et les exécutions suivantes, sans propagation aveugle.

- **24/12** : Plenitude, Zephyre (partiel), La Borne Bleue (partiel, [collecte](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51632866273) : 552 prises avec tarifs direct et abonnement, +8 ; 25 anciennes tenues en revue, 408 ambiguës, 6 non prises en charge).
- **23/12** : Bélib, Lidl Plus, SPIE Métropolis, Atlante, DRIVECO, E55C et Electra Direct (ces quatre derniers partiels). Electra Direct : Bois-d'Arcy Smart+ à 0,34 €/kWh vérifié, correction distincte de l'eMSP.

### Electroverse France

- Journal national `fr-live-national-20261222-01`, séquence 666, 333 lots : 24 994 / 41 280 sites (60,5 %), 13 654 en file, 2 632 reports, 11 reprises. Dernière référence `a7164c3e`. 91 139 offres conservées en ligne.
- **Yassine gère lui-même la relance de collecte depuis le 24/12 midi** : ne pas intervenir sur l'accès ou le journal fournisseur, ni contacter Electroverse.
- L'intégration des lots déjà vérifiés est indépendante. Le [run 51636694562](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51636694562) a refusé la publication concurrente via CAS : refaire la qualification sur le dernier parent et éviter le chevauchement, sans retraiter les succès ni changer la cadence.

## Autres pays

- **Italie** : PUN quotidien, reçu du 24/12 partiel ([run](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51575526017)). Tarifs CPO distincts, références du 30/09 à renouveler ; reçu Atlante Italie du 23/12, partiel.
- **Allemagne** : BNetzA quotidien, reçu du 24/12 ([run](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51588044977)), registre daté du 08/12. Tarifs CPO du 05/10 à renouveler.
- **Suisse** : la référence nationale servie date du **15/10**. Continuer DIEMO ; OFEN ne remplace pas automatiquement son périmètre. Export du 17/12 en recette (11 258 correspondances, sans prix ni statuts nouveaux), exports ultérieurs vides. Qualifier les disparitions sur plusieurs exports non vides et valides ainsi que les nouveaux identifiants, puis rétablir le renouvellement complet.
- **Royaume-Uni** : GRIDSERVE, Blink, Source EV, Allego du 24/12 ; Connected Kerb du 24/12 et flux ouverts du 23/12, partiels. Ubitricity désactivée dans la publication : à confirmer ou corriger. Prix et identités ambigus conservés en revue.
- **Pays-Bas / Belgique** : reçus nationaux du 23/12 et du 20/12 ; EnergyVision BE du 23/12. Vérifier séparément dernier lot et tarification.
- **Maroc** : inventaire EVGO du 24/12, tarif manquant. L'observation utilisateur Rabat/Tanger (0,50 MAD/min de charge + 0,50 MAD/min de stationnement) n'est pas une grille nationale prouvée : pas de prix codé en dur, chercher un accès autorisé à la source officielle.
- **Espagne REVE** : quota de 5 requêtes/h, 3 tarifs puis 2 statuts, bascule à 5 statuts après les tarifs. Lots [51631420196](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51631420196) (462/466 tarifs, 308/453 statuts), puis [51641655800](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51641655800), celui servi en ligne. Runs suivants verts, dont [51651611629](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51651611629) à 19:19 UTC ; lire le reçu exact avant de donner un décompte plus récent.

## Décisions durables toujours à respecter

- **Tesla via Mac** : l'acquisition reste dans Updater Test, ne pas la migrer ni la supprimer. Présenter à Yassine la liste des fichiers avant toute suppression de workflow historique.
- **Destination** : Data Lab pour la collecte et les preuves, Production pour la construction et la publication ; Stable sert de référence et de retour arrière.
- **Libellés** : « Tarif incalculable » pour une offre identifiée non calculable, « Prix non disponible » sans offre exploitable ; aucun total incomplet au classement. Voir [la politique](../docs/v9-pricing-result-labels-policy-2026-10-10.md).
- **Direct et eMSP** restent séparés. Exception propre à E55C : grille `ROAMING_EMPS` attribuée à E55C et seule famille observée = source Direct de ce CPO, sans extension à d'autres CPO.
- **Groupe eMSP** : à défaut d'ID exact, même GPS, même type/puissance et prix homogène autorisent un prix de groupe, sans alias EVSE individuel.
- **Stationnement après charge** : sans heure de départ explicite, débranchement immédiat à la fin de la charge et zéro frais après charge.
- **Congestion Tesla** : montant conservé en information, non facturé tant que l'occupation du site n'est pas prouvée.

## Points d'octobre à reconfirmer avant de les traiter comme actuels

Derniers constats connus, non revérifiés en décembre ; détails dans [l'archive](archive/CURRENT-2026-10.md).

- Le jeton Ubitricity renvoyait un inventaire vide et le jeton Evyve des sites Blink : retours fournisseurs attendus.
- 449 EVSE Bump sans prise autorisée prouvée ; 62 sites DOT-NL sortis du flux sans remplaçant prouvé ; 857 prises GeniePoint et 672 Zest sans prix exact.
- Vélizy et La Boursidière (Electra Direct) : plusieurs grilles sans liaison tarif → EVSE.
- Les issues Data Lab #303 (REVE), #304 (IRVE France), #305 (publication) et #333 (collectes) sont encore ouvertes : vérifier ce qui reste réellement à faire avant de les clore. #302 est close.

## Prochaine reprise

1. Terminer Production #298, comme décrit plus haut.
2. Traiter les CPO français du tableau, en confiant à Codex les cas de moteur complexes.
3. À chaque transition utile, remplacer l'état ici avec preuve, état réel en ligne et prochaine action ; ajouter une entrée courte dans `HISTORY.md`.

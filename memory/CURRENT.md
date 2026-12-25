# État courant TCC V9

**Relevé du 25 décembre 2026, 0 h 45 (Paris).** Ce fichier ne contient que l'état en vigueur : le remplacer à chaque transition utile, sans empiler les anciens relevés. Le journal daté est dans [HISTORY.md](HISTORY.md) ; les relevés détaillés d'octobre sont dans [l'archive](archive/CURRENT-2026-10.md). Les preuves complètes restent dans les PR, runs et reçus GitHub.

## Priorités et règles de travail

**Priorité décidée par Yassine : France, finaliser Electra eMSP, puis les CPO dont les tarifs ne sont pas à jour.** Tesla hors France est volontairement hors priorité, de même qu'un chantier dédié à IONITY hors de France.

- Chaque source doit réussir selon sa cadence ; les données vérifiées remontent automatiquement dans TCC dès la fin du lot.
- Distinguer inventaire/prises/statut, tarifs, collecte, recette et publication. Ne pas dater un ancien tarif sur une collecte de statut.
- Un petit delta d'inventaire ne bloque pas toute la source. En cas d'échec, préserver la dernière donnée valide ; ne pas inventer de prix, de statut ou de gratuité, ni supprimer une prise sur une absence isolée.
- Pas de règle TCC de fraîcheur de disponibilité à deux heures en plus de celle de la source.
- Un ID de référence sans reçu actuel ne démontre ni fraîcheur ni panne.
- Ne pas désactiver le contrôle de concurrence (CAS) à la publication. Pas de publication sans l'autorisation correspondante.

## Référence en production

**Moteur en ligne** : `a730120a…`, déployé le 24/12 à 21:47 UTC ([run 51672669195](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51672669195), PR [#301](https://github.com/yass3705/tesla-charge-companion-production/pull/301)), identique à celui du dépôt. Référence de publication : `config/shell-only-native-release.json` ([#302](https://github.com/yass3705/tesla-charge-companion-production/pull/302)).

**Données** : lire `current.json` de la branche `v9-public-data` de Production à chaque session ; les publications s'enchaînent, une révision recopiée ici serait vite fausse. Dates ci-dessous relues dans `snapshot-inputs/source-renewals.json` le 24/12.

Le parcours navigateur des PR ignore les données publiques en direct et vérifie celles qu'il vient de construire ([#304](https://github.com/yass3705/tesla-charge-companion-production/pull/304)).

## France

**IRVE nationale** : extraction 24/12 08:54 UTC, 177 920 PDC, 53 999 stations.

### Electra eMSP (priorité 1)

- **En ligne** : 104 458 offres / 104 287 EVSE, vérifiées sur PC/mobile. Le 24/12 : 302 offres ajoutées et 23 prises existantes rétablies, dont [236 ajouts](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51615727030) et [10 rétablissements](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51623641955). Aucune nouvelle prise homogène admissible avec certitude dans le dernier audit brut.
- **Jointure** : IDs exacts normalisés, variantes documentées et historique. Station/puissance/type/ensemble complet + grille identique autorisent le prix commun, sans inférer une identité physique ni une disponibilité. Les cas multigrilles ou à frais ambigus restent à qualifier.
- **Revue hebdomadaire** : [Data Lab #480](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/480) fusionnée (`fdf9eeb`), exécutée avec la collecte du lundi 04:47 UTC, sans nouvel appel fournisseur.
- **Raccordement automatique : fusionné et actif.** [Production #298](https://github.com/yass3705/tesla-charge-companion-production/pull/298) (`4a0729c`) et [Data Lab #482](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/482) (`d874647`), CI vertes ([Production](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51652554451), [Data Lab](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51652815205)). La revue et le consommateur utilisent le même code ; sélection légère toutes les 15 minutes sans appel fournisseur, réévaluation sur le dernier parent signé, CAS et conservation des preuves lors d'une reconstruction.
- **Portée** : ajouts, rétablissements strictement identiques et nouveaux prix pure-énergie plus récents, pour une offre unique à la même identité ; pas d'écrasement d'une offre plus récente ni de disponibilité déduite. Le marqueur de revue n'est pas un reçu de fraîcheur intégrale. Aucun tarif modifié par l'activation.
- **Reste à faire** : obtenir la première preuve réelle au créneau du lundi 28/12 04:47 UTC (05:47 Paris) en vérifiant source, revue, réception, puis publication ou absence justifiée de changement. Les grilles complexes restent ouvertes. Ne pas modifier le moteur sans preuve.

### CPO à reprendre (priorité 2)

| Source | Dernier reçu servi | État et prochaine action |
| --- | --- | --- |
| Bump | 09/12, partiel | [220 prix équivalents confirmés et 1 tarif ajouté](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51634319712) (AVIA VOLT Couternon 0,46 €/kWh, minimum 0,50 €), testés PC/mobile. Checkpoint 139 map / 282 tarifs. Relance bloquée par deux défauts chez nous, sans refus fournisseur constaté : nouvelle formulation des tarifs non lue, et reprise liée à l'inventaire du jour. Correctif `b52df08` prouvé hors ligne ([51654357128](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51654357128)) et **épinglé dans `v9-scheduled.yml` le 24/12** ; première collecte réelle à vérifier au créneau `41 7 * * *` UTC suivant. Production relaie automatiquement tout lot complet. |
| Ze-Watt | 03/12, partiel | [Data Lab #481](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/481) fusionnée (`4168523`) : diagnostic partiel durable, respect des refus et des délais. À vérifier au prochain passage, mercredi 03:41 UTC ; pas encore de résultat frais. |
| IZIVIA FAST | 05/12, dernière donnée valide | Collecte brute du 23/12 : 663 fiches, grille complète avec plafond 50 €, plages et temps facturé. 117 prises manquantes proches de groupes exacts ; 2 146 génériques, dont 2 118 recoupées. [Production #297](https://github.com/yass3705/tesla-charge-companion-production/pull/297) en brouillon, [CI verte](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51636054593). Le moteur générique ne gère pas encore le plafond ni toutes les sémantiques : à confier à Codex, puis vérifier tous les scénarios sans tronquer le coût. |
| Zunder | 24/12, par station | **Remplacé et en ligne** ([#304](https://github.com/yass3705/tesla-charge-companion-production/pull/304), [run 51678842269](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51678842269)) : prix officiel de chaque station, par plage horaire, sans abonnement, Easy et Pro. France 33 stations sur 34 (594 bornes), Espagne 191 stations (1 165 bornes). Collecte à `57 7 * * *` UTC ([Data Lab #488](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/488)), publication toutes les deux heures si un nouveau relevé existe. Portugal archivé, non servi : TCC n'a pas de base de stations portugaises. Hypothèse notée dans les données : une charge à cheval sur deux plages est comptée kWh par kWh au prix de son heure, Zunder ne publiant pas la règle. |
| Qwello | — | Collecte quotidienne active, tarif qualifié en recette seulement. |
| eTotem, Qovoltis, Freshmile | 23/12, périmètre officiel seulement | Preuves officielles de périmètre, sans nouveau montant exact. |
| Tarifs directs relus | 24/12 | **Nouveau raccordement en ligne** ([Production #305](https://github.com/yass3705/tesla-charge-companion-production/pull/305), run 51684724018) : 17 909 prises avec le dernier tarif extrait pour INDIGO, eborn, Stations-e, Allego, Interparking, WAAT, Séolis, SDEY, Ouest Charge, Ubitricity, OZECAR, TE63, Greenspot, Alizé, TDE90, SIED70, SYDED, SICECO ; LoadMotion renouvelé. Contrôle toutes les deux heures. |
| Powerdot, IONITY | aucun reçu tarifaire courant attesté | IONITY : prix servis identiques à l'extraction d'octobre, environ 108 connecteurs français récents manquants. |

Pour chacun : dater la vraie source tarifaire, relever le dernier run et le dernier reçu en ligne, corriger la cause, reconnecter l'import indépendant.

### CPO avec reçu récent

Partiel ne veut pas dire complet : vérifier l'étendue et les exécutions suivantes, sans propagation aveugle.

- **24/12** : Plenitude, Zephyre (partiel), La Borne Bleue (partiel, [collecte](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51632866273) : 552 prises avec tarifs direct et abonnement, +8 ; 25 anciennes tenues en revue, 408 ambiguës, 6 non prises en charge).
- **23/12** : Bélib, Lidl Plus, SPIE Métropolis, Atlante, DRIVECO, E55C et Electra Direct (ces quatre derniers partiels). Electra Direct : Bois-d'Arcy Smart+ à 0,34 €/kWh vérifié, correction distincte de l'eMSP.

### Electroverse France

- **Cycle national terminé le 25/12 à 06 h 59 UTC** (génération `fr-live-national-20261222-01`, événement 831) : 414 lots, 37 149 / 41 280 sites vérifiés (90 %), file vide, 4 131 reports, aucun arrêt. Le run 51743409361 rend `review` : c'est la fin prévue, pas une panne. Source de vérité : `state.json` de la branche `ev-fr-national-v2/fr-live-national-20261222-01`.
- Collecteur admis `b3e79086` (`qualify/ev-fr-national-v2`). Toute modification du réducteur, de l'adaptateur, du transport ou du registre exige une ré-admission (`scripts/ev_fr_national_readmission.mjs`), une nouvelle époque dans l'admission TCC et le nouvel émetteur côté Production. Contrat : [reprise nationale](../docs/v9-rebuild/electroverse-fr-national-recovery.md).
- **Lots mixtes** : jusqu'à 5 reprises paginées et 175 à 200 sites neufs, 60 appels au plus, en série, 2 minutes au moins entre deux lots. Si les coupures à 45 s se répètent : revenir à 5 minutes en gardant les lots mixtes.
- Un arrêt transport se reprend seul par une sonde de cinq sites au plus (15 min, 1 h, 4 h) ; prouvé en réel à 21 h 06 UTC (run 51666947298, 5/5). Après trois reprises sans trois lots propres, revue obligatoire. Ne pas contacter Electroverse.
- Ne fusionner dans `main` de Data Lab que pendant un lot en vol depuis plus d'une minute, ou pendant la pause du relais : une modification juste après une réservation laisse `unresolved_reservation`, à lever à la main.
- **Intégration TCC** : automatique et indépendante, 48 lots examinés par run, un lot publié au plus, dans l'ordre chronologique. 91 249 offres en ligne à 22 h 36 UTC. Un autre écrivain actif met le lot en attente, avec requalification par le relais, au lieu de couper la chaîne ([#304](https://github.com/yass3705/tesla-charge-companion-production/pull/304)).
- **Rattachement élargi, accord de Yassine du 24/12** : six opérateurs AFIREV ajoutés ([Data Lab #486](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/486)) et préfixes Atlante `FRATL`, Révéo `FRRVE` et Road `FREFL` ([#487](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/487), [Production #303](https://github.com/yass3705/tesla-charge-companion-production/pull/303)), avec leur vrai statut AFIREV conservé. Bornes admissibles non publiées : 1 419 au lieu de 221 avec les règles d'origine. Tous les lots sont réexaminés depuis le premier ; première publication au run [51674579934](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51674579934) (+11). Les 597 bornes au seul appariement géographique restent écartées.
- **Dernier prix extrait et rapprochements, en ligne depuis le 24/12 à 23 h 40 UTC** ([Production #306](https://github.com/yass3705/tesla-charge-companion-production/pull/306), [run 51687713904](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51687713904)) : 12 722 offres servies ont pris un prix plus récent, dont 9 812 avec un prix au kWh différent ; 15 022 prises reliées en plus (9 640 par prix unique de station, 4 182 par code exact et nom confirmé, 1 200 par fin de code). Total Electroverse : 94 673 prises. Passage toutes les deux heures ; règles et exclusions dans la [SOP](../docs/france-irve-tariff-coverage-frozen-sop-v1.md).
- Offres gardées telles quelles : 4 414 dont le nouveau prix n'est pas calculable avec certitude (énergie à zéro avec prix au temps, frais non prouvés), et 43 594 dont le site n'a pas encore été relu.
- Environ 6 000 codes exacts à opérateur connu ont un prix prêt mais attendent la chaîne native, qui avance lot par lot.
- **Reports** : 4 077 `provider_site_graphql_error` (un seul essai), 53 `page_budget`, 1 `provider_page_unverified`. L'erreur touche environ 10 % des sites chez tous les opérateurs ; dans 652 appels sur 7 121, les cinq sites échouent ensemble. Le motif du fournisseur n'est pas conservé, donc ni disparition ni panne passagère n'est démontrée : ne pas remettre ces sites en file sans preuve. 7 555 offres servies viennent de ces sites et gardent leur prix de septembre ou d'octobre.
- **Prochain cycle : accord de Yassine requis** (cadence, nouvelle génération, nouvel inventaire de 568 tuiles, profil couvrant cette génération). Le réducteur ne renouvelle qu'après un état terminal, donc après résolution motivée des reports. Le prochain transport doit garder un code d'erreur issu d'une liste fermée.
- **Intégration TCC** : événement 339 sur 831 le 25/12 à 08 h 52 UTC, environ 37 événements par heure ; fin attendue vers 22 h UTC, avant l'expiration des lots (premiers vers le 29/12). Entre deux passages de `v9-ev-fr-latest-native`, une prise nouvellement intégrée peut rester aussi dans le fichier des prises reliées, au même prix (175 le 25/12) ; le passage suivant la retire. Profil valable jusqu'au 21/01/2027.

## Revue du projet du 24/12 (hors extraction Tesla)

- **Application** : plus rapide et déployée ([Production #301](https://github.com/yass3705/tesla-charge-companion-production/pull/301)). Recherche Paris 20 km sur processeur ralenti 4 fois : 23,8 s → 14,1 s ; déplacement 18,9 → 9,3 s ; résultats identiques sur 28 recherches dans 9 pays. Suite possible : découper les offres Italie (86 Mo décodés) et Suisse avec l'adaptateur existant, charger la Belgique par zone.
- **Atlante France** : prix servis conformes au site le 24/12 ; toutes les règles de lecture passent sur les pages actuelles, l'échec du collecteur est donc ailleurs (cause à lire dans le journal après #486).
- **Collectes en échec répété** : IONITY famille directe, renouvellement UK, Ubitricity GB, tarifs fixes secondaires FR, BFC, plateforme Electra, Kilowatt MA, Atlante FR. Depuis [#486](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/486), la cause enregistrée apparaît dans le journal : à lire aux prochains passages. L'ancien collecteur `FR:zunder_official` est retiré.
- **Contrôleur REVE** : une liste GitHub incohérente est relue jusqu'à trois fois avant refus ([#489](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/489)).

## Autres pays

- **Italie** : PUN quotidien, reçu du 24/12 partiel ([run](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51575526017)). Tarifs Plenitude, Enel, Duferco, Free To X et Neogy lus chaque jour sur les grilles officielles et servis depuis le 25/12 ([Production #308](https://github.com/yass3705/tesla-charge-companion-production/pull/308)). A2A, Repower, Go Electric : anciennes extractions, non revérifiées ; reçu Atlante Italie du 23/12, partiel.
- **Allemagne** : BNetzA quotidien, reçu du 24/12 ([run](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51588044977)), registre daté du 08/12. **Aucun tarif CPO allemand n’est affiché** : les 5 471 sites portent `productionRankable:false`. Prix lus le 25/12 : EnBW ad hoc AC 0,68 / DC 0,77 (stockés : 0,70 / 0,79), EWE Go 0,52 (app ; 733 sites déclarent 0,84 en paiement par carte), deer 0,49. Affichage à décider par Yassine.
- **Suisse** : la référence nationale servie date du **15/10**. Continuer DIEMO ; OFEN ne remplace pas automatiquement son périmètre. Export du 17/12 en recette (11 258 correspondances, sans prix ni statuts nouveaux), exports ultérieurs vides. Qualifier les disparitions sur plusieurs exports non vides et valides ainsi que les nouveaux identifiants, puis rétablir le renouvellement complet. Migrol, evpass, Fastned, Lidl et MOVE contrôlés chaque jour sur la grille officielle (Production #308) ; les autres réseaux gardent les extractions du 15/10. Les anciens scripts « official » suisses contiennent des prix écrits dans le code : ne pas les prendre pour une relecture.
- **Royaume-Uni** : GRIDSERVE, Blink, Source EV, Allego du 24/12 ; Connected Kerb du 24/12 et flux ouverts du 23/12, partiels. Ubitricity désactivée dans la publication : à confirmer ou corriger. Prix et identités ambigus conservés en revue.
- **Pays-Bas / Belgique** : reçus nationaux du 23/12 et du 20/12 ; EnergyVision BE du 23/12. Vérifier séparément dernier lot et tarification.
- **Maroc** : inventaire EVGO du 24/12, tarif manquant. L'observation utilisateur Rabat/Tanger (0,50 MAD/min de charge + 0,50 MAD/min de stationnement) n'est pas une grille nationale prouvée : pas de prix codé en dur, chercher un accès autorisé à la source officielle.
- **Espagne REVE** : quota de 5 requêtes/h, 3 tarifs puis 2 statuts, bascule à 5 statuts après les tarifs. Lots [51631420196](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51631420196) (462/466 tarifs, 308/453 statuts), puis [51641655800](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51641655800), puis [51651611629](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51651611629), servi en ligne (reçu du 24/12 19:20 UTC). Lire le reçu exact avant de donner un décompte plus récent.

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

1. Le 26/12 : fin de l'intégration des lots Electroverse ; premières collectes planifiées de Zunder (07:57 UTC), Bump (07:41 UTC) et des grilles officielles (04:19 UTC). GitHub lance souvent ces tâches quotidiennes environ 7 heures après l'heure prévue : une absence le matin n'est pas une panne.
2. Le 28/12, vérifier la première intégration réelle du raccordement Electra #298/#482.
3. Traiter les CPO français du tableau, en confiant à Codex les cas de moteur complexes.
4. À chaque transition utile, remplacer l'état ici avec preuve, état réel en ligne et prochaine action ; ajouter une entrée courte dans `HISTORY.md`.

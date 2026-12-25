# État courant TCC V9

**Relevé du 25 décembre 2026, 19 h 05 (Paris).** Ce fichier ne contient que l'état en vigueur : le remplacer à chaque transition utile, sans empiler les anciens relevés. Le journal daté est dans [HISTORY.md](HISTORY.md) ; les relevés détaillés d'octobre sont dans [l'archive](archive/CURRENT-2026-10.md). Les preuves complètes restent dans les PR, runs et reçus GitHub.

## Priorités et règles de travail

**Priorité décidée par Yassine : France, finaliser Electra eMSP, puis les CPO dont les tarifs ne sont pas à jour.** Tesla hors France est volontairement hors priorité.

- Chaque source doit réussir selon sa cadence ; les données vérifiées remontent automatiquement dans TCC dès la fin du lot.
- Distinguer inventaire/prises/statut, tarifs, collecte, recette et publication. Ne pas dater un ancien tarif sur une collecte de statut.
- Un petit delta d'inventaire ne bloque pas toute la source. En cas d'échec, préserver la dernière donnée valide ; ne pas inventer de prix, de statut ou de gratuité, ni supprimer une prise sur une absence isolée.
- « En ligne » ou « publié » veut dire : visible sur la page GitHub Pages que Yassine consulte. TCC est un projet personnel, sans usage commercial prévu.
- Le tarif affiché doit toujours être le dernier tarif extrait valide : une extraction plus récente que la donnée servie est un défaut à corriger, quelle que soit la source.
- Pas de règle TCC de fraîcheur de disponibilité à deux heures en plus de celle de la source.
- Un ID de référence sans reçu actuel ne démontre ni fraîcheur ni panne.
- Ne pas désactiver le contrôle de concurrence (CAS) à la publication. Pas de publication sans l'autorisation correspondante.

## Référence en production

**Moteur en ligne depuis le 25/12 à 16:39 UTC**, autorisé par Yassine : calcul des prix `4b38aa87…` (déploiement [51815792551](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51815792551), [Production #315](https://github.com/yass3705/tesla-charge-companion-production/pull/315) et [#318](https://github.com/yass3705/tesla-charge-companion-production/pull/318)). IZIVIA FAST s'arrête à 50 €, les frais IONITY à 49,98 € en France et 50,02 € en Italie. La mention « Plafond 50,00 € par session » est affichée dans le détail du tarif depuis le 25/12 à 18:00 UTC, autorisée par Yassine (préparation 51825402135, déploiement [51825602082](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51825602082), [Production #320](https://github.com/yass3705/tesla-charge-companion-production/pull/320) et [#321](https://github.com/yass3705/tesla-charge-companion-production/pull/321)) ; moteur de données actuel `fd7d9a59…`. L'intégration des prix a été vérifiée après cette mise en ligne (51825953569). Référence de publication : `config/shell-only-native-release.json`.

**Déployer un nouveau moteur** : fusionner dans `main` ; lancer `electra-direct-exact-shell-review.yml` (prépare, ne publie rien) ; puis, avec l'accord de Yassine, `electra-direct-exact-shell-deploy.yml` avec le numéro de cette préparation (`main` et les données ne doivent pas avoir bougé entre les deux) ; enfin une PR met à jour `config/shell-only-native-release.json` et l'empreinte du moteur dans `scripts/check_plenitude_deployed_engine.sh`. **Avant tout changement de `pricing-engine.js`** : ajouter aussi sa nouvelle empreinte exacte dans `scripts/ev_fr_incremental_rehearsal_v2.mjs` de Data Lab, puis pointer `national_issuer` (`scripts/ev_fr_national_auto_stage.sh` de Production) sur cette version, avec la preuve que les deux moteurs donnent les mêmes prix Electroverse ; sinon tous les lots sont mis en attente (cas du 25/12).

**Données** : lire `current.json` de la branche `v9-public-data` de Production à chaque session ; les publications s'enchaînent, une révision recopiée ici serait vite fausse. Dates ci-dessous relues dans `snapshot-inputs/source-renewals.json` le 24/12.

Le parcours navigateur des PR ignore les données publiques en direct et vérifie celles qu'il vient de construire ([#304](https://github.com/yass3705/tesla-charge-companion-production/pull/304)).

## France

**IRVE nationale** : extraction 24/12 08:54 UTC, 177 920 PDC, 53 999 stations.

### Electra eMSP (priorité 1)

- **En ligne depuis le 25/12** : 131 199 offres (+9 769 par les rapprochements), soit 73 % des 178 008 prises du registre. Source : lecture nationale complète du 25/12 (3 504 pages, 43 235 stations). Elle porte le statut « partiel » dès que quelques stations bougent pendant la lecture ; le raccordement l'accepte quand toutes les pages sont lues. `v9-electra-latest-native.yml` reprend toute collecte plus récente, toutes les trois heures.
- **Rapprochements au-delà du code exact, accord de Yassine du 25/12** : numéro de connecteur final retiré, regroupement opérateur + puissance + lieu, prix unique de station. Toujours un seul prix possible ; sinon la prise reste sans prix Electra.
- **Non relié** : environ 3 000 lieux Electra absents du registre IRVE. Les ajouter comme stations propres reste à proposer à Yassine.
- **Jointure** : IDs exacts normalisés, variantes documentées et historique. Station/puissance/type/ensemble complet + grille identique autorisent le prix commun, sans inférer une identité physique ni une disponibilité. Les cas multigrilles ou à frais ambigus restent à qualifier.
- **Revue hebdomadaire** : [Data Lab #480](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/480) fusionnée (`fdf9eeb`), exécutée avec la collecte du lundi 04:47 UTC, sans nouvel appel fournisseur.
- **Raccordement automatique : fusionné et actif.** [Production #298](https://github.com/yass3705/tesla-charge-companion-production/pull/298) (`4a0729c`) et [Data Lab #482](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/482) (`d874647`), CI vertes ([Production](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51652554451), [Data Lab](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51652815205)). La revue et le consommateur utilisent le même code ; sélection légère toutes les 15 minutes sans appel fournisseur, réévaluation sur le dernier parent signé, CAS et conservation des preuves lors d'une reconstruction.
- **Portée** : ajouts, rétablissements strictement identiques et nouveaux prix pure-énergie plus récents, pour une offre unique à la même identité ; pas d'écrasement d'une offre plus récente ni de disponibilité déduite. Le marqueur de revue n'est pas un reçu de fraîcheur intégrale. Aucun tarif modifié par l'activation.
- **Reste à faire** : obtenir la première preuve réelle au créneau du lundi 28/12 04:47 UTC (05:47 Paris) en vérifiant source, revue, réception, puis publication ou absence justifiée de changement. Les grilles complexes restent ouvertes. Ne pas modifier le moteur sans preuve.

### CPO à reprendre (priorité 2)

| Source | Dernier reçu servi | État et prochaine action |
| --- | --- | --- |
| Bump | 25/12 | **En ligne**, collecte quotidienne. |
| Ze-Watt | 25/12 | **En ligne**, collecte quotidienne, une demande lente à la fois (le site répond 429 sinon) : 664 fiches sur 664, 624 avec prix sans compte. |
| IZIVIA FAST | 25/12 | **En ligne**, 2 528 prises : 0,35 ou 0,30 €/kWh selon l'heure de branchement, puis 0,30 €/min après 60 min. Plafond de 50 € écrit dans les données (`maximumTotalEur`) ; appliqué par le moteur depuis le 25/12 à 16:39 UTC. |
| Powerdot | 25/12 | **En ligne**, 6 371 prises. |
| IONITY France | 25/12 | **En ligne**, 1 789 prises (1 674 avant) : 0,35 à 0,62 €/kWh. Depuis décembre, 0,10 €/min après 60 min pour une recharge commencée entre 6 h et 22 h, 49,98 € au plus. |
| Stations-e | 25/12 | **En ligne** : 0,59 €/kWh sans badge (0,54 affiché jusque-là), badge gratuit 0,39, Express-e et Access-e 0,29 à 0,35 ; tout kWh entamé est dû ; 0,10 €/min après 15 min de stationnement. |
| Interparking | 25/12 | **En ligne**, 956 prises : 0,50 €/kWh, 0,45 avec la Pcard gratuite. |
| Zunder | 24/12, par station | **Remplacé et en ligne** ([#304](https://github.com/yass3705/tesla-charge-companion-production/pull/304), [run 51678842269](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51678842269)) : prix officiel de chaque station, par plage horaire, sans abonnement, Easy et Pro. France 33 stations sur 34 (594 bornes), Espagne 191 stations (1 165 bornes). Collecte à `57 7 * * *` UTC ([Data Lab #488](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/488)), publication toutes les deux heures si un nouveau relevé existe. Portugal archivé, non servi : TCC n'a pas de base de stations portugaises. Hypothèse notée dans les données : une charge à cheval sur deux plages est comptée kWh par kWh au prix de son heure, Zunder ne publiant pas la règle. |
| Qwello | — | Collecte quotidienne active, tarif qualifié en recette seulement. |
| eTotem, Qovoltis, Freshmile | 23/12, périmètre officiel seulement | Preuves officielles de périmètre, sans nouveau montant exact. |
| Tarifs directs relus | 24/12 | **Raccordement en ligne** ([Production #305](https://github.com/yass3705/tesla-charge-companion-production/pull/305), run 51684724018) : 17 909 prises avec le dernier tarif extrait pour INDIGO, eborn, Stations-e, Allego, WAAT, Séolis, SDEY, Ouest Charge, Ubitricity, OZECAR, TE63, Greenspot, Alizé, TDE90, SIED70, SYDED, SICECO ; LoadMotion renouvelé. Contrôle toutes les deux heures. |

**Collectes quotidiennes** : `v9-daily-direct.yml` ([Data Lab #501](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/501), 01:13 UTC et reprise à 12:43) lit Bump, Ze-Watt, IZIVIA FAST, IONITY (quatre pays), Powerdot et les pages Interparking/Indigo/Séolis, Stations-e ; les opérateurs sont indépendants. TCC reprend toute lecture plus récente toutes les deux heures ([Production #314](https://github.com/yass3705/tesla-charge-companion-production/pull/314)).

**Collectes arrêtées le 25/12, faute de solution ou devenues inutiles** : Ubitricity Royaume-Uni (clé refusée, HTTP 401 : une nouvelle clé permettrait de reprendre), projection partagée suisse (source disparue), page Atlante France (illisible depuis le 11/12 ; les prix par prise viennent d'une autre lecture, à jour), preuve BFC (fausse alerte), anciennes tâches Bump, Ze-Watt, IZIVIA et tarif fixe France (`prior_run_identity` depuis le 09/12).

Pour chacun : dater la vraie source tarifaire, relever le dernier run et le dernier reçu en ligne, corriger la cause, reconnecter l'import indépendant.

### CPO avec reçu récent

Partiel ne veut pas dire complet : vérifier l'étendue et les exécutions suivantes, sans propagation aveugle.

- **24/12** : Plenitude, Zephyre (partiel), La Borne Bleue (partiel, [collecte](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51632866273) : 552 prises avec tarifs direct et abonnement, +8 ; 25 anciennes tenues en revue, 408 ambiguës, 6 non prises en charge).
- **23/12** : Bélib, Lidl Plus, SPIE Métropolis, Atlante, DRIVECO, E55C et Electra Direct (ces quatre derniers partiels). Electra Direct : Bois-d'Arcy Smart+ à 0,34 €/kWh vérifié, correction distincte de l'eMSP.

### Electroverse France

- **Premier passage du cycle national terminé le 25/12 à 06 h 59 UTC** (génération `fr-live-national-20261222-01`, événement 831) : 414 lots, 37 149 / 41 280 sites vérifiés (90 %), file vide, 4 131 reports, aucun arrêt. Le run 51743409361 rend `review` : c'est la fin prévue, pas une panne. Source de vérité : `state.json` de la branche `ev-fr-national-v2/fr-live-national-20261222-01`.
- Collecteur admis `6c89749e` (`qualify/ev-fr-national-v2`). Toute modification du réducteur, de l'adaptateur, du transport ou du registre exige une ré-admission (`scripts/ev_fr_national_readmission.mjs`), une nouvelle époque dans l'admission TCC et le nouvel émetteur côté Production. Contrat : [reprise nationale](../docs/v9-rebuild/electroverse-fr-national-recovery.md).
- **Lots mixtes** : jusqu'à 5 reprises paginées et 175 à 200 sites neufs, 60 appels au plus, en série, 2 minutes au moins entre deux lots. Si les coupures à 45 s se répètent : revenir à 5 minutes en gardant les lots mixtes.
- Un arrêt transport se reprend seul par une sonde de cinq sites au plus (15 min, 1 h, 4 h) ; prouvé en réel à 21 h 06 UTC (run 51666947298, 5/5). Après trois reprises sans trois lots propres, revue obligatoire. Ne pas contacter Electroverse.
- Ne fusionner dans `main` de Data Lab que pendant un lot en vol depuis plus d'une minute, ou pendant la pause du relais : une modification juste après une réservation laisse `unresolved_reservation`, à lever à la main.
- **Intégration TCC** : automatique et indépendante, 48 lots examinés par run, un lot publié au plus, dans l'ordre chronologique. 91 249 offres en ligne à 22 h 36 UTC. Un autre écrivain actif met le lot en attente, avec requalification par le relais, au lieu de couper la chaîne ([#304](https://github.com/yass3705/tesla-charge-companion-production/pull/304)).
- **Rattachement élargi, accord de Yassine du 24/12** : six opérateurs AFIREV ajoutés ([Data Lab #486](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/486)) et préfixes Atlante `FRATL`, Révéo `FRRVE` et Road `FREFL` ([#487](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/487), [Production #303](https://github.com/yass3705/tesla-charge-companion-production/pull/303)), avec leur vrai statut AFIREV conservé. Bornes admissibles non publiées : 1 419 au lieu de 221 avec les règles d'origine. Tous les lots sont réexaminés depuis le premier ; première publication au run [51674579934](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51674579934) (+11). Les 597 bornes au seul appariement géographique restent écartées.
- **Dernier prix extrait et rapprochements, en ligne depuis le 24/12 à 23 h 40 UTC** ([Production #306](https://github.com/yass3705/tesla-charge-companion-production/pull/306), [run 51687713904](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51687713904)) : 12 722 offres servies ont pris un prix plus récent, dont 9 812 avec un prix au kWh différent ; 15 022 prises reliées en plus (9 640 par prix unique de station, 4 182 par code exact et nom confirmé, 1 200 par fin de code). Total Electroverse : 94 673 prises. Passage toutes les deux heures ; règles et exclusions dans la [SOP](../docs/france-irve-tariff-coverage-frozen-sop-v1.md).
- Offres gardées telles quelles : 4 414 dont le nouveau prix n'est pas calculable avec certitude (énergie à zéro avec prix au temps, frais non prouvés), et 43 594 dont le site n'a pas encore été relu.
- Environ 6 000 codes exacts à opérateur connu ont un prix prêt mais attendent la chaîne native, qui avance lot par lot.
- **Code exact, même opérateur (25/12, [Production #322](https://github.com/yass3705/tesla-charge-companion-production/pull/322))**, demande de Yassine à partir du Lidl de Chennevières : la chaîne native exige 15 m et une seule fiche par prise, le passage complémentaire lui laissait tous les codes du même opérateur, et les 5 369 sites du tout premier relevé (22/12) n'entraient dans aucun des deux. Règles : même code complet et même opérateur à 150 m au plus ; jusqu'à 5 km seulement si commune, courant et puissance concordent ; plusieurs fiches d'une même prise comptent pour une, la lecture la plus récente fait foi ; deux prises différentes sous un même code restent en attente. Une offre sans date est plus ancienne que toute extraction ; une offre masquée n'empêche plus une liaison prouvée. **En ligne à 18:54 UTC** ([run 51832150043](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51832150043)), contrôlé sur les fichiers publiés : 115 789 prises avec un prix Electroverse visible au lieu de 94 923, 34 789 stations IRVE au lieu de 27 702, Lidl 4 261 prises au lieu de 1 549. **Prises arrêtées** (accord de Yassine du 25/12, [Production #323](https://github.com/yass3705/tesla-charge-companion-production/pull/323)) : pour un code exact, le prix lu reste affiché même si Electroverse donnait la prise hors service, bloquée, réservée ou d'état inconnu ; le statut affiché n'est pas modifié ; une prise retirée ou prévue reste sans prix. En ligne à 19:20 UTC ([run 51835266377](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51835266377)) : 121 445 prises avec un prix Electroverse, 36 292 stations IRVE, Lidl 5 507 prises sur 5 824.
- **Deux extractions par semaine, lundi et jeudi, et passe complémentaire** (demande de Yassine du 25/12 ; [Data Lab #498](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/498), Production #311). `ev-fr-national-cycle.yml` lance chaque heure ce qui manque : la génération du jour (nouvel inventaire de 568 tuiles, même règle de sélection) ou le lot laissé par un relais interrompu. Première génération : `fr-live-national-20261228-01`.
- **Passe complémentaire** : quand la file est vide, les sites en erreur sont redemandés, 200 par lot, trois essais au plus. Sur la génération en cours, 4 078 sites à reprendre ; au 25/12 à 18:02 UTC (événement 925) : 40 126 sites vérifiés sur 41 280, 1 154 reports dont 677 essayés une seule fois ; les 53 `page_budget` restent en revue (site trop grand pour cinq pages).
- **Côté TCC**, la génération est trouvée automatiquement ; la précédente complète la nouvelle jusqu'à la fin du cycle, donc les prix ne baissent pas au démarrage. L'admission de chaque génération est dérivée du manifeste revu par `manifestFor`. Une modification du collecteur en cours de cycle exige toujours une ré-admission et une époque.
- **Réexamen des lots depuis le 25/12 à 17:06 UTC** : l'intégration accepte le nouveau moteur ([Data Lab #509](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/509), [Production #319](https://github.com/yass3705/tesla-charge-companion-production/pull/319)) ; changer cette version de contrôle fait repasser tous les lots, du plus ancien au plus récent, 48 par run. Les nouveaux prix arrivent à la fin.
- **Profil d'accès** : Yassine a accepté le 25/12 de le prolonger au-delà du 21/01/2027, même identité et mêmes limites. Prêt, à activer quand la passe complémentaire rend `review` et avant lundi 28/12 00:00 UTC.
- **Prix masqués remis en ligne** : 13 938 offres cachées par une revue d'octobre et confirmées par un relevé récent au même endroit ([run 51771089529](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51771089529)) ; 81 780 offres visibles dans la base principale, 12 835 encore masquées faute de confirmation.

## Revue du projet du 24/12 (hors extraction Tesla)

- **Application** : plus rapide et déployée ([Production #301](https://github.com/yass3705/tesla-charge-companion-production/pull/301)). Recherche Paris 20 km sur processeur ralenti 4 fois : 23,8 s → 14,1 s ; déplacement 18,9 → 9,3 s ; résultats identiques sur 28 recherches dans 9 pays. Suite possible : découper les offres Italie (86 Mo décodés) et Suisse avec l'adaptateur existant, charger la Belgique par zone.
- **Collectes en échec répété** : traitées le 25/12, voir « Collectes quotidiennes » et « Collectes arrêtées ». Le renouvellement des flux britanniques échoue environ un jour sur trois sur une panne passagère : il réessaie seul après cinq minutes.
- **Contrôleur REVE** : une liste GitHub incohérente est relue jusqu'à trois fois avant refus ([#489](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/489)).

## Autres pays

- **Italie** : PUN quotidien, reçu du 24/12 partiel ([run](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51575526017)). Tarifs Plenitude, Enel, Duferco, Free To X et Neogy lus chaque jour sur les grilles officielles et servis depuis le 25/12 ([Production #308](https://github.com/yass3705/tesla-charge-companion-production/pull/308)). A2A, Repower, Go Electric : anciennes extractions, non revérifiées ; reçu Atlante Italie du 23/12, partiel.
- **Allemagne** : prix en ligne depuis le 25/12 à 10 h 56 UTC (demande de Yassine ; [Production #310](https://github.com/yass3705/tesla-charge-companion-production/pull/310), [run 51773764976](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51773764976)) : 76 211 stations dont 11 223 nouvelles, 167 591 prises identifiées, **115 033 avec un prix de paiement sans contrat**. Source : flux obligatoires AFIR de MobiData BW (neuf plateformes), relus chaque jour par `german-national-ocpi-daily.yml` ; Aral vient de sa propre page. Contrôle toutes les six heures. Sans prix : 14 338 prises dont l'opérateur ne publie rien au flux, 2 666 où la TVA n'est pas prouvée, environ 4 400 à prix variable selon l'heure ou la durée. 7 629 prix ont des frais de retard inconnus, signalés. Licences CC0 et CC BY 4.0 : citer MobiData BW / Mobilithek. **Relève élargie en ligne le 25/12** (lecture 51807939301, publication 51812235019, révision `43415a2a`, contrôle du site 51812541743) : 138 733 prises avec prix sur 179 151 affichées (115 033 sur 167 591 avant), 78 120 stations affichées. Trois flux ouverts de plus (eRound 13 089 prix, Grid & Co 2 083, Qwello sans prix) et pages officielles des opérateurs (5 969) ; 1 115 prises sans prix déclarées hors service sont masquées de la carte ; l'inventaire quotidien reconnaît ces absences ([Production #319](https://github.com/yass3705/tesla-charge-companion-production/pull/319)). Une seule lecture à la fois : le service limite le nombre de pages. Les chiffres plus anciens de cette ligne sont historiques.
- **Suisse** : en ligne depuis le 25/12 ([Production #309](https://github.com/yass3705/tesla-charge-companion-production/pull/309), run 51768828576) : 11 847 stations et 20 468 points du registre national. L'ancien fichier de swisstopo a été retiré le 16/12/2026, d'où les exports vides ; il est remplacé par l'API OCPI 2.3 de l'OFEN, même éditeur, sans compte. **Obligations** : citer la source ; un usage commercial demanderait l'accord écrit de l'OFEN, sans objet pour ce projet personnel. GOFAST, MOVE, Swisscharge et Energie 360 sont réunis sous la marque JOYA depuis le 01/10/2026.
- **IONITY hors de France** : prix du 25/12 en ligne chaque jour ([Production #316](https://github.com/yass3705/tesla-charge-companion-production/pull/316)) : Allemagne 147 stations, Royaume-Uni 992 prises, Italie 330 prises (mêmes frais d'occupation qu'en France, 50,02 € au plus).
- **Royaume-Uni** : GRIDSERVE, Blink, Source EV, Allego du 24/12 ; Connected Kerb du 24/12 et flux ouverts du 23/12, partiels. Ubitricity arrêtée (clé refusée). Prix et identités ambigus conservés en revue.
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

- Le jeton Evyve renvoyait des sites Blink : retour fournisseur attendu.
- 449 EVSE Bump sans prise autorisée prouvée ; 62 sites DOT-NL sortis du flux sans remplaçant prouvé ; 857 prises GeniePoint et 672 Zest sans prix exact.
- Vélizy et La Boursidière (Electra Direct) : plusieurs grilles sans liaison tarif → EVSE.
- Les issues Data Lab #303 (REVE), #304 (IRVE France), #305 (publication) et #333 (collectes) sont encore ouvertes : vérifier ce qui reste réellement à faire avant de les clore. #302 est close.

## Prochaine reprise

1. Le 26/12 : fin de la passe complémentaire Electroverse et de son intégration ; premier passage planifié des collectes quotidiennes, de Zunder, des grilles officielles et de l'Allemagne. GitHub lance souvent ces tâches environ 7 heures après l'heure prévue : une absence le matin n'est pas une panne. Le 28/12 : contrôler le départ automatique du premier cycle Electroverse du lundi.
2. Le 28/12, vérifier la première intégration réelle du raccordement Electra #298/#482.
3. À chaque transition utile, remplacer l'état ici avec preuve, état réel en ligne et prochaine action ; ajouter une entrée courte dans `HISTORY.md`.

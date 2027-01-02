# Journal de la mémoire technique

Entrées append-only, datées, de la plus récente à la plus ancienne, avec liens vers les documents et commits sources. L'historique exhaustif du code reste dans Git (`git log`) et dans les changelogs propres aux dépôts ; ce journal consigne les passages de relais et décisions transverses. L'état en vigueur est dans [CURRENT.md](CURRENT.md). Dans les entrées d'octobre, les mentions de `CURRENT.md` visent les relevés désormais conservés dans [l'archive](archive/CURRENT-2026-10.md).

**Format des entrées** : `YYYY-MM-DD — sujet` ; décision ou constat ; preuves et liens ; fichiers/commits concernés ; vérification ; statut de publication ; action restante. Ne jamais présenter un résultat expérimental comme déployé.


## 2027-01-02 — Syndicats d'énergie de Bourgogne-Franche-Comté : une seconde lecture

- **Constat** : les lectures de l'Yonne (SDEY) et de la Côte-d'Or (SICECO) ont échoué le 02/01, comme souvent celle de Belfort. Ni refus ni nouveau tarif : une page coupée, l'autre injoignable. [Page régionale](https://www.territoiredenergie-bourgogne-franche-comte.com/nos-offres-et-tarifs/) relue le même jour : Yonne, Côte-d'Or, Doubs, Nièvre, Haute-Saône et Belfort, mêmes prix que dans TCC.
- **Correction** : `v9-scheduled.yml` relit une seule fois, cinq minutes plus tard, ces cinq sources ; jamais après une réponse HTTP de refus. Cinq cas essayés hors ligne.

## 2027-01-02 — Royaume-Uni : les prix directs relus tous les trois jours

- **Constat** : les prix directs de Be.EV, Applegreen, Wenea, Zest (28 et 30/09) et GeniePoint (12/10) n'étaient plus relus. Wenea a depuis relevé ses prix : 0,75 → 0,79 £ jusqu'à 50 kW, 0,85 → 0,89 £ au-delà ([page officielle](https://wenea.com/uk/charging-tariffs/)). Les autres fichiers britanniques de la même époque (RAW, JOLT, 3ti, Shell, Monta, Believ, Roam…) n'apportent que des bornes sans prix.
- **Lecture** : `scripts/uk_direct_daily.py` et `uk-direct-daily.yml`, tous les trois jours. Cartes publiques et données ouvertes, sans compte ; un refus arrête l'opérateur. Premier passage : Be.EV 2 618 prises au prix, dont environ 900 prix changés (0,77 → 0,84 £, 0,87 → 0,89 ou 0,91 £), Wenea 632, Applegreen 562, GeniePoint 271. **Zest refuse (403)** : retiré de la lecture, prix du 30/09 gardés. Un fichier n'est gardé que si le compilateur de Production l'accepte avec au moins 80 % des prises au prix d'avant. Rejouée sur les anciens fichiers : mêmes bornes, mêmes prix.
- **Minuteur** : il regarde maintenant l'historique aussi loin que l'écart demandé entre deux lectures (30 h auparavant).
- **Flux ouverts britanniques** (`uk-native-renewal`, 4 échecs en 9 jours) : le journal dit désormais quel flux a échoué.
- **Registre italien** : erreur 500 du fournisseur depuis le 01/01. Une page refusée est relue en dix petites ([#625](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/625)) : 83 150 points lus sur 83 151 ([run 53277212738](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/53277212738)).
- **Publié** : publication complète [53279670298](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/53279670298), révision `70072b55` ; la lecture déclenche désormais la publication ([Production #434](https://github.com/yass3705/tesla-charge-companion-production/pull/434)). GeniePoint a refusé (403) un second passage cinq minutes après le premier : prix du 12/10 gardés, prochain essai dans trois jours.
- **Qwello Royaume-Uni retenu** : l'opérateur publie tout son réseau et ses prix sans inscription ([documentation](https://qwello.uk/hubfs/UK/Documents/Qwello%20Live%20Charge%20Point%20Data%202026.pdf)), mais pas le nombre de phases. Le prix compte 0,02 £ par minute : sans savoir si la prise donne 7 ou 22 kW, le total serait faux.

## 2027-01-02 — Electroverse France : les grands sites lus jusqu'au bout

- **Constat** : la génération du 28/12 a abandonné 86 sites faute de lire toutes leurs pages (55 de plus de 60 prises, 31 dont la réponse « autres pages » était comptée comme un échec).
- **Correction** : plan de lecture `large-v1`, déjà éprouvé à l'étranger (#597), et carré de carte presque plein redemandé en quatre. Accès, identité, secrets, rythme, limites et pauses inchangés.
- **Preuves** : les deux journaux réels (946 et 745 événements) se rejouent à l'identique ; les 855 événements signés restent liés à leur propre admission ; lecture complète simulée avec des sites de 30, 150 et 800 prises.
- **Aucune lecture lancée** : la France garde son tour dans la file, après l'Allemagne, les Pays-Bas, le Luxembourg et le Portugal.

## 2027-01-02 — Matin : Royaume-Uni Electroverse complet, South Lambeth Road

- **Lecture GB-20270101 finie** à 02:15 UTC et publiée : 36 035 → 39 765 prises avec un prix. L'Allemagne (`DE-20270101`) a repris ensuite, 10 929 sites lus sur 61 121 à 07:05 UTC.
- **South Lambeth Road (TotalEnergies, question de Yassine)** : Electroverse regroupe deux stations voisines sur une fiche, à 82 m de l'adresse. Règle `operator-place-count` ([Production #431](https://github.com/yass3705/tesla-charge-companion-production/pull/431), [#432](https://github.com/yass3705/tesla-charge-companion-production/pull/432)) ; 303 prix identiques et 0 différent sur les prises dont le code donne déjà le prix. Publié ([run 53265085060](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/53265085060)) : 0,80 £ sur `GB*BPL*E003303/4` et `E003305`. Retenu : les quatre prises de 50 kW voisines (le registre en déclare quatre, Electroverse en montre deux).
- **Publications complètes** de 00:16 et 05:21 UTC : les fichiers d'abonnements sont gardés. Electra France : la publication programmée de 02:06 a réussi.
- **Échecs de la nuit** : registre italien (HTTP 500, nouvel essai le matin) ; Freshmile, téléchargement du registre coupé. `daily_direct.py` redemande désormais un transfert coupé, jamais un refus.

## 2027-01-02 — Nuit (suite) : les abonnements vendus en France, dans tous les pays

- **Demande de Yassine** : analyser les abonnements disponibles en France, leur effet à l'étranger, et les rendre sélectionnables avec le bon calcul.
- **Lecture** ([Data Lab #620](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/620)) : la page officielle IONITY donne aussi les prix de huit autres pays (`ionity_abroad_fr`), relue chaque jour.
- **Calcul** ([Production #427](https://github.com/yass3705/tesla-charge-companion-production/pull/427)) : onze abonnements, dix pays, un fichier par pays. Le prix vient de la page du vendeur et ne se pose que sur une prise au prix direct publié à côté. 424 prix différents recalculés par le vrai moteur, minute par minute ; publication complète rejouée : fichiers gardés à l'identique.
- **Identifiants réunis** : Atlante Go (Italie), MOVE comfort (Suisse) ; cotisation Fastned Gold remplie en Suisse et au Royaume-Uni.
- **Publié** ([run 53217697321](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/53217697321), révision `bb738837`).
- **Contrôle sur le site** ([Production #428](https://github.com/yass3705/tesla-charge-companion-production/pull/428)) : abonnement coché dans huit stations de sept pays, prix attendu partout, aucun prix avant de cocher.
- **Corrigé ensuite** ([Production #429](https://github.com/yass3705/tesla-charge-companion-production/pull/429)) : la formule Atlante Go du Portugal est séparée, l'offre française ne cite que l'Espagne et l'Italie.
- **Retenus** : voir CURRENT.

## 2027-01-02 — Nuit : IONITY en France, prix Electroverse et abonnements

- **Question de Yassine** (IONITY Dijon Sud et Glanon) : pas de prix Electroverse, pas d'abonnement. Le prix Electroverse était lu, mais le registre national garde une ancienne ligne de 2023 au nom exact (`FRIONE4124`) à côté de la ligne actuelle (`FRIOYE4124xx`), et Electroverse ne donne que le numéro de la prise (`01`, `51`).
- **Nouvelle règle `station-numbers`** ([Production #424](https://github.com/yass3705/tesla-charge-companion-production/pull/424)) : le numéro est la fin d'un code national du même opérateur, au même endroit, avec le même courant et la même puissance ; deux codes et deux tiers du groupe au moins, aucune contradiction. France seulement. Simulation : 123 789 → 124 633 liens, aucun prix changé, aucun perdu. Publié ([run 53208734548](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/53208734548)).
- **Abonnements IONITY** ([Data Lab #618](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/618), [Production #425](https://github.com/yass3705/tesla-charge-companion-production/pull/425)) : application, Motion (5,99 €/mois), Power (11,99 €/mois), d'après la page officielle relue chaque jour. La grille suit le prix direct de la prise : 0,55 € → 0,52 / 0,39 / 0,31 hors autoroute ; 0,62 € → 0,59 / 0,44 / 0,35 sur autoroute. Cette seconde grille vient de la presse et disparaît si la page officielle change la sienne. Prises de 50 kW : aucun prix d'abonnement publié, rien d'écrit. Formules annuelles et anciens contrats non repris.
- **Publié à 22:30 UTC** ([run 53209363248](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/53209363248), révision `059052fe`) : 1 407 prises avec les trois prix IONITY ; 1 807 codes IONITY avec un prix Electroverse. Dijon Sud 0,35 / 0,52 €, Glanon 0,39 / 0,59 €.

## 2027-01-01 — Nuit (suite) : carte Electroverse coupée à Londres, Maroc relu chaque jour, Plenoil

- **TotalEnergies à Londres sans prix Electroverse** : le fournisseur donne 10 000 bornes au plus par carré de carte et supprime les autres sans le dire. Le carré de Londres (9/255/170) était plein : 7 487 bornes manquaient, dont tout Lambeth, Brixton et Streatham. Un carré néerlandais (9/262/168) est plein aussi. France (8 936 au maximum), Allemagne, Italie, Espagne et Suisse : aucun carré plein. [#615](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/615) : un carré d'au moins 9 500 bornes est redemandé en quatre, jusqu'à l'échelle 14 ; chaque borne du carré doit être retrouvée dans ses quarts. `widen` dans `config/ev-abroad.json` rouvre une lecture finie pour ses seules bornes manquantes ; elle reste comptée comme complète ([Production #422](https://github.com/yass3705/tesla-charge-companion-production/pull/422)). Lecture `GB-20270101` rouverte à 21:39 UTC.
- **Maroc** : Kilowatt et TotalEnergies n'étaient plus lus depuis le 19 et le 20/10, FastVolt depuis le 24/08. [#616](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/616) : `morocco-daily.yml` et `scripts/morocco/daily.py`, une fois par jour (03:27 UTC), mêmes accès publics, un réseau refusé ou trop court garde son dernier fichier ; tarif FastVolt comparé chaque jour à sa page d'aide. Première lecture ([run 53202816939](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/53202816939)) : FastVolt 97 bornes, 2,50 et 0,50 MAD/min confirmés ; Kilowatt 43 → 39 stations (3 nouvelles, 7 retirées) ; TotalEnergies 18 stations ; aucun prix changé. Publiée ([run 53203252965](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/53203252965), révision `4f63910c`). [Production #423](https://github.com/yass3705/tesla-charge-companion-production/pull/423) : publication après cette lecture, alerte au-delà de 4 jours.
- **Plenoil (Espagne)** : normal sans prix. Electra n'a aucune station Plenoil dans sa liste du 28/12 ; Electroverse en a environ 40 (« Plenergy ») sans prix pour la charge rapide, aucune à Vigo.

## 2027-01-01 — Nuit : prix Electroverse non reliés hors de France, prises de 22 kW italiennes

- **Question de Yassine** (six bornes sans prix Electroverse, Manchester et île d'Elbe) : le prix existait, le rapprochement ne le voyait pas. [Production #419](https://github.com/yass3705/tesla-charge-companion-production/pull/419) ajoute `scripts/ev_abroad_place.mjs` après les règles françaises, inchangées : même code après le préfixe de l'opérateur (`H000196-3` = `IT*PLN*EH000196*3`), prises nommées une par une (`BEEVR0023-1`), prix unique de l'opérateur sur place (préfixe du code admis comme preuve de l'opérateur), fiche en service à la place de la fiche abandonnée. Une borne à deux courants reçoit un prix par courant (`connectorKinds`). Vérifié en cachant les liens existants : même prix dans plus de 99,9 % des cas ; aucune prise ne perd son prix.
- **Un pays n'est recalculé que si sa lecture ou sa liste de bornes change** : après un changement de règle, augmenter la version de `LANE` dans `stage_ev_abroad.py` ([#421](https://github.com/yass3705/tesla-charge-companion-production/pull/421), `ev_abroad_v2`).
- **Publié à 21:01 UTC** ([run 53198709674](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/53198709674), révision `fdad375c`), prises avant → après : Italie 41 380 → 65 963, Belgique 41 183 → 47 262, Royaume-Uni 33 172 → 36 035, Espagne 16 214 → 16 711, Suisse 14 879 → 15 227. Les six bornes ont leur prix.
- **Italie, « DC » à tort** ([#420](https://github.com/yass3705/tesla-charge-companion-production/pull/420)) : le registre déclare en continu environ 21 000 prises Type 2 de 22 kW (15 743 sur 15 747 sont alternatives chez Electroverse). 2 861 prises Plenitude portaient le prix rapide (0,90 ou 0,85 €) au lieu de 0,65 € ; corrigé, et 1 275 autres ont désormais un prix ([run 53198042809](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/53198042809)). Leur statut du jour était toujours refusé, d'où « Statut relevé le 30/08 » : type et statut se corrigent à la prochaine lecture réussie du registre italien.
- **Be.EV** : adresse affichée « [object Object] » sur 600 stations ; corrigée dans `compile_uk_direct_batch.py` (#421). [#613](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/613) visait le mauvais fichier : annulé.
- **Constat ouvert** : les prix directs britanniques de `config/uk-direct-last-good.json` (Be.EV, Osprey, Wenea, GeniePoint, Shell, Zest…) viennent de lectures du 28/09 au 19/10, sans relecture régulière pour la plupart.

## 2027-01-01 — Soir : Electroverse Royaume-Uni publié, Mac éteint pendant l'essai Tesla

- **Electroverse Royaume-Uni** : lecture `GB-20270101` finie à 19:59 UTC sans arrêt, publiée à 20:02 UTC ([run 53191674667](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/53191674667)) : 18 962 sites sur 19 101, 33 172 prises, 9 735 offres, aucun tarif incalculable. Contrôle du site public vert ([run 53192006821](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/53192006821)). L'Allemagne a suivi (`DE-20270101`, 61 121 sites).
- **Tesla Allemagne** : l'essai unique a démarré à 20:02 UTC, le Mac s'est éteint en route. Exécution annulée à 20:24 UTC ; rien n'est publié, les prix du 10/10 restent affichés. Nouvel essai seulement à la demande de Yassine.

## 2027-01-01 — Après-midi : Electra France accepte la lecture nationale de la chaîne

- Une publication « Electra FR recurring exact tariff integration » a échoué à 13:02 UTC (« national run ») : elle exigeait encore une liste nationale française lancée par l'horaire de GitHub, alors que la chaîne quotidienne la lance depuis le 31/12. Aucun prix n'a changé. Corrigé par [Production #418](https://github.com/yass3705/tesla-charge-companion-production/pull/418) : même règle que les autres publications (`native_start`), une lecture lancée à la main reste refusée.
- La relecture Electra du lundi (`v9-scheduled.yml`, horaire `47 4 * * 1`) utilise la même règle à une version fixe de Production : version passée à `eff6ee82`. Sans cela, elle aurait échoué le 04/01. Les autres contrôles « horaire seulement » (Atlante, Belib, Electric 55) portent sur des lectures toujours lancées par l'horaire de GitHub : rien à changer.

## 2027-01-01 — Fin de matinée : secondes lectures, réveil du registre espagnol
- **Reconstruction complète réussie** (run 53115979470, 09:0x UTC, puis 53122267963) après [Production #415](https://github.com/yass3705/tesla-charge-companion-production/pull/415) et [#416](https://github.com/yass3705/tesla-charge-companion-production/pull/416) : tant que REVE est arrêté, les offres espagnoles déjà publiées servent de base, et la dernière lecture vérifiée est retenue. Contrôle du site 53116516146 réussi, aucune donnée en retard.
- **Grilles officielles** : seconde lecture réussie (run 53134007078, 11:51 UTC). Sept non lues, dernier prix connu gardé : sites qui ne répondent pas (atlante_pt, larecharge_fr, simone_fr, ccvba_fr, wiiiz_fr, passpass_fr) et Mont-Saint-Michel, dont la page a seulement changé une majuscule (« prise type 2 »). Les phrases sont désormais comparées sans tenir compte des majuscules, pour tous les réseaux publics français.
- **Italie (PUN)** : seconde lecture en échec à 11:47 UTC, même erreur 500 du serveur. Dernière liste réussie le 31/12 à 12:20 UTC. Prochaine lecture le 02/01.
- **REVE** : première reprise (53115149413, 08:49 UTC) encore en échec. Le passage de 11:27 (53131912650) n'a rien demandé : la pause de trois heures n'était pas finie. Le contrôleur ne se réveillait qu'aux horaires GitHub, 2 à 4 fois par jour ; la minuterie des lectures le réveille maintenant chaque heure, seulement si la chaîne du registre est arrêtée. Quotas et pauses inchangés.
- **REVE reparti** à 12:02 UTC (run 53135577092, page 361 relue) ; la chaîne horaire s'est réarmée seule (minuterie 53135802586).
- **Grilles du 01/01 publiées** à 12:17 UTC (run 53136923349). Aral affiche 0,76 / 0,66 / 0,56 €/kWh. Sa page montre désormais la nouvelle grille puis l'ancienne « gültig bis zum 31.12.2026 » : lecteur adapté.
- **Espagne** : sans REVE, la reconstruction complète calait les prix Acciona et Eranovum sur la liste de stations de septembre ; 73 prises publiées ont perdu leur prix de 09:00 à 12:17 UTC. Corrigé dans Production : les stations réellement publiées servent de base.
- **Tesla Allemagne** : essai unique lancé à 09:00 UTC (run 53116465077), en attente du Mac.

## 2027-01-01 — Première nuit des deux chaînes
- **Publications** : chaîne vivante toute la nuit, un passage toutes les 15 à 20 minutes ; Zéphyre publié à 01:56 UTC ; prix des opérateurs français lus à 04:05, publiés à 04:42 UTC.
- **Lectures** : parties avec 2 à 4 heures de retard, car leur réveil dépendait de la chaîne espagnole (REVE), arrêtée à 00:24 UTC par une erreur du fournisseur. Minuterie propre ajoutée : `daily-readings-timer.yml` (62 minutes, sans machine). Un second essai trois heures après un échec pour Italie, Allemagne et grilles officielles (`retryHours`).
- **REVE** : lectures 53061804426 et 53078628963 en échec, cause : erreur 504 du serveur à la page 361 des tarifs. La reprise prévue n'avait jamais été branchée : chaque passage recopiait l'échec. Branchée : même page redemandée après une heure, puis 3 h et 12 h, puis revue (`scripts/reve_transient_retry.py`). Aucun refus n'est redemandé.
- **Reconstruction complète de 05:05 UTC en échec** : sans REVE, elle reprend les anciennes offres espagnoles de septembre, dont les règles ne portent pas `scope` ; la carte Repsol s'arrêtait. Corrigé dans [Production #415](https://github.com/yass3705/tesla-charge-companion-production/pull/415).
- **Grilles officielles du 01/01 non lues au premier passage** : un test lisait la page de La Borne Bleue à la date du jour et sa phrase de 2026 n'était plus lue à partir du 01/01. Test corrigé, le lecteur était juste.
- **Italie (PUN)** : erreur 500 du registre à 08:05 UTC. **Royaume-Uni (flux ouverts)** : échec à 04:05 UTC, flux déjà connu comme instable.
- **Electroverse** : Italie finie à 01:00 UTC (26 013 sites lus sur 26 175), Espagne à 07:11 UTC (9 639 sur 10 390), toutes deux publiées ; Royaume-Uni en cours.

## 2026-12-31 — Publications lancées par une chaîne (accord de Yassine)
- Constat : GitHub ne lance chaque publication programmée que 2 à 4 fois par jour, quelle que soit la fréquence demandée. Une lecture faite à l'heure pouvait donc attendre 8 heures.
- [Production #414](https://github.com/yass3705/tesla-charge-companion-production/pull/414) : `publication-chain.yml`, un passage, 15 minutes d'attente sans machine (environnement `reve-spain-delta-wait`), puis le suivant. Seules les publications dont une lecture s'est terminée depuis leur dernier succès partent, une par une.
- Premiers passages (runs 53050014100 et 53053696627) : Allemagne, national Italie/Allemagne et Electric 55 passées ; Bump annulée par une salve d'horaires GitHub, puis refaite toute seule au passage suivant ; Zéphyre arrêté par une liste d'archives GitHub momentanément incomplète (liste de nouveau complète à 23:15 UTC), nouvel essai trois heures après.
- Départ des lectures par la chaîne vérifié : réveil sans intervention à 20:04 UTC ; prix des opérateurs français lus à 18:41 UTC, publiés vers 19:00 UTC ; La Borne Bleue relue à 18:26 UTC, présente dans les données publiées.
- À contrôler le 01/01 : lectures de la nuit parties près de leur heure, chaîne toujours vivante, Zéphyre publié.

## 2026-12-31 — Lectures quotidiennes lancées par la chaîne continue
- Mesure du 28 au 31/12 : 39 départs quotidiens avec 3 h 30 à 10 h 45 de retard (médiane 7 h 50) ; 279 départs sur environ 6 900 prévus pour les tâches horaires ou plus fréquentes.
- Luxembourg et Portugal (`open-national-daily.yml`) gardent leur horaire GitHub pour l'instant : le portail luxembourgeois ne répond plus depuis 16:50 UTC (cinq essais jusqu'à 18:19), et la lecture d'essai exigée pour toucher ce fichier échoue. À rattacher à la chaîne quand il répond.
- Nouvelle tâche `daily-readings.yml` : 23 groupes de lectures, chacun une fois par jour à son heure. Horaires propres retirés de ces lectures, départ à la main toujours refusé là où il l'était (Qwello, Wirelane, lecteurs figés).
- Test `tests/test_daily_readings.py` : pour chaque heure, le départ par la tâche ouvre exactement les mêmes lectures que l'ancien horaire.
- Tâches prévues plusieurs fois par heure : une fois par heure (16 dans Production, 5 dans le Data Lab).

## 2026-12-31 — Contrôle des tâches programmées du 28 au 31/12
- Environ 2 700 exécutions relues dans les trois dépôts : presque toutes réussies, reconstruction complète des données 8 fois sur 8. Les échecs ponctuels (REVE, relais français, Electra, lectures groupées) ont tous été suivis d'une réussite.
- Alerte de `live-site-prices.yml` à 13:31 UTC : liste belge du 27/12, au-delà des 4 jours admis. La lecture était hebdomadaire ; elle devient quotidienne.
- Zunder : échec réseau du 30/12 (« transport »), relancé à la main le 31/12 (run 52991429094).
- Belfort (`FR:tde90_belfort`) : une lecture sur deux échoue parce que les pages régionales ne sont pas reconnues ce jour-là. Dernière lecture réussie le 27/12 ; prix relus à la main le 31/12 sur les deux pages officielles, identiques. Cause exacte non établie.
- Tesla Allemagne : trois nouveaux refus dès la première page (13:04, 13:09, 13:11 UTC). Un seul essai prévu le 01/01 à 09:00 UTC.

## 2026-12-31 — Tesla : l'Allemagne refusée après une heure ; défaut de reprise corrigé
- Lecture 52945527152 : 10 groupes sur 34 lus de 10:09 à 11:12 UTC, puis page de refus ; arrêt immédiat, rien publié.
- Défaut trouvé avant toute relance : seuls 3 groupes étaient annoncés comme restants. Les 21 autres avaient encore leurs pages d'octobre sur le Mac et comptaient comme faits ; une reprise aurait publié des prix d'octobre à la date du jour. Corrigé pour tous les pays et testé (`reading_began`, `from_earlier_reading` dans `lot_scan.py`) ; la date d'un pays vient maintenant de sa page la plus ancienne.
- Rythme de l'Allemagne ramené à 70 à 80 s entre deux pages.

## 2026-12-31 — Tesla : Belgique publiée, Allemagne lancée, horaires en ligne
- Clé renouvelée par Yassine, vérifiée en écriture et en lecture. Belgique reprise depuis les pages gardées sur le Mac : 27 prix et 27 horaires lus, aucun changement depuis le 15/12, publiée puis importée dans le Data Lab (run 52945371937). Seul écart, non appliqué : la position de Mons, à environ 90 mètres.
- Allemagne passée au même réglage (un Firefox, 20 à 25 s, arrêt au premier refus) et lancée à 10:09 UTC.
- Page des horaires Tesla mise en ligne avec l'accord de Yassine ; horaires lus sur les fiches de Carpiquet et de Sarrebruck.

## 2026-12-31 — Tesla : Belgique lue en 16 minutes, clé de publication refusée ; horaires d'ouverture
- Relancé à 09:22 UTC après vérification à la main par Yassine : 27 stations sur 27, aucun refus, 16 minutes. L'étape suivante a échoué : GitHub refuse `PRODUCTION_REPO_TOKEN` (401), confirmé par `check-tesla-datalab-transport.yml` (réussi le 15/10). Rien n'est publié ; les pages lues restent sur le Mac.
- Programme du Mac : la clé est essayée avant d'ouvrir Tesla, pour ne plus découvrir le refus après la lecture.
- Question de Yassine sur les horaires : lus à chaque passage, mais jamais appliqués aux stations déjà connues, et jamais montrés sur les fiches (« Horaires non précisés » en France). Les deux sont corrigés et testés ; la page n'est pas encore en ligne. Deux stations notées 24 h/24 ont d'autres horaires dans les données copiées de Tesla : Le Mans (rue des Frères Voisin) et Leicester.

## 2026-12-31 — Tesla : une station fermée quitte TCC
- Remarque de Yassine : Tesla peut fermer une station. Avant, elle était encore demandée pendant deux lectures, pouvait retenir tout son pays si sa page ne s'ouvrait plus, puis restait dans TCC pour toujours avec son dernier prix.
- Règle : la liste du pays lue au début fait foi. Programme du Mac (`inventory_filter.py`, `exporter_v6.py`, `lot_publish.py`, `dispatch_v9_preview.py`) et import (`import_tesla_mac_ingress.py`) corrigés et testés. Protections gardées : plafond de 5 % par pays, aucune autre station ni aucun autre pays touché, chaque fermeture nommée et vérifiée deux fois.
- Au 31/12, aucune station à retirer : les 1 188 stations de TCC sont toutes dans les dernières listes lues.

## 2026-12-31 — Essai Tesla sur la Belgique : refusé par Tesla dès la première page
- Premier départ à 09:14 UTC : Firefox s'est refermé seul au démarrage, aucune page ouverte. Second départ à 09:17 UTC : Tesla a refusé la liste des stations belges (« access denied »). Une seule page demandée en tout : le nouveau rythme n'est pas en cause. Rien lu, rien publié.
- Arrêt des essais : un refus ne se contourne pas. En attente d'une vérification à la main par Yassine sur son Mac.

## 2026-12-31 — Grilles officielles des opérateurs : lecture quotidienne trop longue corrigée ; Belgique Electroverse finie
- La lecture du 30/12 (`official-tariff-cards-daily.yml`, run 52745075881) a été coupée à 25 minutes et n'a rien enregistré ; celle du 29/12 avait pris 24 minutes. Cause : 128 grilles lues l'une après l'autre, et trois essais espacés pour chaque site en panne ou qui refuse. Les prix servis sont restés ceux du 28 et du 29/12.
- Correction dans `scripts/official_tariff_cards.py` : huit sites lus côte à côte, toujours une seule demande à la fois et la même pause sur chaque site ; un refus (401, 403, 404, 410) n'est plus redemandé ; après 15 minutes aucune nouvelle grille n'est commencée et ce qui est lu est toujours enregistré. Une grille non lue garde sa dernière lecture, comme avant.
- Electroverse Belgique : 21 776 sites sur 21 959, 41 194 prises publiées (`wholeReading: true`), visibles sur le site (contrôle 52936300971, Bruxelles). Grands sites lus jusqu'au bout : jusqu'à 334 prises, sans doublon.

## 2026-12-31 — Electroverse : grands sites lus jusqu'au bout ; Suisse publiée

- **Suisse finie** le 30/12 à 09:25 UTC et publiée : 5 461 sites sur 5 500, prix pour 14 877 prises dans 7 818 stations.
- **Belgique** : 21 959 sites, environ 1 500 par heure. Trois épisodes de pause le 30/12, tous dus à des requêtes sans réponse du fournisseur ; reprise à la fin de chaque pause, comme prévu par [#596](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/596).
- **Constat** : les sites de plus de 60 prises étaient abandonnés après cinq pages (74 en Belgique, 8 en Suisse, 55 en France), et 19 autres (31 en France) l'étaient parce que « il reste des pages » comptait comme un échec. La fin d'un pays ne lisait que cinq grands sites par lot.
- **Correctif hors de France** : `tail` rappelle le lecteur approuvé à partir de la dernière page, jusqu'à 60 appels par lot. Cadence, pauses, limite de 60 appels et arrêt sur refus inchangés. Une lecture déjà commencée reprend ses grands sites (`reopened`). 17 tests sur 17.
- **IZIVIA** : dernières prises publiées le 30/12 à 20:26 UTC, 7 153 → 7 195.
- **Horaires Lidl** : correction vérifiée dans les données publiques pour Saint-Cyr-l'École.

## 2026-12-30 — Electroverse : France finie, reprise plus rapide après une coupure

- **France** : `fr-live-national-20261228-01` finie à 04:44 UTC, 41 155 sites lus sur 41 297, passe complémentaire comprise (3 414 sites repris en cinq heures, 142 sans réponse exploitable).
- **Suisse** : reprise seule à 05:46 UTC, 2 695 → 4 212 sites sur 5 500 à 07:43. Constat : deux requêtes restées sans réponse 45 secondes ont chacune demandé une pause de 15 minutes, mais la chaîne attendait ensuite le réveil horaire, soit une heure ou plus perdue à chaque fois.
- **Correctif** : `handover` dans `scripts/ev_abroad.mjs` et le relais de `ev-abroad.yml` attendent la fin exacte de la pause, une heure au plus, puis repartent. Pauses, cadence et arrêt sur refus inchangés. 14 tests sur 14.
- **Essai Tesla belge** : reporté au 31/12 à la demande de Yassine ; l'ancienne demande est annulée.

## 2026-12-29 — Carte IZIVIA : prix par borne et par type de pass

- **Question de Yassine** : pourquoi « IZIVIA MAX - Grand Frais - Laxou » n'a pas de tarif direct. Le lecteur ne prenait que le prix valable pour tout le lieu ; la carte écrit un prix par borne quand les puissances diffèrent, et un prix par type de pass à Mulhouse et Limoges. 332 lieux passaient pour muets.
- **Lecture** ([#594](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/594)) : les trois écritures sont lues, jamais un prix réservé aux abonnés ; une quatrième serait comptée à part. Run [52626451622](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/52626451622) : 92 lieux par borne, 5 lieux restent sans prix.
- **Attribution** ([Production #409](https://github.com/yass3705/tesla-charge-companion-production/pull/409)) : la carte nomme les bornes par un numéro absent du registre ; le prix va à une puissance seulement sur preuve. Toutes les stations Grand Frais au nombre de bornes inégal donnent 0,54 € en 150 kW et 0,35 € en 22 kW.
- **Publié et vérifié** : run [52628540046](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52628540046), révision `96aeb776` : 6 155 → 7 153 prises (304 stations gagnent un prix), aucun prix perdu ni modifié. Visite du site réussie avec Laxou.
- **Reste** : [Production #410](https://github.com/yass3705/tesla-charge-companion-production/pull/410) ajoute environ 40 prises ; elles seront publiées avec la prochaine lecture, celle du 30/12 à 01:13 UTC.

## 2026-12-29 — Tesla : alerte quotidienne en service, lecture rapide prête pour l'essai belge

- **Accord de Yassine** : « Oui pour tout, commence l'essai sur la Belgique ».
- **Alerte** ([#591](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/591)) : `scripts/tesla_price_watch.py`. Premier passage le 29/12, run [52608857939](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/52608857939), réussi : France 274 lieux dont 272 reliés, Allemagne 335 dont 328, Pays-Bas 56 sur 56. Tout relire en Allemagne, Espagne, Italie, Royaume-Uni et Suisse (vague du 06/11, lectures du 8 au 10/10) ; rien ailleurs. Les Pays-Bas ne donnent pas de date utilisable : seul un changement vu d'un jour à l'autre compte. Le registre français place Val-de-Meuse à de mauvaises coordonnées (longitude égale à la latitude).
- **Lecture du Mac** : navigateur gardé ouvert, pause de 20 à 25 s pour la Belgique seulement, arrêt au premier refus, relecture limitée aux stations signalées (au choix). Testé avec un faux navigateur ; aucune mesure réelle encore. L'essai belge attend le Mac.
- **Page** : libellé Tesla corrigé, déploiement [52607931062](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52607931062), visite du site réussie ([52608212636](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52608212636)). Retrait de SuC Tracker terminé dans les trois dépôts.

## 2026-12-29 — SuC Tracker retiré du projet

- **Demande de Yassine**, après la recherche ci-dessous : fichier chiffré et autorisation de l'auteur nécessaire.
- **Production** ([#406](https://github.com/yass3705/tesla-charge-companion-production/pull/406)) : la reconstruction prend les prix Tesla dans la seule lecture du Mac ; le choix « Mac récent, sinon SuC » n'existe plus. Fait avant Data Lab : la reconstruction de nuit utilise d'anciens scripts sur la version du jour de Data Lab et aurait échoué sans ces fichiers.
- **Publié et vérifié** : run [52597595090](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52597595090), révision `8b8a19f4`. Fichier Tesla servi identique, octet pour octet, au catalogue du Mac (1 188 stations). SuC Tracker ne servait que l'Espagne (105 stations) ; prix identiques à chaque minute de la journée avant et après.
- **Data Lab** : données, lecteur, comparaison, tests, notice et les deux audits d'octobre fondés dessus supprimés. Les documents datés d'octobre et l'historique Git gardent leurs mentions.

## 2026-12-29 — Tesla : recherche de sources pour raccourcir la lecture du Mac

- **Demande de Yassine** : aller plus vite que l'ouverture de chaque page (environ 7 h pour la France). Recherche et essais en lecture seule, runs [52587183009](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/52587183009) et [52587589906](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/52587589906). Rien de branché.
- **Prix officiels Tesla, avec horaires et date de changement** : France, fichier QualiCharge déjà lu chaque jour (273 stations sur 284, prise par prise) ; Allemagne, Mobilithek `AFIR-recharging-stat-Tesla`, licence CC0 (offre 953828817873125376, 335 stations) ; Pays-Bas, NDW, `party_id` TSL (56 stations). Espagne : prix Tesla dans REVE, sans date relevée. Rien pour la Belgique (lecture du 30/09) ni la Suisse ; Italie et Royaume-Uni : aucun prix public trouvé.
- **C'est le prix des autres voitures, pas celui des propriétaires de Tesla** : jamais égal au prix lu par le Mac. Le rapport varie de 0,68 à 0,76 selon la station : ne pas en déduire un prix.
- **Il signale les changements** : relevé SuC du 9/10, les deux prix changent le même jour dans environ 98 % des stations, mêmes horaires dans 1 177 sur 1 178. France depuis le 9/10 : 264 stations signalées, 245 avec un prix propriétaire changé ; 7 changements non signalés sur 252, presque tous d'un ou deux centimes.
- **Les changements arrivent par vagues** : 24/09 le même jour dans dix pays, puis 05/11 (268 listes françaises, 206 allemandes sur 208) ; une seule liste française depuis.
- **SuC Tracker** : lecture arrêtée le 28/10 avec les anciens workflows, dernier relevé 09/10. Le fichier est maintenant chiffré et la page Imprint demande une autorisation pour réutiliser les données : ne pas contourner.
- **À corriger** : prix Tesla servis en Allemagne, Espagne, Italie, Royaume-Uni et Suisse lus du 8 au 10/10, donc avant la vague du 05/11.
- tesla.com : `robots.txt` demande 10 s entre deux pages ; ses conditions interdisent l'extraction de données. L'API officielle ne donne que l'historique de charge du compte.

## 2026-12-29 — Carte IZIVIA : Q-Park, IKEA, Unibail et Système U ont leurs prix

- Lecture complète de la carte (1 404 stations, sans demande de ralentir), puis lecteur de phrases étendu (Production #405, publication 52519754435) : 2 281 → 6 155 prises, aucune perdue, aucun prix déjà servi modifié.
- Pas de changement du moteur : forfait de nuit écrit avec `minimumSessionEur`, ce qui empêche aussi de découper une charge à cheval sur deux périodes. Un « 2€/h » seul reste sans prix : rien ne dit s'il compte la charge ou le temps branché.

## 2026-12-29 — Noms affichés en ligne ; prix Endesa masqués ; horaires français visibles

- Page des noms lisibles en ligne à 10:43 UTC (Production #402, déploiement 52503427985, contrôle du site 52503706774).
- 501 prises Endesa à 0,1089 €/kWh masquées après accord de Yassine (Production #403, publication 52504203534) : prix contredit par la grille officielle. Ne pas généraliser aux autres prix bas : mairies et petits exploitants peuvent vraiment les pratiquer.
- Horaires français publiés avec le registre du 29/12 (52494109405) : 2 712 stations avec des horaires limités. Contrôle : 23 magasins Lidl avaient un lundi court et un dimanche complet. Erreur du registre, prouvée par les horaires publics de Saint-Cyr-l'École et Tourcoing ; corrigée par `lidl_week`, limité à cette forme et à Lidl.

## 2026-12-29 — Espagne : liste des lieux renouvelée, EDP a ses prix ; noms affichés revus

- **Espagne en ligne** (données) : lecture complète finie à 09:13 UTC, publication [52489402945](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52489402945) à 09:18, puis Zunder 52489730231, cartes officielles 52489888545, Electra 52490494810. 6 378 codes ajoutés, 3 935 partis, 5 443 prix ajoutés (EDP 1 174, Eranovum 887, Endesa 775, Iberdrola 559). Vérifié dans les fichiers publiés (`14e975e0`) : EDP 1 188 points avec prix direct sur 1 236 ; 11 313 stations avec horaires, dont 1 816 pas toujours ouvertes.
- **Noms** ([Production #402](https://github.com/yass3705/tesla-charge-companion-production/pull/402)), mesurés sur 313 895 lieux : titres faits d'une clé de registre 1 099 → 0, d'un numéro seul 1 159 → 13, tout en capitales 18 451 → 100, code de prise 254 → 6. Mise en ligne de la page : accord de Yassine attendu.

## 2026-12-29 — Minuteur REVE : ne s'arrête plus sur une lecture vide

- Constat : la chaîne horaire du registre espagnol s'est arrêtée à 04:38 UTC (et de 22:56 à 02:25). Une lecture planifiée sans aucun appel (quota fermé) s'était glissée entre la lecture attendue et la suivante ; le minuteur refusait le successeur. Comme il réveille aussi la liste des lieux et Electroverse hors de France, tout attendait le prochain déclenchement GitHub.
- `successor` (`scripts/reve_chain.py`) suit maintenant la chaîne des reçus, chaque lecture vide étant prouvée identique à la précédente ; sinon refus, comme avant. Test avec contrôles négatifs. Chaîne relancée à la main à 07:03 UTC.

## 2026-12-28 — Recherche des deux côtés d'une frontière en ligne

- **Accord de Yassine**, page en ligne à 23:42 UTC : déploiement 52410517565, contrôle du site 52410675571 (Genève, Annemasse, Tarifa, Strasbourg, Bâle, Luxembourg, Monaco), aucune donnée manquante.

## 2026-12-28 — Monnaies en ligne ; recherche des deux côtés d'une frontière prête

- **Accord de Yassine** : mettre en ligne la page des monnaies, puis préparer la recherche transfrontalière.
- **Page en ligne** à 23:18 UTC : déploiement 52406960193, contrôle du site 52407154943 (Genève, Annemasse, Tarifa).
- **Recherche transfrontalière** ([#399](https://github.com/yass3705/tesla-charge-companion-production/pull/399)) : chaque pays garde ses sources, règles et tarifs ; seul le classement est commun ; moteur inchangé.
- **Mesuré avec les vraies données, première page de résultats** : depuis Genève, 140 stations françaises hors Tesla (aucune avant) ; depuis Annemasse, 14 suisses hors Tesla (aucune avant). Aussi vérifiés : Strasbourg, Bâle, Luxembourg, Monaco.
- **Statut** : mise en ligne de #399 soumise à l'accord de Yassine.

## 2026-12-28 — Montants dans la monnaie du pays de la borne

- **Signalé par Yassine** : borne française en francs suisses depuis Genève ; Tesla Tanger en euros depuis Tarifa.
- **Cause** : la page affichait tous les montants dans la monnaie du lieu recherché. Le calcul était juste.
- **Corrigé** ([#398](https://github.com/yass3705/tesla-charge-companion-production/pull/398)) : comparaison toujours dans une seule monnaie, affichage dans celle du pays de la borne, avec l'équivalent en euros.
- **Trouvé au passage et corrigé** : bloc « Meilleur prix au km par zone » qui notait des francs avec le signe € ; route plus courte que la ligne droite (Tarifa–Tanger : 15,4 km pour 50), remplacée par la ligne droite ; bouton « Simuler » qui passait sur l'en-tête ; codes de registre affichés comme des noms.
- **Constaté, non traité** : une recherche ne charge que le pays du point de départ, plus Tesla. Depuis Annemasse, une seule borne suisse sort (Tesla), et depuis Genève quatre bornes françaises (Tesla).
- **Statut** : code prêt ; en ligne le 28/12 à 23:18 UTC (voir l'entrée suivante).

## 2026-12-28 — Electroverse : une seule file de pays

- **Demande de Yassine** : maintenant que presque tous les pays sont couverts, enchaîner les extractions pays par pays, sans planning fixe pour la France.
- **Fait** : la France prend son tour comme les autres ; le Luxembourg et le Portugal entrent dans la file. Le collecteur France, son accès et son rythme ne changent pas : seul le planificateur change.
- **Conséquence** : la France est relue environ tous les 8 à 9 jours au lieu de deux fois par semaine.
- **Corrigé au passage** : un pays arrêté pour une panne bloquait tous les suivants ; il est mis de côté jusqu'à son prochain tour.

## 2026-12-28 — Luxembourg et Portugal en ligne

- **Demande de Yassine** : intégrer les deux pays, absents de TCC hors Tesla. Accord donné pour les deux mises en ligne de la page.
- **Luxembourg** visible à 20:13 UTC, prix Electra eMSP et Chargy ajoutés ensuite. Autour de Luxembourg-ville : 116 stations sur 117 avec un prix.
- **Portugal** visible à 21:24 UTC. Autour de Lisbonne : 83 stations sur 297 avec un prix.
- **Corrigé avant la mise en ligne** : aucune adresse portugaise n'était lue (nom d'extension différent) ; une liste sans adresses est maintenant refusée. Lieux sans opérateur rattachés par le code du point.
- **Leçon** : les contrôles étaient verts alors qu'aucun prix portugais ne sortait, car un pays n'est calculé que si une de ses fiches a été lue. Toujours lire les compteurs, pas seulement la couleur.
- Certificat incomplet du site Atlante : le lecteur suit jusqu'à trois maillons, sans ajouter de racine (Data Lab #580).

## 2026-12-28 — Code postal limité aux 9 pays, étude Portugal et Luxembourg

- **Défaut signalé par Yassine** : un code postal français seul (78210) plaçait la recherche en Finlande. Un code seul est maintenant cherché dans les pays couverts ; s'il existe dans plusieurs, la page demande lequel.
- **Consigne de Yassine** : bien marquer la limite aux 9 pays. Écrite sous le champ, dans le mode d'emploi, dans le code et dans les décisions durables ; un test échoue si un pays manque.
- **Page en ligne à 19:14 UTC** (Production #390, déploiement 52366396144, enregistrement #391, contrôle du site 52366688951 réussi).
- **Portugal et Luxembourg** : étude faite à sa demande, sources et pièges dans CURRENT, point 12. Rien n'est intégré.

## 2026-12-28 — Horaires d'ouverture et heure de débranchement

- **Demande de Yassine** : le Lidl de Saint-Cyr-l'École n'est pas ouvert 24 h/24 ; au Havre, des concessions fermées le soir arrivaient en tête. Accord donné pour les horaires et la mise en ligne.
- **Cause** : le constructeur du registre ne gardait que « 24/7 » ; 8 511 stations sur 54 022 étaient sans horaire. Lecture des horaires écrits en français et en anglais (Data Lab #572).
- **Page en ligne à 18:48 UTC** (Production #388, enregistrement #389, contrôle du site 52361688213 réussi). Les horaires français suivent la prochaine lecture du registre.
- **Question sur un calcul** (Hyundai Le Havre, 1 € + 0,08 €/min, branché 11 h, charge 59 min) : pas d'erreur. Electroverse publie un second prix à la minute quand le temps après la charge est facturé ; ici il n'y en a pas. La fiche le dit maintenant.
- **Constat** : la lecture du registre refuse un lancement manuel (`scheduled_main_only`) ; essai du 28/12 refusé, option retirée, protection laissée en place.
- `FR:freshmile_official` retiré de Production : la lecture prise par prise l'a remplacé.

## 2026-12-28 — Sources publiques pour les opérateurs sans prix

- **Demande de Yassine** : chercher des API publiques donnant le prix des opérateurs sans prix. Constat : le fichier de l'État (QualiCharge) contient les tarifs déclarés par les opérateurs, prise par prise ; 6 848 prises gagnent un prix direct, DRIVECO et SOWATT sont corrigés.
- 449 prises de plus par les prix « TTC » écrits dans la base nationale. Total : 69 661 → 62 364 prises sans prix direct. Contrôlé sur le vrai site (run 52305578584).
- **Écartés** : fichier « Monta CPO » (prix d'itinérance), Powerdot (0,49 € déclaré partout, contredit par ses propres prix), Qovoltis (tarif « le plus courant » seulement). Rien de public par prise pour 50five, ALDI, Bouygues, EVzen, Virta, ChargePoint, Yes55 et une partie de TotalEnergies.
- La carte IZIVIA a répondu HTTP 429 après une heure : attente respectée, collecte ralentie et étalée.
- Carte IZIVIA relue doucement : 2 281 prises en ligne le jour même. Moteur version 8 en ligne avec l'accord de Yassine (plafonds des frais après la charge), 327 prises e-Totem de plus. Bilan du jour : 69 661 → 59 756 prises sans prix direct.
- La version 3 du schéma IRVE rendra les tarifs obligatoires (remplacement prévu en juin 2027).

## 2026-12-28 — Prix directs E.Leclerc et Freshmile, prises en double

- **Demande de Yassine** : trouver les tarifs directs E.Leclerc, et expliquer la prise affichée deux fois à Carrefour Fécamp.
- **E.Leclerc** : le site ne donne que des prix « à partir de » ; l'application web Charge E-Lec, fournie par Freshmile, donne le prix de chaque prise sans compte. Première lecture complète en 22 min, aucun refus (Data Lab #565).
- **Publié** : 3 360 prises E.Leclerc et 5 233 autres prises Freshmile, aucune prise avec deux prix directs (Production #380, #381, run 52280847521).
- **Défaut corrigé avant publication** : le motif d'une prise en attente dépendait de l'ordre d'un ensemble, la relecture trouvait un décompte différent et refusait ; l'ordre est maintenant fixe et le refus nomme la source.
- **Doubles** : l'IRVE garde l'ancien code quand un réseau change d'exploitant. Rapprochement écrit et essayé sur quatre lieux réels, en attente d'accord pour la page.

## 2026-12-28 — Lectures de la nuit, âge des listes, chaîne Electroverse France

- **Nuit sans intervention** : réveils horaires réussis, liste espagnole à la page 44 sur 148 à 05:36 UTC, aucun refus ; 28 lots Electroverse France publiés entre 03:27 et 05:49, quelques minutes après leur lecture.
- **Défaut corrigé** (Production #379) : une vérification « rien à changer » s'arrêtait en erreur si une autre source publiait au même moment, et la chaîne attendait une planification GitHub (arrêts du 27/12 à 23:48 et du 28/12 à 06:03). Elle recommence maintenant sur les nouvelles données.
- **Alerte sur l'âge des listes de bornes** de chaque pays : voir CURRENT.

## 2026-12-28 — Recherche, fiches et carte refaites pour le téléphone

- **Demandes de Yassine** : affichage et filtres plus ergonomiques, adresse au lieu de coordonnées GPS, carte pilotable aux doigts, puis publication pour y jeter un coup d'œil.
- **Carte** : la cause n'était pas OpenStreetMap mais notre code (zoom par paliers, images rechargées à chaque mouvement, doigt posé sur un prix ignoré). Moteur réécrit sans dépendance.
- **Vu grâce au parcours sur la page réelle** : l'en-tête collé en haut cachait 100 px de ce vers quoi la page défile ; corrigé partout.
- **Publié** : Production #377, déploiement 52192130933, contrôle du site réussi (52192285386). Voir CURRENT, « Interface refaite ».

## 2026-12-27 — Lectures arrêtées en silence, réveil horaire

- **Constat à 22:21 UTC** : Electroverse Suisse arrêté depuis 19:14 (pause normale de 15 minutes après une coupure, sans refus) et liste des bornes espagnoles arrêtée à la page 4. Cause et correctif : voir CURRENT, « Déclenchements horaires GitHub peu fiables ».
- **Reprise à 22:25** : 800 lieux espagnols lus (page 9 sur 148) ; Suisse à 1 701 sites sur 5 500, 4 435 prises publiées avec un prix Electroverse ([run 52180905675](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52180905675)).

## 2026-12-27 — EDP et Iberdrola | bp pulse : recherche de prix

- **EDP** : le registre a bien des prix, mais sous de nouveaux codes que TCC ne connaît pas (inventaire du 27/09). Lecture de la liste des lieux lancée (run 52157752150, 300 lieux, aucun refus). Premier essai refusé (401) : la clé était envoyée sans être nettoyée, corrigé par le même appel que la lecture des prix.
- **Iberdrola | bp pulse** : aucune source officielle ne publie de prix ; voir CURRENT.

## 2026-12-27 — Repsol sans tarif direct, ACCIONA sans prix Electra

- **Question de Yassine** (captures de Mérida). Repsol 50 kW : 1 130 prises sur 1 144 sans prix direct, alors que le registre espagnol le donne. Cause et correctif général : voir CURRENT, « Espagne, prix du registre jamais affichés » ([Production #374](https://github.com/yass3705/tesla-charge-companion-production/pull/374)).
- **Preuves** : chez les autres opérateurs, les grilles ajoutées sont presque toutes déjà servies sur d'autres bornes du même opérateur ; Repsol prend le prix TTC de sa page (0,48 €/kWh en rapide), égal à celui d'Electra sur la station de la capture.
- **Lecture utilisée** : dernière lecture du cycle précédent (run 51915139517, toutes les pages de prix), complétée par le cycle en cours. Une journée « 00:00 à 00:00 » vaut la journée entière (PAVAPARK, 79 prises).
- **ACCIONA** : absent des lieux espagnols d'Electra ; rien à rattacher.
- **Publié** à 18:43 UTC ([run 52154182332](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52154182332), révision `a630a2c8`). Relu avec le code de la page sur un quart des stations espagnoles : prises avec un prix direct 7 255 → 8 275, aucun « Tarif incalculable » de plus.

## 2026-12-27 — Electroverse hors de France : lecture lancée, premiers prix suisses

- **Accès** : Yassine a ajouté `main` à l'environnement `electroverse-private-restore`. Workflow réactivé. Le premier lancement (52148660384), envoyé une seconde après la réactivation, est resté en attente sans aucune étape et GitHub refuse de l'annuler ; sans effet sur les suivants.
- **Défaut corrigé** ([Data Lab #555](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/555)) : « shallow file has changed since we read it » (run 52149758961), le nettoyage automatique de git tournait pendant le téléchargement suivant. Aucun appel au fournisseur n'avait eu lieu.
- **Lecture** : run 52150234952, inventaire suisse complet (27 tuiles, 5 500 sites), premier lot de 178 sites en 4 min, aucun refus.
- **Rattachement** ([Production #372](https://github.com/yass3705/tesla-charge-companion-production/pull/372)) : sur ce lot, 487 codes sur 685 sont dans l'inventaire suisse ; 16 grilles, toutes calculables ; 513 prises avec un prix unique. Publication [52150969569](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52150969569) à 18:17 UTC ; relecture des données servies avec le code de la page : aucun prix Electroverse incalculable sur la moitié des prises suisses contrôlée. Pas encore vu à l'écran sur le vrai site : aucun des sites lus n'est dans la zone visitée de Zurich.
- **Contrôle quotidien du site** ([Production #373](https://github.com/yass3705/tesla-charge-companion-production/pull/373)) : Londres ajoutée ; un prix Electroverse est exigé en France et dans chaque pays dont la première lecture est finie.

## 2026-12-27 — Electra eMSP et Electroverse hors de France

- **Demande de Yassine** : les deux services dans les sept autres pays, sans le Maroc.
- **Electra** : la collecte de semaine lisait déjà toute l'Europe et ne gardait que la France. Elle garde maintenant les sept pays (`tcc-v9-electra-abroad`, [Data Lab #552](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/552)), sans appel de plus. Rattachement en Production : [#369](https://github.com/yass3705/tesla-charge-companion-production/pull/369). Première lecture 52135325822, publications 52141646620 (17:08 UTC) puis 52144335109 (17:30 UTC), reconstruction globale 52142761461 (prix conservés), contrôle du vrai site [52145453584](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52145453584) réussi : prix Electra affichés à Bruxelles, Utrecht, Milan, Madrid, Zurich et dans quatre villes allemandes.
- **Défauts vus sur les données servies, puis corrigés** ([#370](https://github.com/yass3705/tesla-charge-companion-production/pull/370)) : heure locale absente en Espagne et aux Pays-Bas (tarifs à horaires incalculables), grilles EnBW « énergie due dès une seconde ». Après correction, aucun tarif Electra incalculable dans l'échantillon.
- **Frais d'occupation Electra** : les tarifs lus portent 0,50 €/min après 5 min, 100 € au plus, comme la page officielle dédiée ; la foire aux questions de la page des prix dit encore 0,40 € et 50 €. Le tarif lu fait foi ; la note interne en découle désormais.
- **Electroverse** : lecture écrite et testée ([Data Lab #553](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/553)), refusée par la règle de branche de l'environnement GitHub, non contournée. Aucun appel au fournisseur.
- **Constat au passage** : la page déployée à 16:04 n'était pas enregistrée ; script `record_shell_release.py`.

## 2026-12-27 — Fausses prises AC de forte puissance

- Le registre donne une seule puissance par point : un point Type 2 + CCS à 300 kW devenait une prise « 300 kW AC » facturée plusieurs heures. Environ 1 320 lignes retirées en France, 39 au Maroc ; une prise AC seule de forte puissance reste affichée, « puissance à vérifier ».
- **Accord de Yassine.** [Production #368](https://github.com/yass3705/tesla-charge-companion-production/pull/368), préparation 52134558600, déploiement 52134761307, **vérifié** sur le vrai site à 16:07 UTC (run 52134933870).

## 2026-12-27 — Page : fichier en échec redemandé, message quand une base manque

- **Accord de Yassine**, après le raté allemand de 13:15 UTC. Deux nouveaux essais, puis un message et un bouton « Réessayer » ([Production #367](https://github.com/yass3705/tesla-charge-companion-production/pull/367)).
- **Publié** à 15:51 UTC (préparation 52132889068, déploiement 52133089622). **Vérifié** sur le vrai site, run [52133248255](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52133248255), avec une panne courte et une panne longue simulées.

## 2026-12-27 — Pistes de prix vérifiées sur les sites officiels

- **Demande de Yassine** : vérifier un fichier de pistes et ajouter les prix confirmés. Chaque piste a été relue sur la page officielle ; seules les preuves complètes sont entrées.
- **Ajouté** ([Data Lab #550](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/550), [Production #366](https://github.com/yass3705/tesla-charge-companion-production/pull/366)) : Contipark, Pass Pass Électrique, île-watt, METPARK, aéroport de Lyon, Mont-Saint-Michel, G-MOB, Interparking `FRIPK`, Anvers rapide. Chiffres et refus dans [CURRENT.md](CURRENT.md).
- **Erreurs du fichier** : les parkings Contipark dits absents de TCC y sont, au nom de Servipark ; prix Wirelane dépassés ; WiiiZ et SDED52 déjà en ligne.
- **Registre national** : 113 stations ont latitude et longitude inversées ; le constructeur courant de `main` les corrige, l'ancien, figé avec la collecte, ne le faisait pas.
- **Publié** entre 12:54 et 13:13 UTC, runs [52110948199](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52110948199), [52113486906](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52113486906), [52113489540](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52113489540), révision `352a842b`.
- **Vérification** : données servies recalculées avec le moteur de l'application. Allemagne 144 020 → 145 392 prises avec prix ; France, Belgique et Italie sans aucun prix perdu ni changé (60 prises d'Anvers changent seulement de nom et de règle après charge). Contrôle du vrai site : [52113988064](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52113988064) en échec (base allemande non chargée), puis [52114544469](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52114544469) réussi, même révision.

## 2026-12-27 — Règles tarifaires encore incomplètes

- **Demande de Yassine** : traiter les neuf points restants (Grand Lyon, Nice, WiiiZ, SDED52, Belib', DRIVECO, Electra eMSP, Electroverse, Belgique).
- **Moteur version 7 et page** ([Production #362](https://github.com/yass3705/tesla-charge-companion-production/pull/362), [#363](https://github.com/yass3705/tesla-charge-companion-production/pull/363)) : grilles de temps de branchement, forfaits de nuit, frais par quarts d'heure ; fourchette quand plusieurs prix sont publiés sans dire lequel s'applique. Trois mises en ligne vérifiées sur le vrai site : page 52095925614, moteur 52097849451, page 52099548836.
- **Lecture** ([Data Lab #546](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/546), [#547](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/547)) : Nice (document PDF, certificat incomplet du site complété puis vérifié), SDED52, Lyon lent, WiiiZ lent. EVzen, souvent en 503, a répondu à 11:20 UTC ; sa lecture du 26/12 reste en secours, avec sa date.
- **Electra eMSP** : 8 631 prises de plus avec une fourchette (19 899 offres), aucun prix perdu. **Publié** à 11:16 UTC, run 52099809167.
- **Electroverse** ([Data Lab #548](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/548)) : les lots acceptent le nouveau moteur ; 1 382 grilles et 27 640 calculs identiques à l'ancien.
- **Reconstruction globale** : en échec à 11:32 UTC (ancien test appliqué à la nouvelle page), corrigée par [Production #365](https://github.com/yass3705/tesla-charge-companion-production/pull/365) et réussie à 11:51 UTC, run 52102858462 ; elle publie les frais après charge de DRIVECO.
- **Comptage avant et après, données réelles** : France direct 89 331 → 92 561 prises avec prix, abonnements 38 030 → 41 853 ; sans total en restant branché 4 h 3 392 → 1 727. Belgique direct 57 367 → 61 119.

## 2026-12-27 — Prix par puissance, station en double à Rome, IECharge

- **Prix Electroverse par puissance** ([Production #358](https://github.com/yass3705/tesla-charge-companion-production/pull/358), accord de Yassine) : les stations à deux tarifs, un par puissance, n'avaient aucun prix. Sur 1 629 prises déjà servies par une autre preuve, la règle retrouve le même prix 1 571 fois ; les 58 autres gardent leur preuve. **Publié** le 26/12 à 23:09 UTC, [run 52022508197](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52022508197) : 1 344 prises relues dans les données servies.
- **Rome, Via del Melone** ([Production #359](https://github.com/yass3705/tesla-charge-companion-production/pull/359)) : trois fiches Enel de même nom et même adresse sans numéro, dont une à 44 m, donnaient deux cartes. Environ 90 groupes réunis dans neuf pays, étendue maximale 135 m. À prix égal, la prise la plus rapide devient la meilleure option.
- **Vérification** : page en ligne à 23:16 UTC (préparation 52023306963, déploiement 52023484448), contrôle du vrai site [52023618898](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52023618898) réussi. Le premier déploiement (52023179859) s'est arrêté avant de rattacher les données, à cause de la fusion de #360 au même moment ; reprise automatique trois minutes plus tard.
- **IECharge** ([Production #360](https://github.com/yass3705/tesla-charge-companion-production/pull/360)) : le tarif officiel de 0,25 €/kWh, relu le 27/12 sur iecharge.io, portait le nom « IECharge » alors que l'IRVE écrit « NW IECHARGE » ; 637 prises sans prix direct. Nom ajouté dans `WRITTEN` (`scripts/french_official_cards.py`), et le rapport signale toute marque absente de l'IRVE (`brand_absent_from_register`). **Publié** le 26/12 à 23:19 UTC, [run 52023671920](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52023671920), nom et prix relus dans les données servies ; aucune autre marque absente de l'IRVE.

## 2026-12-26 — Distance estimée et tris sur un seul critère

- Demande de Yassine : corriger les stations « à vol d'oiseau », favorisées car l'énergie du trajet comptait pour zéro, et remplacer les tris 70/30 par « Distance uniquement » et « Prix uniquement » ([Production #356](https://github.com/yass3705/tesla-charge-companion-production/pull/356)). Le code triait déjà sur une seule valeur : seul le libellé de l'ancienne page était faux.
- Trois recherches rejouées avec un service de trajets simulé, tri par coût au km : écart de prix moyen 0,36 à 0,48 € avant, 0,02 à 0,04 € après.
- **Vérification** : page en ligne à 22:15 UTC (préparation 52016350634, déploiement 52016512352) ; contrôle du vrai site [52016662011](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/52016662011) réussi, page servie identique à `main`, nouveaux libellés lus sur le site.

## 2026-12-26 — Page fusionnée mais pas déployée, Safran, version affichée

- Yassine ne voyait pas le pourcentage de batterie : #351, #352 et #353 avaient été annoncés en ligne à tort. `deploy-v9-global-mac-preview.yml` avec `refresh_data=true` publie les **données** ; la page (`bridge.js`, moteurs) ne change qu'avec `electra-direct-exact-shell-review.yml` puis `electra-direct-exact-shell-deploy.yml`.
- Corrigé : préparation 51989942205, déploiement [51990130287](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51990130287), page servie à 18:31 UTC.
- [Production #354](https://github.com/yass3705/tesla-charge-companion-production/pull/354) : `live-site-prices.yml` échoue désormais si la page servie n'est pas celle de `main` ; TCC dit en bas de page s'il est à jour et propose « Actualiser » sinon (`installVersionWatch`) ; environ 800 prises de sites d'entreprise en plus sont écartées (Safran, Airbus, Stelia, Deloitte, Linde, ZF, Faurecia…), liste relue nom par nom dans `closedCompany`.
- **Vérification** : page de #354 en ligne à 18:48 UTC (préparation 51992039596, déploiement 51992211449) ; contrôle du vrai site [51992334485](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51992334485) réussi, page servie identique à `main`.

## 2026-12-26 — Batterie au départ de la borne

- Demande de Yassine : avec une heure d'arrivée et une heure de départ, voir le niveau de batterie obtenu.
- [Production #353](https://github.com/yass3705/tesla-charge-companion-production/pull/353) : « 63 % de batterie au départ de la borne » à côté des km récupérés. Une charge coupée par l'heure de départ n'est jamais arrondie jusqu'à sa cible. Chaque puissance affiche aussi son propre niveau. Aucun prix modifié.
- Constat : certaines prises de 50 ou 150 kW sont déclarées en courant alternatif dans l'IRVE ; la voiture y est limitée à sa puissance AC (11 kW par défaut).
- **Vérification** : fusionné à cette heure-là, mais **réellement en ligne à 18:31 UTC** seulement, par le déploiement de la page 51990130287 (la reconstruction globale ne publie que les données).

## 2026-12-26 — Même tarif, deux prix dans une carte

- Signalé par Yassine : Levallois, parking So Ouest, 13,15 € et 13,26 € pour deux bornes au même tarif Electra.
- **Cause** : un trajet routier par fiche de la base nationale (coordonnées à une quarantaine de mètres), donc une heure d'arrivée et une batterie consommée différentes ; et 80 trajets au plus par recherche, donc parfois une fiche sans trajet.
- **Correctif** ([Production #352](https://github.com/yass3705/tesla-charge-companion-production/pull/352)) : un trajet partagé par carte. Trois recherches rejouées avec trajets simulés, 478 cartes : 10 avec un écart avant, 0 après.
- **Vérification** : fusionné à cette heure-là, mais **réellement en ligne à 18:31 UTC** seulement, par le déploiement de la page 51990130287 (la reconstruction globale ne publie que les données).

## 2026-12-26 — Stations inaccessibles au grand public

- Demande de Yassine : retirer les bornes belges « STOCK » et toute station dont le nom ou l'emplacement montre un lieu fermé au public (société, usine…).
- **Changement** ([Production #351](https://github.com/yass3705/tesla-charge-companion-production/pull/351)) : le filtre d'accès, commun à tous les pays, ne masquait que 475 prises ; il en masque 19 030 sur 704 000 : Belgique 7 434, Allemagne 6 254, France 3 208, Pays-Bas 769, Espagne 680, Royaume-Uni 394, Suisse 279, Italie 12.
- **Méthode** : relecture des noms par pays et des plus gros parkings par coordonnées identiques, puis règle générale. 105 prises masquées font 50 kW ou plus.
- **Remis visibles** : 29 prises françaises cachées à tort (centre commercial Usine Mode et Maison, parking Usine à Gaz, parkings ouverts à la clientèle).
- **Limite** : une société dont le nom seul ne dit rien (« Zwijndrecht », « Parking Dacar ») reste visible ; aucune carte des zones industrielles n'est lisible d'ici.
- **Vérification** : fusionné à cette heure-là, mais **réellement en ligne à 18:31 UTC** seulement, par le déploiement de la page 51990130287 (la reconstruction globale ne publie que les données).

## 2026-12-26 — Prix manquants, second passage

- Demande de Yassine : utiliser une analyse extérieure des prix manquants. Chaque piste a été vérifiée à la source officielle avant usage.
- **En ligne** ([Production #350](https://github.com/yass3705/tesla-charge-companion-production/pull/350), [Data Lab #540](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/540)), prises qui ont gagné un prix : TotalEnergies Londres 3 102, TotalEnergies Bruxelles 2 139, M-Charge 937, IPlanet 571, FastWay 435, ACCIONA 254, Allemagne 123, E-Motum Paris 36 (inscrites deux fois dans la base IRVE).
- **M-Charge** : le prix existait, mais le registre suisse a changé l'écriture des codes (`CH*MIG*E248808` au lieu de `CH*MIG*E*248808`). Toutes les offres suisses suivent maintenant l'écriture du registre.
- **TotalEnergies Royaume-Uni** : la page du 16/11/2026, sur un autre site public, est lue normalement par notre collecte. Celle qui refuse notre lecteur n'est plus demandée.
- **Écarté faute de preuve** : char.gy (1 203), Stadtwerke Lübeck (site illisible), frais à la minute belges sans règle publiée, TotalEnergies à Anvers, à Gand et en Flandre, prix à 0 eCarUp (29 prises), bornes « STOCK » belges.
- **Vérification** : aucune prise avec deux pages différentes, aucun prix perdu ; 2 prises espagnoles Low Cost n'auront plus de prix après le 31/12/2026, fin de validité écrite au registre ; reconstruction globale 51978769700, contrôle du vrai site 51979435863 réussi.

## 2026-12-26 — Opérateurs sans prix, bilan de l'Allemagne

- Demande de Yassine : bilan de l'Allemagne et recherche des opérateurs sans prix, au-delà de sa propre liste (fichier du 26/12).
- **Recensement** des prises sans aucun prix dans neuf pays, puis recherche des grilles officielles, par ordre de taille.
- **Mis en ligne** : France, seconde vague ([Production #347](https://github.com/yass3705/tesla-charge-companion-production/pull/347), [#348](https://github.com/yass3705/tesla-charge-companion-production/pull/348)) ; Belgique, Pays-Bas, Italie, Espagne et Royaume-Uni (mêmes PR) ; cinq grilles allemandes. Data Lab [#538](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/538). Avant → après, prises sans aucun prix : France 12 345 → 9 939 (sans prix direct : 97 126 → 85 676), Allemagne 38 166 → 35 087, Belgique 30 606 → 19 900, Pays-Bas 13 194 → 9 488, Italie 18 329 → 17 687, Espagne 13 115 → 12 561, Royaume-Uni 11 426 → 10 609, Suisse 3 094 → 2 962. Recompté sur les données publiées à 14:13 UTC.
- **Erreur introduite puis corrigée le jour même** : la première publication (13:51 UTC) mettait deux prix de pages différentes sur 556 prises Eranovum, devenues incalculables, et sur 3 894 prises belges qui restaient sans prix. Corrigé en ligne à 14:10 UTC (51958819655), avec un contrôle qui refuse tout croisement.
- **Même défaut remis par la reconstruction globale** (14:21 UTC) : elle replace les offres du registre espagnol après les grilles officielles. Corrigé dans [Production #349](https://github.com/yass3705/tesla-charge-companion-production/pull/349), avec un test qui rejoue publication puis reconstruction.
- **Allemagne** : la publication attendait une relève plus récente du registre et ignorait les nouvelles grilles ; corrigé dans #348.
- **Suisse** : un prix retiré du registre faisait échouer la publication ; il est désormais retiré de TCC aussi.
- **Collecte arrêtée** : l'ancienne lecture hebdomadaire Allego (`FR:allego_stations`), remplacée par le registre national lu chaque jour.
- **Non fait** : île-watt et TotalEnergies Royaume-Uni refusent notre lecteur (403), rien n'a été contourné.

## 2026-12-26 — Tarifs incalculables et stations en double

- Demandes de Yassine : vérifier tous les « tarif incalculable » et les résoudre quand c'est possible ; puis corriger partout les stations non groupées (exemple : Bump « SAGS – Paris – Lobau », 215 fiches IRVE).
- **Recensement** dans les neuf pays, de jour, le soir, la nuit et en restant branché. France de jour : 7 039 → 888 cas (recompté sur les données publiées). Royaume-Uni : 2 313 → 4 ; Allemagne IONITY 1 251 → 0 ; Pays-Bas 306 → 0 ; Italie 43 le soir → 0. L'ambiguïté Osprey et Fastned venait de #337, posée la veille par nous.
- **Erreur trouvée au passage** : 1 710 prix rapides Osprey étaient calculés avec une puissance lue 1 000 fois trop petite ; corrigé.
- **Groupement** ([Production #342](https://github.com/yass3705/tesla-charge-companion-production/pull/342)) : cartes avant → après : France 44 775 → 40 087, Allemagne 77 914 → 74 140, Italie 30 692 → 27 441, Espagne 13 876 → 12 413, Pays-Bas 73 541 → 69 273, Royaume-Uni 23 180 → 20 860, Suisse 11 829 → 6 929, Belgique 18 600 → 18 441, Maroc 182 → 169.
- **Mise en ligne** : affichage 51938528585, moteur 6 51940271493. Un premier essai (51939025154) a été interrompu : GitHub Pages a mis plus d'une minute à servir les nouveaux fichiers, puis un lot Electroverse est passé avant la dernière étape. De 11:10 à 11:21 UTC le site a servi ses données embarquées de 11:06. Correctif : reprise prévue et attente plus longue ([#343](https://github.com/yass3705/tesla-charge-companion-production/pull/343)).
- **Données** : Electra eMSP (+1 162 prix, 8 retirés, 51940612128), Electra direct avec le prix complet du dernier relevé (3 055 prises, 51940901592), Zunder, grilles officielles.
- **Contrôle du vrai site** (51941080673) : une seule carte Lobau, aucun tarif incalculable dans les premières cartes de sept villes, aucune extraction en retard.
- **Grilles allemandes ajoutées** ([Data Lab #532](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/532)) : EWE Go, Berliner Stadtwerke, SWB Bonn, N-ERGIE, REWAG, pour connaître leurs frais après charge.

## 2026-12-26 — Fermeture de tous les points ouverts

- Demande de Yassine : modifier le calcul (oui), ne pas aller au-delà de l'inventaire IRVE (non), travailler jusqu'au bout sur chaque point ouvert, ne laisser que des points à surveiller.
- **Calcul** : versions 3 à 5 du moteur mises en ligne (51859123551, 51861780565, 51871541325 ; Production [#327](https://github.com/yass3705/tesla-charge-companion-production/pull/327), [#328](https://github.com/yass3705/tesla-charge-companion-production/pull/328), [#335](https://github.com/yass3705/tesla-charge-companion-production/pull/335), [#338](https://github.com/yass3705/tesla-charge-companion-production/pull/338)) et affichages associés (51868595130, 51873356996 ; [#332](https://github.com/yass3705/tesla-charge-companion-production/pull/332), [#333](https://github.com/yass3705/tesla-charge-companion-production/pull/333)).
- **Electroverse et Electra** : listes de prix complètes ([#329](https://github.com/yass3705/tesla-charge-companion-production/pull/329), [Data Lab #520](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/520)) : 11 791 offres corrigées ou devenues calculables, 46 644 prises liées, contrôlées minute par minute sur 199 669 prises Electroverse et 253 139 Electra.
- **Contrôle quotidien** « prix affiché = dernier prix extrait » et seconde reconstruction par jour (#329). Fichiers Italie, Suisse et Belgique allégés ([#330](https://github.com/yass3705/tesla-charge-companion-production/pull/330)).
- **France** : grilles officielles lues chaque jour ([Data Lab #521](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/521) à [#523](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/523), Production [#331](https://github.com/yass3705/tesla-charge-companion-production/pull/331), [#334](https://github.com/yass3705/tesla-charge-companion-production/pull/334) à [#336](https://github.com/yass3705/tesla-charge-companion-production/pull/336)) ; Qwello en France et en Allemagne ([Data Lab #524](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/524)).
- **Autres pays** : Osprey et Fastned au Royaume-Uni, Repsol en Espagne ([#337](https://github.com/yass3705/tesla-charge-companion-production/pull/337)) ; A2A, points Enel, Plenitude et A2A sans prix, Go Electric en Italie ([#338](https://github.com/yass3705/tesla-charge-companion-production/pull/338) à [#340](https://github.com/yass3705/tesla-charge-companion-production/pull/340)).
- **Collectes arrêtées** : celles que personne ne lisait (Data Lab #524) et le flux ChargePoint britannique ([#527](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/527)).
- **Incident** : la version de la règle allemande a été changée dans #338 ; la reconstruction de 01:01 UTC (51874121637) n'a pas reconnu l'ancienne et a retiré les prix allemands du site. Prix rétablis à 01:12 UTC (51875666770) : 140 976 prises au lieu de 138 733, Qwello compris. Correctif général dans [#339](https://github.com/yass3705/tesla-charge-companion-production/pull/339) : une nouvelle version d'une règle garde les données de la précédente, et une reconstruction qui ferait disparaître une liste de prix est refusée.
- **Publication finale** : reconstruction complète 51876537871 (prix allemands conservés), puis grilles officielles 51877148171 à 01:25 UTC. Contrôle du site : visite réelle et comparaison avec les dernières extractions réussies (51877353256).
- **Contrôle de 07:10 UTC** : 29 collectes et passages planifiés réussis depuis 01:25 UTC, aucun échec parmi eux ; tous les prix toujours en ligne, contrôle du site réussi (51913860130). Pas encore partis chez GitHub à cette heure : collectes quotidiennes de 01:13 et 04:08/04:19, reconstruction de 02:23.
- **Relais Electroverse arrêté de 03:49 à 06:47 UTC** (run 51892244086) : le lot était publié, mais GitHub listait encore cette étape comme en cours huit secondes après sa fin. Reprise par le passage planifié, aucun prix perdu. [Production #341](https://github.com/yass3705/tesla-charge-companion-production/pull/341) relit la liste pendant une minute au plus avant de décider.
- **Issues** Data Lab #303, #304, #305 et #333 closes. 101 anciennes PR classées dans [une liste](../docs/anciennes-pr-a-fermer-2026-12-26.md) ; 91 fermées avec l'accord de Yassine, 10 gardées, aucune branche supprimée.

## 2026-12-25 — Collectes quotidiennes France, IONITY, Allemagne élargie, Electra par rapprochement

- Demande de Yassine : collecte quotidienne lancée tout de suite pour Bump, Ze-Watt, IZIVIA FAST, IONITY et Powerdot ; corriger les collectes en échec répété ou les arrêter ; faire le plafond de 50 € sans passer par Codex.
- **Collectes** : Data Lab [#501](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/501) à [#504](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/504), Production [#314](https://github.com/yass3705/tesla-charge-companion-production/pull/314) à [#316](https://github.com/yass3705/tesla-charge-companion-production/pull/316). Publié le jour même et contrôlé sur les fichiers en ligne : Powerdot 6 371 prises, IZIVIA FAST 2 528, IONITY France 1 789, Interparking 956, Bump et Ze-Watt.
- **Causes trouvées** : Ze-Watt refuse les demandes rapprochées (429) ; IONITY publie depuis décembre des frais d'occupation que le lecteur ne connaissait pas ; la tâche BFC cherchait deux anciens noms ; un lancement manuel d'un opérateur relançait les six. Le tableau `include` d'une matrice GitHub ajoute des lignes au lieu de filtrer : calculer la liste avant.
- **Electra** : 131 199 offres (+9 769) avec les rapprochements au-delà du code exact.
- **Moteur** : plafond de session et plafond de frais en ligne à 16:39 UTC (51815792551), contrôle du site 51815978043 et publication suivante 51816133503 réussis.
- **Allemagne** : lecture élargie (statut de chaque prise, trois flux ouverts de plus) relancée après l'incident ci-dessous et publiée à 16:11 UTC : 115 033 → 138 733 prises avec prix, aucune perdue ; 1 115 prises sans prix et hors service masquées.
- **Stations-e** : la tâche hebdomadaire échouait depuis le 09/12 et TCC affichait 0,54 €/kWh au lieu de 0,59 ; grille complète lue chaque jour ([Data Lab #506](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/506), [Production #317](https://github.com/yass3705/tesla-charge-companion-production/pull/317)).
- **Incident** : la lecture allemande s'est arrêtée après 40 minutes, le service public comptant ensemble deux lectures simultanées (celle d'une PR et celle de `main`). Seul `main` lit désormais les flux, et une lecture interrompue reprend où elle s'est arrêtée ([Data Lab #505](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/505)).
- **Incident après la mise en ligne du moteur** : de 16:42 à 17:06 UTC, l'intégration Electroverse a mis tous les lots en attente, car son contrôle attendait l'ancien moteur à l'octet près. Aucun prix perdu ni faux. Ancien moteur reconstitué avec la même empreinte, puis 94 665 tarifs servis comparés : 16 366 calculs, aucune différence ; nouvelle empreinte ajoutée ([Data Lab #509](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/509), [Production #319](https://github.com/yass3705/tesla-charge-companion-production/pull/319)). Premier passage : 48 lots examinés, aucun refus.
- **Inventaire allemand** : un passage refusé à 16:48 UTC, car les prises hors service masquées changeaient le nombre de prises affiché ; corrigé dans la même PR et publié à 17:09 UTC (51819289164).
- **Mention du plafond** : « Plafond 50,00 € par session » en ligne à 18:00 UTC (51825602082, [Production #320](https://github.com/yass3705/tesla-charge-companion-production/pull/320), [#321](https://github.com/yass3705/tesla-charge-companion-production/pull/321)) ; seul le fichier d'affichage a changé. Contrôle du site 51825807821 et publication suivante 51825953569 réussis.
- **Electroverse, prix absents malgré un code exact** : signalé par Yassine sur Lidl Chennevières (prix lus 0,29 et 0,39 €/kWh, absents de TCC). Cause générale entre les deux chemins de rattachement, corrigée par [Production #322](https://github.com/yass3705/tesla-charge-companion-production/pull/322). Contrôle : 8 863 des 8 940 prises déjà en ligne au même prix, le reste étant surtout d'anciens prix. Publié à 18:54 UTC (51832150043), site contrôlé (51832482609) : 94 923 → 115 789 prises, 3 561 prix au kWh périmés corrigés. Fusionner dans `main` de Production pendant un passage d'intégration l'arrête avant écriture et coupe le relais : relancer `ev-fr-native-auto.yml` ensuite.
- **Prix des prises arrêtées** : accord de Yassine, puis second exemple (Lidl Saint-Cyr-l'École, quatre prises notées hors service le 22/12, prix lus 0,29 et 0,39). [Production #323](https://github.com/yass3705/tesla-charge-companion-production/pull/323), publié à 19:20 UTC (51835266377) : 115 789 → 121 445 prises ; statut affiché inchangé.
- **Electra eMSP** : 3 114 prix ajoutés, aucun perdu, et total calculable sur 5 653 prises de plus ; les deux tarifs d'une station sont départagés et les frais de durée traduits en règles exactes ([Production #326](https://github.com/yass3705/tesla-charge-companion-production/pull/326)).
- **Revue des points ouverts** : CURRENT porte maintenant une seule liste « Reste à faire ». Au relevé, lots 354 à 358 publiés l'un après l'autre (44 à 83 prix ajoutés chacun, aucun remplacé), un lot toutes les 4 à 5 minutes ; 135 lots au plus restaient à 21 h 58, la suite est automatique.
- **Lidl sans prix Electroverse** : 309 prises listées avec leur cause, puis règle du prix unique par opérateur ([Production #325](https://github.com/yass3705/tesla-charge-companion-production/pull/325)). Publié à 20:29 UTC (51843395856) : 123 704 → 124 019 prises, Lidl 5 515 → 5 734.
- **Règle de Yassine : le statut vient de la base nationale, jamais d'Electra ni d'Electroverse** (lecture Electroverse le soir, magasins fermés). Vérifié : l'affichage France n'utilisait déjà que l'IRVE dynamique, et l'étape Electra n'utilise pas le statut ; restaient deux règles de rattachement Electroverse, corrigées par [Production #324](https://github.com/yass3705/tesla-charge-companion-production/pull/324). Publié à 19:42 UTC (51837812200) : 121 445 → 123 704 prises.
- **Electroverse** : passe complémentaire terminée (41 127 / 41 280 sites) et accès prolongé jusqu'au 21/01/2028 ([Data Lab #513](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/513)).

## 2026-12-25 — Electroverse lundi et jeudi, Electra complet, Allemagne et Suisse

- Demande de Yassine : deux extractions Electroverse par semaine, passe complémentaire pour les échecs, tous les prix allemands, contrôle d'Electra et de la source suisse.
- **Electroverse** : Data Lab [#498](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/498) (`3d90d356`), Production #311. Preuves : 832 événements réels rejoués à l'identique ; sélection automatique égale aux 41 280 sites validés ; cycle renouvelé lu de bout en bout sur données de test. Passe complémentaire lancée à 10 h 49 UTC : 175 stations récupérées sur 200 au premier lot (run [51773060093](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51773060093)).
- **Electra** : 121 430 offres visibles au lieu de 74 398, relues le 25/12 ; 30 060 étaient masquées et 104 002 dataient du 19 octobre.
- **Allemagne** : Data Lab [#496](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/496) et [#497](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/497). Publication 51773764976, contrôlée sur les fichiers en ligne : 115 033 prises tarifées, toutes rattachées à une borne, aucune en double.
- **Suisse** : cause des exports vides trouvée (fichier retiré par l'éditeur), nouvelle source officielle raccordée.
- Incident : relais Electroverse coupé à 10 h 14 UTC par une erreur 503 au téléchargement ; huit reprises ajoutées dans #310.

## 2026-12-25 — Fin du cycle national Electroverse France

- Collecte terminée à 06 h 59 UTC sans arrêt (run [51743409361](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51743409361), événement 831) : 37 149 sites vérifiés, 4 131 reports, file vide. De 24 994 sites vérifiés à la reprise du 24/12 à la fin du périmètre en 11 heures.
- Après la reconstruction de 02 h 23 UTC, les prix de l'Italie, de la Suisse, d'Electroverse et des opérateurs français directs (17 909 prises) étaient toujours en ligne ; passages planifiés réussis.
- 175 prises présentes à la fois dans les lots intégrés et dans les prises reliées, au même prix ; passage relancé (run [51759033822](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51759033822)).
- Non fait : reprise des reports (cause non prouvée) et nouveau cycle (accord requis).

## 2026-12-25 — Tarifs anciens Italie, Suisse, Allemagne

- Demande de Yassine : mettre à jour les tarifs anciens de ces trois pays.
- Data Lab [#492](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/492) : `official-tariff-cards-daily.yml` lit chaque jour 14 grilles officielles ; une page illisible n'arrête pas les autres. Première collecte réelle [51692420164](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51692420164).
- Production [#308](https://github.com/yass3705/tesla-charge-companion-production/pull/308) (`c7fb9040`), publiée par [51692841063](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51692841063), révision `25707118`, contrôlée sur les fichiers en ligne : Plenitude 18 360 prises, Enel 22 783 et ses deux abonnements, Duferco heures creuses, Free To X 186 prises DC (promotion expirée) et 593 prises de 300 kW et plus.
- Correction : le supplément MOVE de 0,25 CHF/min après une heure était appliqué en AC alors qu'il ne vaut qu'en DC (1 816 prises).
- Allemagne : aucun prix publié ; protection `productionRankable:false` laissée en place, décision demandée.

## 2026-12-24 (soir) — Dernière donnée extraite et rapprochements IRVE

- Demande de Yassine : TCC doit toujours montrer le dernier tarif extrait, et relier plus de prises Electroverse à l'IRVE. Accord explicite pour trois règles, inscrites dans la SOP.
- Production #305 : 17 909 prises avec les derniers tarifs directs extraits. Production #306 : 12 722 offres Electroverse actualisées et 15 022 prises reliées. Publications vérifiées dans les données en ligne.
- Chaîne native Electroverse arrêtée à 23 h 08 UTC par une liste GitHub incohérente, sans écriture ; relancée à 23 h 41 UTC, correctif dans Production #307.

## 2026-12-24 — Moteur rapide déployé, prix Zunder remplacés, rattachement Electroverse élargi

Accord de Yassine donné pour les quatre points (« Oui pour tout, fusionne, déploie et remplace les prix Zunder »).

- **Moteur** : Production [#301](https://github.com/yass3705/tesla-charge-companion-production/pull/301) (`68a81de3`) déployée à 21:47 UTC ([51672669195](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51672669195)), rattachée à la publication par [#302](https://github.com/yass3705/tesla-charge-companion-production/pull/302) (`5dbd6ab1`). Reconstruction globale réelle réussie juste après ([51673295669](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51673295669)).
- **Electroverse** : Data Lab [#486](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/486) (`ada61731`) et [#487](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/487) (`58f4625a`), Production [#303](https://github.com/yass3705/tesla-charge-companion-production/pull/303) (`e1acfe81`). Lot 8 : 91 160 → 91 171, onze ajouts tous dus aux nouvelles règles ; lot 41 : 91 244 → 91 249.
- **Zunder** : Data Lab [#488](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/488) (`5a152e6b`) collecte 260 stations, 259 valides au premier passage réel ([51675398924](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51675398924)) ; une station portugaise tenue pour fuseau horaire. Production [#304](https://github.com/yass3705/tesla-charge-companion-production/pull/304) (`a0e44944`), publiée au run [51678842269](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51678842269) : 594 bornes en France, 1 165 en Espagne, de 0,25 à 0,70 €/kWh selon station, heure et formule ; 1 082 copies REVE à 0,699985 € retirées. Restent 6 lignes REVE de deux stations absentes de la liste officielle.
- **Incidents corrigés** : le parcours navigateur chargeait les données en direct dès que le site et le dépôt avaient le même moteur (Electra 0,54 lu, 0,49 attendu) ; une PR en validation passait pour un écrivain et coupait le relais Electroverse (runs 51671536719 et 51676683466). Tout est dans #304.
- **REVE** : [#489](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/489) (`ddd378cb`), relecture bornée d'une liste GitHub incohérente.

## 2026-12-24 — Electroverse accéléré et revue du projet

- Lots mixtes et cadence de 2 minutes : Data Lab [#484](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/484) (`c433601d`) et [#485](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/485) (`4733a356`), Production [#300](https://github.com/yass3705/tesla-charge-companion-production/pull/300) (`d59468dc`). Coupure de 45 s au 35e appel du premier lot mixte, reprise automatique 15 minutes plus tard (run 51666947298, 5/5), puis lots 51667580093 (188 sites sur 202) et 51668730841 (158 sur 204), sans 429.
- Intégration : runs 51666183803 et 51667864388 réussis, 96 lots examinés, aucun nouveau tarif. Motifs mesurés sur 24 799 bornes : pas de site IRVE apparié, identifiant absent de la station, nom d'opérateur différent.
- Annuaire AFIREV relu le 24/12 : les quatre règles existantes concordent ; six paires « Recharge + Actif » ajoutées, +140 bornes mesurées. `FRATL` y est « Suspendu » et reste exclu.
- Revue : moteur plus rapide (Production #301), causes d'échec dans les journaux (Data Lab #486), prix Zunder France périmés. Proposé, ni fusionné ni déployé à cette date.

## 2026-12-24 — Electroverse France : reprise nationale et intégration rétablie

- Arrêt 666 : statut 0 après 45 s, sans cause conservée. La même requête a répondu HTTP 200 en 1,6 s au run [51658605330](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51658605330) (5 sites sur 5). Incident passager ; cause d'origine toujours indéterminée, ni refus ni timeout prouvé.
- [Data Lab #483](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/483) (`87367dd0`) : diagnostic typé, événement `recovery` réservé par CAS et lié à la preuve, sonde bornée, deux époques d'autorité. Les 667 événements rejoués donnent les mêmes empreintes. Remplace dans les faits l'étude hors ligne #476, laissée ouverte.
- [Production #299](https://github.com/yass3705/tesla-charge-companion-production/pull/299) (`feb2ea47`) : l'intégration échouait parce qu'une qualification durait 11 min et que la version publique changeait entre-temps. Elle prend maintenant environ 2 min et se requalifie sur le nouveau parent. CAS, seconde dérivation et environnement protégé conservés.
- Première publication : run [51659772235](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51659772235), lot 41 du 22/12, 6 offres ajoutées, 91 139 → 91 145, commit `bf3f2ad5`.
- À 20 h 21 UTC : deux lots depuis la reprise, le second lancé par le relais automatique ([51659765248](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51659765248)), 25 004 sites. Enchaînement de lots de 200 sites et publication d'un site collecté après la reprise encore à vérifier.

## 2026-12-24 — Bump : vraie cause de la collecte incomplète

- Entre le 9 et le 16/12, Bump a reformulé ses textes (« Energy consumption: 0,59 €/kWh » → « Consumption: 0,59 € Inc. VAT / kWh », « Fixed price » → « Charging access fee »). Le lecteur rejetait tous les tarifs variables (29 le 16/12, 28 le 23/12). Pour ces tarifs, identifiant, composants et conditions sont inchangés par rapport au 9/12.
- Second défaut : la reprise recalculait sa liaison sur l'inventaire IRVE du jour ; elle échoue dès qu'il change. L'état conservé ne contient pas l'inventaire d'origine et ne peut donc pas être repris.
- Correctif `b52df08` (branche `fix/bump-checkpoint-diagnostic`, CI [51654706982](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51654706982) verte), épinglé dans `main` avec l'accord de Yassine ; collecte réelle encore à vérifier : traduction ligne à ligne qui rejette toute ligne inconnue, inventaire figé et lié par SHA, cause `tariff_wording_review`, remplacement unique de l'état 51610993207.
- Preuve hors ligne [51654357128](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51654357128) sur les lots des 16 et 23/12 : 560 lectures de tarif sur 560, règles identiques au 9/12 pour les 539 comparables, 71 tests verts. Aucun appel fournisseur, aucune publication.

## 2026-12-24 — remise en ordre de la mémoire

- `CURRENT.md` empilait 953 lignes de relevés successifs, dont des statuts d'octobre dépassés. Il ne garde que l'état en vigueur ; les relevés d'octobre sont conservés dans [l'archive](archive/CURRENT-2026-10.md), sans les blocs déjà recopiés mot pour mot dans ce journal.
- `HISTORY.md` : ordre chronologique et titres unifiés. Trois paragraphes rangés sous la mauvaise date ont été replacés : départ REVE du 10/12, bilan des collectes du 18/10, validation IZIVIA du 12/10.
- État corrigé après relecture GitHub : Production #298 et Data Lab #482 fusionnées ; pointeur public à `87b25be` ; référence suisse servie datée du 15/10 ; flux ouverts britanniques du 23/12 ajoutés ; IRVE France séparée d'Electra Direct.
- Documentation seulement : aucune collecte, aucun changement de code, de prix ou de publication.

## 2026-12-24 — Electra eMSP raccordé (20 h 30 Paris)

[Production #298](https://github.com/yass3705/tesla-charge-companion-production/pull/298) fusionné 4a0729ca347204161275336286f2b09fd8906a81 ; [Data Lab #482](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/482) fusionné d874647f46b1249aaeda25601e993cd61f9acde8. La revue hebdomadaire utilise désormais exactement le code du consommateur natif. Sélection légère toutes les 15 minutes (aucun appel fournisseur), revue réelle authentifiée de la même exécution, réévaluation sur dernier parent signé, CAS et conservation des preuves au prochain rebuild. Ajouts, rétablissements strictement identiques et nouveaux prix pure-énergie plus récents pour offres uniques à la même identité, sans écrasement des offres plus récentes ni déduction de disponibilité. Marqueur de revue distinct d'un reçu de fraîcheur intégrale. [CI Production #51652554451](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/51652554451) et 13 workflows PR verts ; replay des archives réelles antérieures uniquement en mode rétrospectif non publiable (10 anciens holds déjà résolus, aucun nouveau groupe). [CI Data Lab #51652815205](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51652815205) et 2 workflows PR verts. Pas de nouvelle acquisition ni de tarif modifié à cette activation technique. Première preuve réelle à obtenir au créneau du lundi 28/12 04:47 UTC (05:47 Paris) ; vérifier source, revue, réception et publication réelle ou absence justifiée de changement. Aucun moteur modifié. Les grilles complexes restent ouvertes. Suite : CPO FR Bump, Ze-Watt, IZIVIA, Powerdot et autres selon l'état ci-dessous.

## 2026-12-24 — État technique TCC consolidé

- Electra eMSP : 302 offres ajoutées, 23 prises rétablies, 104 458 offres en ligne. Data Lab #480 revue hebdomadaire fusionnée ; Production #298 writer prospectif en brouillon, rétention et consommateur à compléter.
- Bump 220 tarifs équivalents + 1 nouveau validés (#51634319712), La Borne Bleue +8 prises, Ze-Watt correctif source fusionné sans recette réelle suivante. IZIVIA FAST #297 conserve la grille complète avec cap en recette pour le moteur Codex.
- IRVE FR, Italie et Allemagne inventaires actualisés ; REVE enchaîne et publie les lots, Electroverse 60,5 % avec reprise source détenue par Yassine et consommation indépendante des lots sauvegardés. État de chaque CPO, preuves, priorités et tâches restantes dans [CURRENT.md](CURRENT.md), section 24 décembre.

## 2026-12-23 — Reprise des trois collectes de tarifs fixes France

La garde historique de Bélib, core FR et watch FR bloquait sur la deuxième tentative du 3 décembre malgré trois jobs sources réussis. Le correctif distingue l'identité/numéro de tentative et les preuves exactes d'upload; trois archives historiques sont explicitement attestées, sans les qualifier de fraîches. [Recette verte #51349475983](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51349475983), 16 tests et trois ZIP restaurés en recette hors ligne, aucune acquisition. Voir [preuves et suite](../docs/v9-rebuild/evidence/fr-fixed-history-repair-20261223.md). L'activation n'affecte que les trois pins FR; prochaine vérification native nécessaire.

## 2026-12-23 — FR fixed-core historical recovery, Lidl Plus scope

- Run #51352128081, only FR fixed sources, first attempt on main af4169c. Core job158650221347 success, collection17670633257 (set73a012f113a66e0b35f382ae4f7da6b32ea340d1dad53e80a7be28ae252205b1), proof17670638154. Watch/Bélib source execution failed; no replacement or retries. Core artifact is an immutable verified parent only, not a proof of Lidl Plus active rate: old HTML stripping lost crossed-price semantics.
- Public Lidl Plus FAQ https://www.lidl.fr/c/e-mobilite-faq/s10037617 states current promotional rates after crossed-out standard prices; the bank card/direct standard page is separate. Corrected source parser retains the bounded visible Plus scope and exact hash, checks only scoped dynamic rates, records previous/current values and refuses missing or ambiguous scope. No price constant in implementation; no provider call in CI.
- Offline CI #51353639144 passed on da7a88d2e869fb5854239c6783fe0b8ff393c491: 16 history tests, 6 parser tests, public safety, actual old ZIP/proof integrity and offline new-schema continuation. The one reviewed migration verifies original wrapper fingerprint only for exact successful FR core archive, then seals new output using current registry. Scheduled parent selects latest source-specific accepted generation. Production data unchanged by this pin; next natural acquisition required. ES and FR watch/Bélib pins unchanged.

## 2026-12-23 — BFC duplicate source group replaced by same-run evidence

BFC historical group failed #51294702955 while the six independent native operator sources (SDEY, SICECO, SIEEEN, TDE90, SYDED, SIED70) all succeeded in #51106565351. The individual manifests cover the same BFC/SYDED official tariff pages and all scoped validated tariff policy fields, plus SIED70 complete official grid and subscription/fee conditions. Offline #51353989739 verified six native exact jobs, artifacts, CRC/file/digest, official manifest fingerprint, source times, and rejected injected independent failure or expired archive without losing other successes. Replace redundant daily provider group 02:49 UTC with evidence-only daily check after 08:53 UTC individual collections. It makes zero provider calls, produces only a proof artifact, fails on missing/changed/unverified source and retains other successes independent of unrelated matrix failures. No source-specific acquisition cadence changed. No TCC publication in this patch.

## 2026-12-23 — FR fixed watch independent evidence and exact recovery parent

The old watch native job #158650221116 of #51352128081 failed after actual acquisition, generic wrapper hid exact reason. Independent official public pages now show Dream .59 headline with no specified overstay amount, Mobive tariff by department, Sorégies station-specific tariffs and new -20% commercial offer; no old universal rate newly asserted. The patched watch retains independent verified unchanged source JSON and hashes, records exact bounded HTTP status or source-contract hold, and retains no importable collection on incomplete group. Exact old artifact #15687844408 migrates only its verified registry fingerprint. Offline #51356971121 validated 3 watch fixtures including independent 429 failure, 16 history fixtures, real archive, no provider calls. Scheduled pin b00cfe6d13d68cce3b39dadb635961ddc0d0e690 and safe partial artifact upload on failure; source calls and cadence unchanged. Partial evidence is not tariff publication: complete scoped admission still required; no immediate retry.

## 2026-12-23 — Bélib recurring official source dynamic PDF cells

Actual official PDF run #51356411496 retained public layout artifact17672074006 after bilingual booking shape mismatch; offline #51357372017 independently qualified exact retained cells/artifact17672399260 (no repeated source request). Charging effective 7 Dec 2026, booking 2 Jun 2025, updated Flex energy/connected time applies to exact eligible Paris EVSE only; production writer independently verified the scoped update. Durable source f570af16097d50a5ec4e5afb6520a4e9f8847086, offline CI #51358882719 green (old/new table fixtures, actual replay, full source/station chain, refusal and scoped parent provenance). No fixed old tariff constants: PDF cell authority, dynamic dates, separate parsed offer/FAQ annual plan fee, reservation, preauthorization, outbound roaming, connected-time and exact IRVE checks. On provider refusal no retry; preserve qualified independent charging/booking scope and do not emit importable full collection. Full source retains old canonical files plus out/belib/pdf-scoped receipt and bbox, with exact source evidence digests; partial failure artifact contains same scope and saved previous proof/run. Parking excluded, no source call/cadence increase. Activate only FR:Bélib weekly pin.

## 2026-12-21 — Cadences nationales isolées

IT 04:17 UTC PUN, DE 05:43 UTC BNetzA. Dispatch main ou schedule. Conserver le dernier artefact réussi, sans publication ni prix réattribués. Index IT PUBLISHED, AVAILABLE/CHARGING/RESERVED, connecteur TCC et puissance positive. Le fichier national PUN complet du collecteur reste distinct. Le registre DE est comparé par empreinte à la précédente réussite ou au CSV certifié du 8 décembre. Aucune suppression implicite.

PUN #50846708452 — Un détail de moins que les clés énumérées malgré 832 groupes réussis. Reprise ciblée sur un groupe maximum. Une sortie partial conserve missing.json sans remplacer le dernier complet. Aucun retrait automatique.

PUN #50848160027 — HTTP 404 sur la seule reprise ciblée. Tracer ce cas en sortie partial, sans retrait. Maintenir les autres erreurs bloquantes.

## 2026-12-21 — Relais du pilote France du 21 décembre

Sur la branche historique uniquement, transmettre le SHA du contrôle fr-live-20261221-01 en entrée parent. Comparaison du journal et du contrôle avant réservation, reprise des seuls manquants, sans nouvel inventaire. Le job de relais isolé ne reçoit aucun accès fournisseur. Après relecture, il envoie un workflow_dispatch au même ref si des sites restent en file. Arrêt sur accès refusé, dérive de révision ou pause supérieure à cinq heures (reprise manuelle après échéance). Les différés restent séparés. Aucun export vers TCC. Modèle scripts/ev_fr_relay.yml.in à épingler au SHA de main testé.

## 2026-12-21 — Reprises et coordonnées

Runs 50780739957 et 50781367254. Journal bb524fb5427b25bb29ea5a9576b7f8e6df640825, 282 emplacements distincts, 1 293 EVSE et 1 650 connecteurs. Les coordonnées imbriquées sont des indices de site uniquement. Revue indépendante sur IRVE 50764863898, aucune attribution automatique. Quand un départ commence sur des paginations en attente, il termine ces reprises sans ouvrir une nouvelle tranche de sites. Trois sites à reprendre après le lot 7.

## 2026-12-21 — Reprise du 21 décembre — run 50778345136

Inventaire neuf relu, 568 tuiles. Segment 1 interrompu après 71 détails complets, 9 paginations et 5 sites sans réponse après 20 secondes. Reprise manuelle limitée au parent Git et reçu vérifiés. Délai réseau historique des détails rétabli à 45 secondes. Aucun redémarrage de l’inventaire ni levée d’un arrêt HTTP. Le départ exige la branche historique admise par l’environnement, avec main épinglé.

## 2026-12-21 — Accès historique France

Autorisation de collecte automatisée confirmée par le propriétaire. Profil historique épinglé, environnement existant, identification Data Lab sans imitation mobile. Inventaire neuf sur les 568 tuiles historiques. Détails pilotes uniquement à l’intérieur du rectangle 48,4–49,3 N et 1,5–3,1 E avec position unique. Autres observations conservées pour contrôle géographique ultérieur. Deux segments maximum après inventaire, 60 requêtes maximum chacun. Une revue ne vaut ni admission de prix ni publication. Aucune couverture nationale présumée.

## 2026-12-21 — draft/fr-review-hook

Après relecture Git de chaque lot de détails, revue G5 cumulative sur le dernier pointeur v9-public-data vérifié, reçu IRVE accepté et empreintes concordantes. Le contrôle Git conserve version par reçu, provenance, compteurs et empreinte des décisions. Une revue indisponible reste en attente et les lots sont réexaminés au passage suivant. Aucune offre chargée ou écrite par cette revue, aucun alias ou groupe auto-certifié. Les preuves de groupe, contrats et opérateurs restent à fournir pour attribuer un tarif. Profil fournisseur non enregistré, aucun démarrage réel.

## 2026-12-21 — Entrée Electroverse France

PR #415. Le profil fixture exerce la chaîne de collecte avec réponses synthétiques. Aucun profil fournisseur vérifié enregistré. Voir FR_HISTORY_OUTPUT.md. Aucun changement de publication TCC.

## 2026-12-21 — Revue G5 et tarif par groupe

PR #415, FR_HISTORY_OUTPUT.md. Les prises sans code peuvent partager une politique intégralement prouvée dans un groupe exhaustif sans hériter d’identité ou de statut. Tests isolés uniquement.

## 2026-12-21 — Raccordement FR hors réseau

Voir FR_HISTORY_OUTPUT.md, branche draft/fr-fresh-bridge. Inventaire neuf simulé uniquement. Aucun import ou appel réel.

## 2026-12-21 — Sortie historique Electroverse FR

Data Lab reste la référence. Voir FR_HISTORY_OUTPUT.md sur draft/fr-history-journal. Transport simulé, inventaire neuf, couverture nationale non prouvée. Journal Git dans Data Lab. Mode collect fermé en attente de preuve d’accès fournisseur. Mode verify-storage réservé aux données fictives.

## 2026-12-15 — Lecture directe du manifeste Tesla

Le premier import GitHub a été interrompu par la limite REST anonyme avant toute écriture. L’importateur lit désormais le manifeste public GitHub comme fichier, puis vérifie la référence immuable et l’empreinte du catalogue. Sept tests et un import réel en copie locale réussis ; le site n’est pas redéployé par ce flux.

## 2026-12-15 — Transfert Tesla Mac vers Data Lab

Rétablissement du workflow indépendant d’import du catalogue Tesla validé, manuel ou planifié. Le lot France du 15 décembre a passé en copie locale les contrôles d’intégrité, de sûreté publique et de réimport sans changement (1 185 stations au total). L’importateur ne modifie que le catalogue et son manifeste ; pas d’acquisition fournisseur ni de déploiement du site. Vérifier le manifeste `data/tesla/mac/last-good.json` et l’exécution GitHub avant de considérer le transfert effectif.

## 2026-12-10 — Réarmement après un départ du contrôleur

Le départ d'installation a ajouté cinq pages sur REVE. Aucun événement de fin n'a été observé pour ce lot déclenché par le bot. Le contrôleur suit donc aussi son propre enfant pendant une fenêtre bornée, sans relancer la collecte, jusqu'au reçu vérifié qui permet d'armer la minuterie. Si l'enfant n'est pas prouvé, aucun nouvel envoi. Le quota et le verrou existants restent inchangés.

## 2026-12-10 — Réarmement REVE après un lot vérifié

Le contrôleur peut armer la minuterie existante quand il reçoit un état d’attente d’un lot ayant ajouté des pages. Une fin de lot REVE vérifiable peut réveiller le contrôleur, sans modification du cron ni du quota. Le réarmement exige un parent et une génération vérifiés, une file lisible et l’absence de minuterie concurrente ; le premier timer par parent est seul admissible. Le contrôle du quota est répété à son réveil. Aucun changement de collecte, de publication ou des permissions. Deux lots autonomes et le réarmement suivant restent à prouver après intégration ; l’objectif demeure vingt avancées en 24 h et un renouvellement complet.

## 2026-12-09 — Contrôle de file REVE

La deuxième minuterie s’est arrêtée devant une file GitHub incertaine ; le contrôleur existant a ensuite fait avancer la collecte (48367892876). Le relais reteste la file en lecture seule sur une fenêtre bornée, sans relancer un dispatch dont l’acceptation serait incertaine. Autonomie durable non encore attestée.

## 2026-12-09 — Réarmement REVE explicite

La première minuterie a bien expiré, mais le lot [48330022913](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48330022913) avait déjà avancé via le contrôleur existant. La minuterie n'a pas doublonné l'appel ; aucun prochain réarmement n'a été observé. La correction candidate réarme par un dispatch GitHub explicite seulement après vérification de la filiation, de la progression et du dernier reçu. La collecte et ses garde-fous demeurent inchangés. Validation de deux lots consécutifs et renouvellement complet encore requis.

## 2026-12-08 — Préparation des imports planifiés

Le job de préparation échouait sur `matrix_checkout` avant de lire les artefacts. Les références spécifiques Espagne et Connected Kerb passent dans les lignes de matrice. Le lecteur épinglé reproduit l’échec avant correction et reconnaît 109 routes après correction. [Incident REVE en aval de la collecte](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47940235689/job/147051966818).

## 2026-12-07 — Validation des collectes programmées

Les PR #375 à #383 rétablissent les collectes validées et améliorent le diagnostic de l’indisponibilité Kilowatt.

Collectes Data Lab validées avec les sources en ligne et les références installées sur main. Les essais WAAT et Espagne ont repris respectivement le parent vérifié de l’incident et la génération initiale signée. Aucun de ces essais ne publie de snapshot Production.

| Source | Résultat et preuve |
|---|---|
| Electra | Collecte complète dans le budget de 45 minutes. [Exécution](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47929937854) |
| Connected Kerb | Pagination avec respect de Retry-After, comparaison des références multiples indépendamment de leur ordre. Les conflits réels et les références manquantes bloquent toujours. [Exécution](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47935826688) |
| Espagne | Continuation des cinq opérateurs depuis le parent signé, avec historique des changements. Eranovum distingue horaires et puissances, Zunder exige le prix à la station et à l’heure de recharge. [Exécution](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47935951229) |
| WAAT | Collecte dérivée réussie avec PyYAML et playwright-core 1.55.0 sur le parent de l’incident. [Exécution](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47936320600) |
| Qovoltis | Conditions Nomad vérifiées via le PDF lié par le site officiel. Le paiement sans compte est attesté sur Qobox E équipée du terminal. [Exécution](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47936617001) |
| SIGEIF | Le collecteur actuellement épinglé lit la grille du gestionnaire en PDF. La dépendance pdftotext rétablit sa validation intégrale. [Exécution](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47937236337) |
| TotalEnergies et Delmonicos | Offre carte Charge+ vérifiée et tarif Orne confirmé à 0,35 EUR TTC/kWh. [TotalEnergies](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47929614790) et [Delmonicos](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47930433705) |
| Kilowatt | L’accueil et les deux routes officielles renvoient 404. La chaîne conserve le code HTTP et bloque les produits dérivés jusqu’au retour d’un inventaire vérifiable. [Disponibilité](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47936992355) |
| REVE | Reprise vérifiée, prochaines pages 166 pour les tarifs et 111 pour le statut. Génération partielle. [Reçu du lancement](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47928847965) |

## 2026-12-07 — Offre carte Charge+ vérifiée

La page officielle affiche la carte à 9,90 EUR au lieu de 19,90 EUR jusqu’au 31 décembre. Le collecteur reconnaît cette offre de décembre, conserve la séparation des tarifs directs et valide le reste du contrat archivé. [Collecte complète vérifiée](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47929614790).

## 2026-12-07 — Délai de collecte Electra

Le job Electra du [run 47864543045](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47864543045) a été annulé après 25 minutes. Le délai du job passe à 45 minutes pour laisser au collecteur ses 40 minutes et permettre la conservation du diagnostic. La réussite de la collecte reste à vérifier sur la révision corrigée.

## 2026-12-06 — Electroverse scheduled archive compatibility (pending native verification)

[Daily run 47603720978](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47603720978) stopped before any Electroverse request: the updated adapter rejected the previous collection fingerprint. The [compatibility commit](https://github.com/yass3705/tesla-charge-companion-data-lab/commit/74dfd7caf170bad1d083ecca9fbdabd7d26f3be1) allows only the exact archived daily collection from run 47475575155 (artifact 15913638215) to continue under the new adapter, with all byte and domain validation retained. ZIP integrity and real archive replay verified offline; three tampering checks rejected, 27 targeted tests passed. No supplier retry, cadence, access, or publication change. Next: prove the daily ALDI pre-join evidence on a new scheduled run; restore both previous pins if needed. No coverage claim until that proof.

## 2026-10-18 — #333 : cinq workflows corrigés vérifiés, Electroverse en cours

- **Code fusionné** : [#334](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/334) `cb41b1c` (Atlante, Zephyre, Suisse, IONITY), [#335](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/335) `8a48428` (nouveau cycle REVE), [#336](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/336) `f1f8d5f` (total des lignes REVE), [#337](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/337) `f056c9f` (quota inter-runs, aucun déclencheur push). 21 tests Python ciblés réussis sur main ; compilateur Zephyre sur nouveau snapshot : 16 profils, 133 EVSE exacts. Scan public avant publication réussi.
- **Atlante** : [officiel #39104550167](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/39104550167) et [direct station #39104712486](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/39104712486) réussis. Sortie officielle publiée `a24d4ea` : ChargeBack non confirmé (`evidenceConfirmed=false`, valeurs de crédit nulles), tarifs Go officiels 0,29/0,42/0,49 EUR/kWh séparés du direct sans abonnement. Carte directe vérifiée : 170 stations FRATL, 1 463 connecteurs tarifés, zéro connecteur sans prix. Aucun crédit déduit du tarif de base.
- **IONITY** : [FR/IT/DE #39104550297](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/39104550297) et [UK #39104550292](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/39104550292) réussis, validations et publication réussies (`06c2fdc`, `d6a5cff`). Version fournisseur `v2.500.1` ; FR 181 stations/1 857 UUID connecteurs, IT 43/331, DE 200/1 589, UK 84/878, tous UUID non vides et uniques, zéro connecteur sans prix dans chaque carte. `sourceEvseId` est absent dans les réponses API de ce lot ; aucun EVSE public n'a été inventé. Tarifs Direct restent séparés des offres eMSP.
- **Zephyre** : [run #39104550143](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/39104550143) réussi et snapshot publié `c6d54ed`. 133 stations de détail, 133 EVSE directs exacts, 16 profils ; 141 précédents → 133 actuels acceptés. 371 EVSE IRVE source, 148 coordonnées seed, zéro erreur nearby/détail, 133 tarifs présents et paiements directs. Réponse vide reste bloquante.
- **Suisse** : [bundle #39104550322](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/39104550322) et [intégration #39104623008](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/39104623008) réussis, commits `7c34702` et `b66659e`. Source nationale comparable : 13 659 → 13 529 stations (-0,95 %), 20 273 → 20 137 EVSE (-0,67 %), donc acceptation sans avertissement selon <=5 %. Aucun pin Production ni snapshot public promu.
- **REVE** : [premier run nouveau cycle #39104576137](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/39104576137) réussi ; commit `b024ade`. Pages tarif 1–3/468 : 300 lignes ; statut 1–2/454 : 200 lignes. Chemins `data/spain_reve/full_20261018` isolés, archives historiques intactes. `complete=false`, `PRE_INTEGRATION_ONLY`, aucun snapshot promu. [Run #39104823833](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/39104823833) annulé pendant checkout, avant collecte, pour éviter une seconde requête dans l'heure. Le cron 27 de chaque heure reste ; le prochain cycle avant fin du délai d'une heure doit sauter les requêtes. À chaque fin de flux, vérifier pages contiguës, nombre d'IDs distincts et `total-count` fournisseur. Fin complète probablement après plusieurs jours ; ne pas promettre une date sans quota observé.
- **Electroverse V1** : [run hebdomadaire #39097661647](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/39097661647) encore `chunk1 in_progress` depuis 04:36 UTC à 06:42 UTC ; aucun second dispatch. Audit local du manifeste pré-run existant : 128/128 shards, 22 818 stations égales au mapping, 117 292 connecteurs, zéro ID doublon, shard erroné, manque, extra ou hash invalide. Cela valide la base avant run, **pas** la consolidation du run hebdomadaire. Quatre chunks prévus : 6 000 + 6 000 + 6 000 + 4 818 ; vérifier leurs checkpoints et refaire l'audit après fin. PR #219 et prototype V2 #331 restent ouverts et non intégrés.
- **Reste à faire** : surveiller l'avancement REVE sans doublon ni promotion ; contrôler le prochain run quota, puis la complétude finale des deux flux. Attendre les quatre chunks Electroverse, vérifier échecs par chunk, fraîcheur des 22 818 sélections et manifeste final ; corriger si nécessaire. Ne fermer #333 qu'après ces deux validations. Aucune modification Production, Stable ou Updater Test.

## 2026-10-18 — Reprise ciblée des six collectes (#333), validation en cours

- Base Data Lab `5cc177afe642ca76fc36f71248f67357ffcb4d85` au début ; issue #333 lue. Les PR Electroverse #219 (filtre) et #331 (prototype V2) restent ouvertes et ne sont pas intégrées.
- Atlante : le contrôle obligatoire ChargeBack 50 % dans `scripts/atlante_official.py` bloquait le workflow officiel #39029951811. L'extraction officielle locale du 18/10 a réussi avec les tarifs directs et abonnement vérifiés, `chargeback.evidenceConfirmed=false`, aucun crédit appliqué au tarif. Le workflow de tarif direct station #39017594363 avait réussi avant correction.
- Zephyre : le workflow #39017974686 échouait ; les gardes de baisse de couverture sont remplacés par des gardes de réponse non vide, cohérence des détails et identifiants EVSE exacts. Compilation locale du snapshot existant : 14 profils et 141 EVSE exacts. La collecte live corrigée reste à exécuter.
- Suisse : le garde compare maintenant source/pays et comptes station/EVSE au dernier bundle validé ; <=5 % accepté, >5 à <=30 % accepté avec `coverageWarning` inclus dans le bundle et rapport, >30 % bloqué avant écriture. Tests exacts 5 % et 30 % réussis. Le run antérieur #39085644947 était en échec ; le nouveau run reste à vérifier.
- IONITY : l'endpoint public `/api/v1/location/static` renvoie 412 pour l'en-tête `x-adhoc-app-feature-version: v2.428.0`, corps `App Feature Version v2.428.0 is not supported anymore! Please update your app.` La fiche Google Play officielle `com.cleevio.ionity.android.app` annonce `v2.500.1` ; avec cette version, le même endpoint renvoie 200 et 902 locations. Hydratation `/api/v3/location/{uuid}` vérifiée avec offres IONITY DIRECT sur FR, IT, DE, GB. Les quatre sorties complètes et workflows restent à valider ; les derniers prix validés sont conservés tant que cela échoue.
- REVE : l'ancien checkpoint 404/270 et les deux stores restent archivés ; le dernier run #39102745041 a échoué au preflight qui exigeait à tort la réussite de la dernière requête. Nouveau cycle isolé `data/spain_reve/full_20261018`, curseurs 1/1, vérification des pages contiguës, identités exactes et délai 429. Le workflow horaire doit reprendre après fusion ; aucun snapshot n'est complet ou promu.
- Electroverse : cron hebdomadaire dimanche 00:17 UTC. Run #39097661647 lancé et encore actif au contrôle du 18/10 06:32 UTC (chunk1), donc aucun dispatch doublon. Manifeste préexistant : 128/128 shards, 22 818 stations ; cela ne valide pas encore le run hebdomadaire ni la consolidation. V1 maintenu, #219/#331 non fusionnées.
- Tests locaux ciblés : 19 tests Python réussis, compilation Zephyre réussie, scan public `scripts/public_safety_check.py .` réussi. Attendre CI, runs réels, validation des sorties et statut du run Electroverse avant de déclarer les données finalisées ou de fermer #333. Aucun changement Production/Stable/Updater, aucune promotion de snapshot.

## 2026-10-15 — Handoff Tesla/Mac publié via ingress public Production

- Après refus HTTP 403 du jeton vers Data Lab (#19), le choix utilisateur a été le relais d'artefact public Production ; la voie GitHub App #21 a été fermée. Updater #20 `3bb96f9d` et contrôle de jeton #38768018372 (tentative 2) établissent l'écriture. Production #118/#119 déposent l'artefact Mac historique exact ; Data Lab #326 l'importe au commit `55e17a89c2bba0800c6d4639653ec8762533f641` (run #38767112592). Les deux catalogues historiques #323/#324 et le test de préservation #328 restent disponibles. Aucun nouveau lot Mac, changement de runner, secret ou tarif.
- Production #117 `4ac2acbd` et #120 `603e933f` publient le nouveau pin via Pages #38768065297 : snapshot `2026-10-15-v9-tesla-mac-ingress-verified`, 2 465 fichiers, catalogue Tesla 1 179 stations / 4 472 574 octets / SHA-256 `363af2e8…`. Stable #151 `04389226` conserve les commandes manuelles de rollback et retire les déclencheurs de transit. Stable Pages #38768670252 a réussi ; site historique HTTP 200 avec catalogue de rollback intact. Issue Data Lab #302 clôturée le 15 octobre 2026 avec le relevé GitHub final.

## 2026-10-15 — Handoff Tesla Mac : source Data Lab préparée, droit inter-dépôts refusé

Data Lab #323 `c800e7d5` et #324 `b7952f95` conservent deux catalogues Mac publics exacts (1 178 puis 1 179 stations), empreintes et provenances. Production #117 ajoute le constructeur épinglé et la validation candidate ; Pages PR #38765178210 réussie sans publication. Updater #19 a vérifié le secret existant sur une branche jetable : HTTP 403 au run #38764852818, sans changement de Data Lab main. Updater #20 reste ouverte et non fusionnée ; Mac/Stable actuels intacts. Le transfert automatique, la publication Production actualisée et le retrait Stable attendent une autorisation inter-dépôts vérifiée.

## 2026-10-15 — Limite vérifiée du handoff Tesla/Mac

- Dans un worktree isolé d'Updater Test `425b4fca`, `src.exporter_global_v6` a été exécuté avec le catalogue Stable public courant (1 179 stations, 11 pays) comme baseline ; arrêt immédiat `RuntimeError: Groupe incomplet: BE-001`. Aucun fichier distant, secret, runner ou workflow Mac modifié, aucun candidat publié. `lot_publish.py` garde Stable comme source/cible et `dispatch_v9_preview.py` épingle son SHA ; dernier lot Mac #37962729987 du 9 octobre réussi. Le transfert du catalogue courant exige un handoff de l'artefact validé après lot, non une reconstruction depuis les seuls groupes versionnés. Verdict global inchangé : migration technique incomplète.

## 2026-10-15 — Déclencheurs Updater Test et watchdog Production

- Updater Test #18 `425b4fca` : 70 anciens `push` non-Tesla retirés, dispatch/archives gardés ; parité CI #38760123825 réussie ; seuls maintenance et contrôles sur PR ont encore des déclencheurs automatiques. Tesla/Mac inchangé.
- Stable #149 `13ea0d0e` : le site V8 reçoit les taux FX validés du Data Lab, run #38759917864, Pages #38760000686 et SHA public `56b8c401` vérifiés. Production #116 `5ebd408a` contrôle désormais Pages V9, run #38760506831 réussi ; Stable #150 `39f3097d` conserve l'ancien watchdog en manuel. L'export Tesla/Mac courant via Stable reste la dépendance de transfert prioritaire.

## 2026-10-15 — Transfert des compilations Suisse et relais IRVE Stable

- Data Lab #318/#319, source suisse brute `5058290c` et runs #38758459777/#38758672942 réussis ; Production #114 `09b384a1`, compilateur CH épinglé hors ligne, run #38758717393 réussi. Stable #147 `cb5fb8c1` retire cron/push CH avec dispatch et archives conservés. Le candidat CH reste distinct du snapshot publié : 15 anciens EVSE absents de la source brute actuelle, 51 nouveaux ; aucune offre d'un EVSE commun supprimée.
- Stable #148 `8bdc42e6` retire cron/push du relais IRVE ; Data Lab collecte encore, Production #104 et Pages valident le dernier lot épinglé. Les 449 BUMP de la génération nationale plus récente restent une anomalie de source séparée. FX/Pages/Tesla sync Stable restent actifs pour son site et le transport Mac ; migration technique globale toujours incomplète.

## 2026-10-15 — Publication V9 Production et delta de migration

- Data Lab #312–#315 ont conservé des lots validés Italie, FX, France et le socle historique 0a6 ; Production #104/#110–#112 les consomme. Build #38755773180 réussi ; publication Pages Production #38756331049 réussie sur `29b0ae54`, shell et manifeste publics vérifiés (`2026-10-15-v9-datalab-baseline-candidate`, 2 463 fichiers). Stable Pages et Cloudflare inchangés.
- Data Lab #316 fusionnée `fc3cfd2e` : cron suisse et garde last-good, CI PR #38757135676 réussie. Stable #146 fusionnée `be4cfbd9` : seul le cron/push DOT-NL est retiré, dispatch et données historiques conservés. Le cron suisse Stable reste actif en attendant une validation de consommateur CH.
- Restent le relais Tesla/Mac vers Stable, le constructeur CH, les workflows nécessaires au site Stable et les incidents de collecte Electroverse/REVE. La migration technique demeure incomplète ; prochaine étape Tesla/Mac consommateur, sans toucher à son acquisition.

## 2026-10-15 — Transfert Ze-Watt, REVE et Zephyre ; extinctions ciblées

- Updater Test #14/#15/#16/#17 fusionnées : preuve Ze-Watt, retrait des déclencheurs Ze-Watt/Electroverse/REVE, dispatch historiques et Tesla/Mac conservés. Stable #143/#144 fusionnées : cinq miroirs V8 et Ze-Watt manuels seulement ; Pages Stable maintenu.
- Data Lab #309 fusionnée (`8f7754c7`) avec seed REVE validé `d5bff031`; Production #105/#107/#108 fusionnées jusqu'à `3216c317`, build Espagne épinglé, parité et Pages en validation sans déploiement. REVE API 429 reste incident externe.
- Data Lab #310 fusionnée (`0b358fcf`) : Zephyre ePowerDirect et offre exacte épinglée ; refresh #38750594661 réussi. Production #109 fusionnée `e799be46` après CI de développement et Pages réussie (sans déploiement) ; Stable #145 fusionnée `3aba11c3`, cron/push retirés et dispatch de rollback conservé. Aucune formule de prix modifiée.

## 2026-10-15 — Reprise différentielle du développement Codex

- Session Codex locale retrouvée : dernier chantier OZECAR/Electroverse/REVE. OZECAR #308 déjà fusionnée avec deux runs Data Lab réussis ; cron Updater Test retiré via #13, fallback manuel gardé. Les anciens worktrees Production n'ont aucun commit unique en avance sur main. Reprise indépendante de Data Lab #301 au SHA `11617312b` : comparaison exacte EVSE/station/puissance Stable épinglé contre candidat PUN, rapport en artefact, sans tarif ni cutover. Tests locaux 2/2, CI #38734681101 en cours au dernier relevé. Blocages : 2 314 anciens IDs absents de PUN, 18 divergences de puissance à qualifier ; France #104 et REVE/Electroverse laissés à leurs chantiers spécifiques.

## 2026-10-15 — Migration non-Tesla : OZECAR en PR, Electroverse et REVE qualifiés

- Electroverse France déjà collecté dans Data Lab avec runs quotidiens et hebdomadaires réussis ; overlay filtré bloqué par le recensement de statuts #219. PR Data Lab #308 au SHA `f38fedbe7` migre OZECAR national avec projection publique et tests, sans supprimer Updater Test ni publier. REVE progresse à 403/468 pages tarifs, 269/454 statuts puis rencontre HTTP 429 au curseur 404 ; checkpoints préservés. Rapport différentiel, mémoire et issues mis à jour ; aucun prix ou snapshot Production modifié.

## 2026-10-15 — France IRVE #104 : origine des 449 EVSE BUMP établie

- 449/449 identifiants retrouvés dans le CSV national brut de même SHA que la génération Data Lab du 15/10 ; disparition au rebuild du 11/10 à SHA source inchangé, par le filtre EF/Type 2/CCS (`d89b0ebf6`). 373 sans prise déclarée, 76 avec seule prise « autre » ; aucune activité dynamique explicite. Rapport individuel versionné sur #104. Le filtre et le validateur BUMP sont conservés ; la qualification source/CPO des prises et de l'activité bloque toujours le canary. Aucun nouveau run ni changement tarifaire.

## 2026-10-15 — France IRVE #104 : blocage BUMP confirmé par CI unique

- Run Production #38724599850 : test d’idempotence passé, build bloqué sur 449 EVSE BUMP historiquement tarifés absents de la nouvelle source nationale (0 statut dynamique `en_service`). Rapport exact Production `e9c33ed`, mémoire sur Data Lab #307. Aucun second run, aucune modification d’offre, publication ou extinction Stable. Action restante : décision de couverture fondée sur les sources approuvées.

## 2026-10-15 — France IRVE #104 : écarts globaux intergénérations explicités

- Ancien résultat supplémenté contre nouveau national : 8 027 IDs de station anciens absents, 9 129 nouveaux, 31 821 paires station/EVSE anciennes absentes et 31 102 nouvelles. Aucun de ces écarts n’a été masqué par le comparatif ciblé des 25 stations. Commentaire dans Production #104 ; canary encore non qualifié.

## 2026-10-15 — France IRVE #104 : traitement idempotent préparé

- Production `2401c2b` sur #104 ; comparaison ciblée de 25 stations et 11 EVSE supplémentaires, tests locaux ajout/présent/divergent réussis ; CI de build comparatif lancée une seule fois. Offres/prix inchangés, aucune bascule. Preuves dans les deux rapports France IRVE de la PR #104 ; prochaine action : résultat CI et parité des deux sorties.

## 2026-10-15 — Delta EVSE France du candidat IRVE

- Comparaison ciblée des pins : 17 EVSE Belib et 39 BUMP approuvés déjà présents dans la nouvelle source ; 1 EVSE Belib et 10 BUMP supplémentaires sur ces mêmes stations, 1 127 stations France de plus avant supplément. Preuve Production #104 `3d928a1`. Aucun prix attribué, cutover bloqué.

## 2026-10-15 — France IRVE #104 : diagnostic de générations et candidat comparable

- Le run Production #38506877130 compare deux générations incompatibles (48 058/165 792 contre 49 185/165 129). PR #104 mise à jour au SHA `834101c` avec pin Stable de même génération, builds comparatifs stricts et diagnostic préalable ; CI #38722672261 en échec sur collision Belib déjà présent dans la nouvelle génération ; preuve Production `19d53c0`. Source détaillée : `docs/FRANCE_IRVE_HANDOFF_2026-10-15.md` sur la branche Production #104. Aucun cutover, déploiement ou extinction Stable. Prochaine action : conclusion CI et preuve de parité métier.

## 2026-10-15 — Ze-Watt et déclencheurs Electroverse historiques

- Updater Test [#14](https://github.com/yass3705/tesla-stations-updater-test/pull/14) fusionnée `cb1ff4bf` après le run #38738305550 ; [#15](https://github.com/yass3705/tesla-stations-updater-test/pull/15) fusionnée `c243b555`, supprime le seul déclencheur automatique Ze-Watt historique. Data Lab conserve le collecteur planifié et les offres compilées ; archives et dispatch privé préservés.
- Updater Test [#16](https://github.com/yass3705/tesla-stations-updater-test/pull/16) fusionnée `3111b462`, retire les déclencheurs `push` des sélecteur et rafraîchisseur Electroverse historiques. Collectes quotidiennes et hebdomadaires Data Lab déjà validées ; overlay EVSE #219 reste soumis à son gate de statuts. Aucun changement Tesla, secret, prix, snapshot Production ou publication.
- Distinction explicite : ces retraits de déclencheurs ne prouvent pas l'autonomie Espagne/Italie/France ni la publication V9. REVE mensuel vers Stable, France #104 et publication Stable restent opérationnels. Voir `CURRENT.md` pour la prochaine étape.

## 2026-10-13 — B01 Electric 55 identifiée ; frontière de clôture EnergyVision

- Preuve E55C Place Lully enrichie avec borne B01, EVSE exact `FR*55C*EFR78210*P21PL*0` et 22 kW ; les conditions de déclenchement du parking restent non établies, donc aucune promotion tarifaire V9 pour ce point. EnergyVision Production #94/#95 et CI main #38448522469 vérifiées : 778 tarifs Direct calculables dans le candidat, grilles complexes non résolues, déploiement public non déclenché. Voir [état courant](archive/CURRENT-2026-10.md).

## 2026-10-13 — Rationalisation des GitHub Actions historiques

- Règle confirmée : updater-test réservé au Tesla/Mac historique, Data Lab canonique pour CPO/eMSP ; supprimer seulement les doublons vérifiés.
- 92 workflows historiques recensés ; 8 YAML non-Tesla supprimés dans updater-test (Electroverse bootstrap, Greenspot, GOFAST, Swisscharge, CPO counts Suisse, PowerUp, target CPO full/second pass). 84 restants et prochaines vérifications documentés dans [l'audit](../docs/updater-test-data-lab-workflow-migration-audit-2026-10-13.md). Aucune modification des workflows Tesla.

## 2026-10-13 — EnergyVision BE : supplément Direct V9 à 778 PDC, Lully 22 kW confirmé

- [Production #94](https://github.com/yass3705/tesla-charge-companion-production/pull/94) fusionnée : 3 795 PDC source EnergyVision, 776 offres directes simples à identité exacte dans le nouveau candidat de développement `2026-10-13-be-energyvision-official-cpo-candidate`. [Production #95](https://github.com/yass3705/tesla-charge-companion-production/pull/95) fusionnée `77d56025`, deux PDC supplémentaires à 0,37 €/kWh + 2,04 €/session, oracle de 20 kWh = 9,44 €. Total 778 Direct calculables ; les grilles conditionnelles/minutes sans validation restent indisponibles ou incalculables, sans faux tarif. CI PR [38445027765](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38445027765) verte ; vérifier la [CI main 38448522469](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38448522469). Aucune publication du candidat.
- Electric 55 Place Lully : 22 kW ajouté à la preuve de portail par confirmation utilisateur ; PDC exact et nature du parking non prouvés, pas de propagation au réseau.

## 2026-10-13 — Détails UK Electroverse : pagination et contrainte GraphQL

- [Data Lab #276](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/276) et [#277](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/277) fusionnées : collecte par PK bornée, seulement prises normale/Type 2/CCS et pages EVSE complètes ; CI [38444424081](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38444424081) et [38444768491](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38444768491) vertes.
- [Run source 38444899024](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38444899024) : 10/10 lieux, 181 EVSE admissibles, trois appels GraphQL ; [run 38445079323](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38445079323) : lot de 100 interrompu à l'offset 60 par cinq erreurs GraphQL 200 ; [run 38445474465](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38445474465) : mêmes cinq PK valides dans un run isolé. Limite officielle inconnue ; nouvelle garde à une relance transitoire, trente appels maximum et sauvegarde partielle avec offset de reprise. Artefacts de 10 et cinq PK conservés sans attribution EVSE/CPO ni prix. Aucun pin ni Pages modifié.

## 2026-10-13 — Listing UK Electroverse autour des CPO connus terminé

- Après Data Lab #269–#271, onze lots logiques de tuiles (douze artefacts, car un lot londonien a été scindé) ont terminé avec succès : 415/415 tuiles semences, 42 322 PK distincts, aucune tuile résiduellement tronquée. Le plafond observé de 10 000 points sur une tuile a imposé la subdivision ; la zone dense livre 16 872 PK. [Audit](../reports/emsp-national/electroverse-uk-tile-audit.json).
- Rapprochement géographique **préparatoire** : 24 448 PK à ≤250 m des 19 239 sites CPO admissibles ; 17 591 avec plusieurs CPO proches ; 17 874 sans site semence proche. [Rapport](../reports/emsp-national/electroverse-uk-coarse-candidates.json). Aucun de ces PK n'est une offre tarifaire ni une jointure EVSE validée. Étape suivante : détails GraphQL par lots bornés, puis contrôle prise normale/Type 2/CCS, EVSE et prix. Aucune publication Production/Pages/Cloudflare.

## 2026-10-13 — Extraction nationale eMSP par checkpoints engagée

- Electra NL : collecte source des pages mondiales 0–59 sur 3 230 attendues, 4 548 lieux NL et 4 476 occurrences EVSE jointes par ID/GPS avec prise normale/Type 2/CCS ; 4 474 ID distincts. Deux répétitions et couverture incomplète restent à résoudre. Electroverse UK : 19 239 lieux CPO éligibles issus de huit sources forment une file de découverte nationale, sans présumer d'une offre eMSP. Scripts, workflows manuels, empreintes et limites détaillés dans `docs/v9-emsp-national-staging-2026-10-13.md`. Aucun tarif ni snapshot V9 promu, aucun déploiement.

## 2026-10-13 — EnergyVision BE, source de tarification simple isolée

- [Data Lab #267](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/267), fusion `658b0852`, [CI #38436662460](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38436662460) verte : **248 stations / 817 PDC à source TTC kWh simple**, dont **778 à état positif**, avec arithmétique de preuve indépendante. L'applicabilité EVSE et le prix checkout restent non confirmés, donc **0 tarifs V9 promus**. Rapport [preuve EnergyVision](../docs/integrations/energyvision-simple-kwh-proof-audit-2026-10-13.md). Aucun nouveau pin ni déploiement.

## 2026-10-13 — Pilotes eMSP internationaux limités aux prises admissibles

- [Data Lab #264](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/264) fusionnée `c182a73aaedf62a9300699a5f6d2de43ed29dabf` après [CI #38436011014](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38436011014) verte : filtre explicite prise normale/Type 2/CCS dans les scripts Electra NL et Electroverse UK, tests de rejet CHAdeMO/Type 1, et rapport Electra NL renouvelé. Deux EVSE Type 2 exacts/GPS du lieu Electra `fae3d27f-4a75-4824-bf52-a1853729b4fe` validés comme échantillon d'identité et de grille source ; voies eMSP 0,61 €/kWh et Direct 0,605 € TTC/kWh séparées. [Run Electroverse UK #38435395373](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38435395373) réussi : 2 Type 2 Allego exacts, 8 CCS MFG en groupe candidat, 8 CCS Source EV rejetés pour tarif eMSP contradictoire. Prix finaux eMSP et publication restent suspendus aux preuves de frais/TVA. Détails dans `docs/v9-emsp-bounded-pilots-2026-10-13.md` ; aucun déploiement.

## 2026-10-13 — Supplément EnergyVision CPO indépendant vérifié, tarif Place Lully consigné

- Data Lab [#262](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/262) fusionnée `2ff9e647`, correctif de variation [#263](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/263) fusionnée `3635cef7`. [Run principal EnergyVision #38435009280](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38435009280) **success** : **1 238 sites, 3 795 PDC, 3 633 actifs**, 1 228 grilles station non rattachées, 0 correspondance EVSE au NAP sélectionné. Artefact CPO autonome de sept jours, aucune offre V9 publiée. Accès public site par site et seuils minutes restent à qualifier ; source [EnergyVision Public Charging Network](https://transportdata.be/en/dataset/energyvision-public-charging-network-afir-datex). [Détail](../docs/integrations/energyvision-independent-cpo-supplement-2026-10-13.md).
- Observation utilisateur Electric 55 Place Lully : **0,60 €/session + 0,08 €/min charge et 0,08 €/min parking entre 07–23h ; 0,06 €/min charge et 0,06 €/min parking entre 23–07h**. [Source séparée à PDC non identifié](../data/station_verifications/electric55_place_lully_direct_portal_user_2026_10_13.json), conservée sans attribution de prix avant clarification EVSE et nature du stationnement. Aucun nouveau pin ni Pages/Cloudflare.

## 2026-10-13 — Pilotes eMSP UK/NL fusionnés, CI verte

- Data Lab [#260](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/260) fusionnée `301364b6bdaf278bc3f5a663d57053a02ed427f5`, [CI PR #38432749548](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38432749548) réussie sans appel fournisseur ; scan public local OK. Deux groupes GPS UK candidats sur trois sites, Source EV bloqué par conflit 0,89/0,71 £ et MFG 0,69 £ encore sous vérification TVA/périmètre ; 342 candidats identité+puissance+grille Electra NL, sans promotion. Production/pin/Pages inchangés. Prochaines preuves : prix payable Electroverse UK avec TVA et type de prise/grille eMSP Electra NL.

## 2026-10-13 — Équivalence GPS eMSP UK autorisée, conflit Source EV détecté

- [Pilote #38431179952](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38431179952) : 8/8 prises de même puissance, type et GPS pour Source EV et MFG malgré IDs EVSE différents ; aucune offre promue. Source EV présente deux montants Electroverse incompatibles (0,89/0,71 £/kWh) : statut incalculable. MFG 0,69 £/kWh homogène reste candidat avec TVA à vérifier. La règle de groupe GPS autorisée par l'utilisateur est documentée dans le [rapport des pilotes](../docs/v9-emsp-bounded-pilots-2026-10-13.md) et un contrôle des deux couches tarifaires est ajouté. [Sonde API #38431374082](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38431374082) : 60/60 HTTP 200, aucun 429 ni en-tête de quota, limite maximale inconnue. Aucune modification Production ni Pages.
- Qualification Electra NL sur quatre pages : 367 liens EVSE/GPS exacts et puissance compatible ; 366 types de connecteur non renseignés par la source Electra, 342 candidats à grille unique/statut positif, 14 multigrilles encore ambigus et 11 statuts rejetés. Unité `maxPower` source corrigée en watts. Aucun prix Electra NL promu.

## 2026-10-13 — Electroverse GB, test authentifié réussi

- [Run #38429086271](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38429086271) après Data Lab #255 `44760b5f5` : 35 requêtes, aucune erreur ; deux EVSE Allego exacts et actifs avec composants eMSP source £0.63/kWh ; Source EV et MFG zéro EVSE exact malgré lieux proches. Direct CPO Allego 2099 reste distinct ; métadonnée TVA eMSP 0 % versus normalisation CPO 20 % à clarifier. [Rapport source](../reports/emsp-pilots/electroverse-uk-cpo.json), [interprétation](../docs/v9-emsp-bounded-pilots-2026-10-13.md). Aucun overlay tarifaire V9, pin, Pages ou Cloudflare modifié.

## 2026-10-13 — Pilote Electra NL réel ; sonde Electroverse GB préparée

- Script reproductible Electra sur quatre pages GraphQL et base DOT-NL courante : 257 lieux, 597 EVSE, 367 identités EVSE/GPS uniques, 356 statuts positifs bilatéraux, 351 prises situées sur une grille Electra unique, 16 multigrilles, 360 avec référence Direct DOT-NL. Aucun prix attaché ou publié ; [résultat et limites](../docs/v9-emsp-bounded-pilots-2026-10-13.md), rapport JSON et SHA source. Workflow manuel Electroverse GB borné à trois sites CPO UK, sans exposition du secret ni modification canonique ; run à effectuer après validation du code. Aucun Pages/Cloudflare.

## 2026-10-13 — Exploration de collecte eMSP internationale et identité CPO

- IT, CH, DE, ES, NL, GB et BE étudiés, MA exclu explicitement. Sondage borné de la liste Electra multicountry : 322 938 lieux annoncés, charge utile de 19,6 Ko en listing léger contre 107,8 Ko pour les mêmes 100 lieux avec tarifs complets ; aucun débit soutenu extrapolé. Sept pages Electra espacées (700 lieux au total) attestent BE/NL/DE/FR/IT/ES/CH dans l'échantillon, zéro GB observé sans conclusion de couverture nationale. Les tuiles Electroverse restent un index d'IDs sans tarifs, et son recensement de statuts FR reste bloqué. Proposition versionnée : découverte en deux phases, collecte ciblée, rafraîchissement tarifaire périodique et graphe d'identité EVSE/prise traçable ; pilote GB Electroverse, BE/NL Electra. [Méthode, preuves et critères](../docs/v9-emsp-international-acquisition-crosswalk-2026-10-13.md). Aucun tarif, pin Production, Pages ou Cloudflare modifié.

## 2026-10-13 — EnergyVision BE direct staging succeeded, not released

- [Data Lab stage run #38419429972](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38419429972) succeeded: 1,236 sites, 3,791 Type2/CCS PDC with 100% exact static/dynamic ID reachability, four status-only extras, 1,226 station-level ad-hoc rates with 4,778 XML price components, ten stations lacking a rate. No invented direct offer in Production. [Evidence and next reconciliation requirements](../docs/integrations/energyvision-datex-live-evidence-2026-10-13.md).

## 2026-10-13 — EnergyVision BE DATEX static/dynamic acquisition confirmed

- [Data Lab authenticated workflow #38417695881](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38417695881) succeeded on all four routes (`200`): 1,236 static sites / 3,791 refillPoint elements / 4,778 energyPrice components, 1,238 dynamic site statuses / 3,795 refillPoint status elements. This is XML structural coverage, not validated payable tariffs. [Proof and safe staging plan](../docs/integrations/energyvision-datex-live-evidence-2026-10-13.md), [PR #250](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/250) merged and [PR #251](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/251) prepares exact site/point/rate/status staging. No prices deployed or guessed.

## 2026-10-13 — EnergyVision BE : première collecte XML sûre préparée

- Secret `ENERGYVISION_API_KEY` déjà validé sur deux routes authentifiées `/metadata` et `/health` par le [run #38288652812](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38288652812). [PR #250](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/250) ajoute un diagnostic des flux DATEX statique/dynamique, journalisant seulement formes XML, volumes et SHA-256. La PR valide ses tests sans secret, puis un merge en main déclenche une collecte authentifiée, sans publication. L'identité EVSE et les prix directs consommateurs devront être certifiés dans une phase suivante.

## 2026-10-13 — GeniePoint UK, 857 prises hors prix

- Relecture de la source OCPI officielle épinglée et du compilateur Production : 852 connecteurs ont un frais `PARKING_TIME` avec `min_duration`/`step_size` par paliers (648/166/34/4), cinq n'ont pas de référence tarifaire. 281/1 138 restent tarifés exactement ; aucun prix partiel ajouté. L'ambiguïté OCPI de la base temporelle et de l'arrondi est documentée dans `docs/uk-geniepoint-residual-semantics-2026-10-13.md` avec une demande précise au support GeniePoint. Aucun code, pin ou Pages modifié.

## 2026-10-13 — BUMP Direct exact, supplément IRVE actif et pin de développement

- Production #90 `c6b9ea9` a épinglé le catalogue BUMP Direct courant : 1 744 EVSE exacts/55 groupes, 543 EVSE tarifés source non joints ; oracle charge seule 1,055 €, CI candidat `38405972501` et `main` `38406305858` vertes. Production #91 `f08c5d6` ajoute 21 stations/39 EVSE positivement actifs et démontrés dans l’IRVE plus récent, sans substituer la base entière : 1 783 EVSE tarifés/58 groupes, 504 non joints, trois conflits géographiques exclus. CI PR `38408105581` et preview `38408105702` vertes ; CI `main` `38408405218` et preview `38408405107` réussies, navigateur compris ; déploiement ignoré. Le nouveau candidat `2026-10-13-fr-bump-active-supplement-candidate` garde Data Lab `e39a44660`, Stable `0a6d2c34`, BUMP isolé `e22c23b1c`. Pages HTTP reste sur `2026-10-13-nine-country-be-belib-exact-candidate`, sans déploiement. Production #92 `a61164e` synchronise le rapport consolidé après CI, sans code runtime. Détails et blocages dans `CURRENT.md` et le rapport Production.

## 2026-10-13 — UK flux ouverts post-pin et CI BUMP

- Collecte UK 12/12 réussie au run `38400775080`, commit Data Lab `49bd7ced1`, mais deux sources partielles : `char.gy` cinq tarifs absents/1 128 EVSE, ChargePlace Scotland deux tarifs absents/116 EVSE. Pin antérieur : une source partielle, `char.gy` 1 092 EVSE affectés, ChargePlace complet. Pas de repin ni de transfert des tarifs ChargePlace historiques 2024. Voir `docs/v9-uk-open-feeds-post-pin-diff-2026-10-13.md`.
- Data Lab #241–#246 fusionnées pour l'audit France et BUMP. CI parseur `38401775841`, TCC-ready `38401773477`, export final `38403584628` et audit de fiabilité `38403585890` réussies ; l'export `e22c23b1c` porte le runtime à 2 287 EVSE/65 offres sur 2 500 points français. Seize doubles seuils énergie/durée et six frais différés pendant la charge ont un oracle moteur aux frontières. Huit grilles horaires restent en quarantaine, 205 points sont sans tarif source classable. Cinquante-quatre liens EVSE perdus concernent 27 enregistrements de station, dont 44 prises à SAGS Paris Lobau sur la même localisation applicative ; aucun ancien prix n'est réattaché sans ID courant. Production #89 fusionnée `eadaddf5` met à jour le bilan sans code ni pin. Production et Pages restent épinglés à leurs snapshots antérieurs.

## 2026-10-13 — Gate des collectes directes France post-pin

- Comparaison des sources post-pin : l'inventaire BUMP et ETotem ne portent aucun prix, mais le catalogue GraphQL distinct de BUMP contient 2 316 points avec objet tarif. Le parseur BUMP variable a été corrigé : 343 échecs locaux sur cinq formes deviennent 0/1 039, frais pendant et après charge séparés ; TCC-ready 2 295/2 500 points classables, contre 2 290/2 480 au 4 octobre. Son export runtime copiait un schéma de règles interne illisible par le moteur ; correction fail-closed et composants conditionnels du moteur réutilisés. Le détail avant/après du second correctif de durée et les huit grilles encore bloquées figurent dans `docs/v9-france-post-pin-direct-source-gate-2026-10-13.md`. 54 points perdent leur mapping courant. Monta rapproche 550 stations mais 407 groupes directs sans EVSE explicite ; QualiCharge ne retourne aucune WAAT. WAAT historique du 26 août inchangé (452 stations/507 configurations). Pas de repin ni de publication publique ; prochaine action : preuves EVSE/frais WAAT et audit des 54 pertes BUMP.

## 2026-10-13 — Neuilly horaire #87 et bilan #88

- Production #87 fusionnée `56dc2f7a` : 14 offres Neuilly auparavant exclues ajoutées au calcul Direct CPO, 740/740 offres Métropolis exactes attachées. Garde sur fuseau/fin de charge/fenêtres/limite dans une minute, oracle horaire et DST, libellés des seules plages facturées. Nouveau pin de développement `2026-10-13-fr-spie-neuilly-timewindow-candidate`, Data Lab `e39a44660`, Stable `0a6d2c34`, 2 447 fichiers / 745 876 157 octets. CI PR `38399876380`, DOT-NL `38399876357`, preview `38399876515`, CI `main` `38400218056` et preview `38400217874` vertes ; Pages ignoré. Production #88 fusionnée `b49ece6f`, bilan consolidé à jour. Shell Pages public inchangé. Data Lab `main=b2d4ba799` a des collectes post-pin non promues.

## 2026-10-13 — Métropolis direct #85, pin e39 et bilan #86

- Production #85 fusionnée `30f2c275` : 726 offres Métropolis Direct à EVSE exact publiées dans le **candidat de développement**, 14 exceptions horaires Neuilly exclues. Data Lab pin `e39a44660`, Stable `0a6d2c34`, manifest 2 447 fichiers / 745 853 449 octets. CI PR `38398045169`, `main` `38398355560` et previews `38398045097`/`38398355687` vertes ; jobs Pages ignorés. Production #86 fusionnée `ee86a060` : bilan consolidé actualisé. Les collectes Data Lab ultérieures, dont BUMP `30d8c050b`, ne sont pas automatiquement dans le pin ; snapshot public Pages inchangé. Voir `memory/CURRENT.md` et le rapport Production `docs/v9-spie-metropolis-exact-candidate-2026-10-13.md`.

## 2026-10-13 — Bilan candidat #84 et synchronisation de reprise

- Data Lab #237 fusionnée `fb6ec091`, preuve normalisée des 62 anciens IDs DOT-NL absents ; Production #84 fusionnée `5b23b7d8`, rapport transversal `docs/v9-technical-tariff-readiness-2026-10-13.md`. Pin de développement inchangé, CI du code candidat `38393575432` réussie, shell Pages encore sur l'ancien snapshot. Les collectes Data Lab ultérieures au pin restent non promues ; fournisseurs requis pour les identités et prix manquants. Aucun déploiement public.

## 2026-10-13 — Diagnostic source des 62 sites DOT-NL sortants

- Script et rapport de transition exacts entre les pins Data Lab `047e1911` et `2cc230af` ; 62 anciens sites tarifés sans remplacement ont aussi zéro correspondance d'ancien ID dans la source normalisée du 13/10. Cinquante et un étaient auparavant `IN_SERVICE`, onze `UNKNOWN`. Huit autres anciens sites ont un candidat au même lieu avec son propre tarif nouveau, sans transfert historique. Voir `docs/v9-dotnl-pinned-transition-2026-10-13.md`. Aucune donnée tarifaire ni pin modifié ; correspondance d'identité et statut fournisseur requis pour les 62.

## 2026-10-13 — Production #83 Tesla congestion et preuve runtime Belib

- Production #83 fusionnée `32e20e22` après CI `38393330007` verte, navigateur inclus ; nouveau pin de développement `2026-10-13-fr-belib-tesla-congestion-evidence-candidate`, sans modification Pages. La règle Tesla officielle exige l'occupation du site ; les 1 112 montants source restent non facturables et portent `conditionVerified:false`. Test runtime renforcé : quatre directs Belib calculables, 17 jointures Electra et 12 Electroverse supplémentaires. Le différentiel France exact et les résidus NL/UK sont dans les rapports Production #82/#83.

## 2026-10-13 — Production #82 fusionnée après CI navigateur

- Production #82 fusionnée `d459fa0d` ; nouveau pin de développement Belib exact + Connected Kerb, Data Lab `2cc230af`, Stable `0a6d2c34`. CI PR `38391773395` entièrement verte, navigateur et SHA-256 inclus ; job Pages ignoré. Vérification HTTP après fusion : le site public sert encore `2026-10-13-nine-country-be-belib-exact-candidate`. Le rapport différentiel dans Production garde 62 anciens sites DOT-NL tarifés sans identité actuelle prouvée comme résidu à investiguer avant publication publique.

## 2026-10-13 — Audit IRVE #233 fusionné, candidat Belib/Connected Kerb #82 en validation

- Data Lab #233 fusionné `2cc230af` : comparaison exacte du pin FR et de la source du 13/10. Production #82 construit localement le supplément de 4 stations / 17 EVSE Belib actifs et remplace l'assertion fixe Connected Kerb par la parité aux rapports épinglés. Premier run CI complet avec navigateur `38390558857` vert, Pages ignoré ; nouvelle CI du commit documentaire `95e8f12` en attente. Différentiel de couverture détaillé dans la PR Production : 62 anciens sites DOT-NL tarifés sans identité actuelle prouvée restent en investigation. Aucun pin public ni prix historique ambigu promu.

## 2026-10-13 — Comparaison différentielle du pin France IRVE

- Script, JSON et rapport ajoutés sur `audit/v9-irve-reconciliation-20261013` : base du 13/10 (49 185 stations, 165 129 EVSE) comparée au pin public (48 058/165 792). Une substitution perdrait 3 955 jointures Electroverse et 34 Electra tout en en gagnant 2 173 et 4 514 ; elle est refusée. Quatre stations Belib absentes du pin ont 17 EVSE exacts et actifs dans la nouvelle source ; les trois autres restent sans statut positif. Aucun prix ni pin modifié. Détails et preuves dans `docs/v9-france-irve-pinned-transition-2026-10-13.md`.

## 2026-10-13 — Pertes de jointure des catalogues directs France

- Production #81 documente la jointure au pin IRVE des catalogues directs français. BUMP 1 750/1 750, Belib 466/473, Electric 55 1/1, Freshmile 2/2, IZIVIA 54/54, Ze-Watt 39/39, Zephyre 16/16, IONITY 4/4 offres avec EVSE explicite jointes ; Loadmotion 37/41. Une offre ETotem à station explicite ne joint pas. Les sept stations Belib absentes du pin nécessitent une vérification de statut et d’identité avant une éventuelle extension de l’inventaire. Aucune offre non jointe n’est affectée par ressemblance ou proximité.

## 2026-10-13 — Offre directe Electric 55 exacte préservée

- Production #80 `ed8f470` fusionnée après CI globale/pin et smoke neuf pays verts, Pages ignoré. La source directe nationale Electric 55 ne publie aucun prix consommateur général ; une offre de checkout indépendante, déjà validée pour l'EVSE de Lons-le-Saunier `FR55CEFR39000P7PPFG1`, est bien compilée et jointe à la seule station nationale `FR55CP39000LSAP7PPFG`. Nouveau garde contre sa perte ou sa propagation aux autres stations. Place Lully et Bois-d'Arcy restent sans tarif direct exact ; leur Electroverse exact demeure applicable. Rapport Production mis à jour.

## 2026-10-13 — Frais Electric 55 omis après passage du créneau horaire

- Production #77 `fabeda6` fusionnée après CI globale/pin et régressions NL/IZIVIA vertes, Pages ignoré. Les minutes après charge sont ventilées par créneau et facturées une fois ; le résumé affiche seulement les composantes du créneau réellement facturé. L’oracle des offres EVSE exactes Place Lully/Bois-d’Arcy trouve 1,80/3,60 € contre 1,50/3,00 € avant correction au scénario 22h45 + 45 min charge + 10 min stationnement. Une comparaison nationale déterministe montre 2 222 offres Electroverse FR corrigées à la hausse parmi 3 859 offres horaires avec stationnement ; aucun montant ne baisse. Rapport Production #78 pour les limites.

## 2026-10-13 — Audit V9 : abonnement, classement, devises Tesla et contrôle global des identités

- Production #70 `ed4d34a`, #71 `323645a` et #72 `e18e58e` fusionnées après CI globale et pin vertes, Pages toujours ignoré. Les tarifs Electra+ ne sont dérivés que sur 320 grilles directes uniques. Le tri explicite devient strict. Tesla PT utilise la carte commune ; les prix Tesla GBP/CHF/MAD conservent leur devise source.
- Le contrôle des 187 362 offres eMSP FR du pin public trouve 92 850 Electra et 86 782 Electroverse rattachées à une station unique, zéro EVSE national dupliqué et zéro offre multistation ; 4 521 et 3 209 offres restent non jointes. Production #73 `269811f` a créé un nouvel identifiant candidat à sources inchangées et enregistre ce garde en CI. Production #74 `0ecb47d` corrige les unités AC IRVE (675 groupes / 663 stations), marque neuf groupes DC / six stations incalculables, et archive des captures Firefox comparatives ; CI globales et épinglées vertes, Pages ignoré. Production #75 `3a0c6ae` fusionnée après CI globales et pin vertes ; libellé source opérateur + adresse pour les titres techniques, IDs tarifaires préservés. Voir [CURRENT.md](archive/CURRENT-2026-10.md) et le rapport Production #73. Aucune publication Pages/Cloudflare.

## 2026-10-13 — Audit public V9 : restauration Electra, résumé tarifaire et carte Tesla

- Production #66 (tarifs directs Electra), #67 (résumé du tarif réellement appliqué) et #69 (Tesla Portugal en carte V9) fusionnées après CI globale et pin verts ; runs respectifs `38330916176/38330916172`, `38330924891/38330924854`, `38331242520/38331242524`. Jobs Pages ignorés.
- Production #70 en validation : Electra+ ne réduit que l'énergie de 320 stations FR à grille directe unique et vérifiée ; 201 stations à plusieurs grilles attendent une preuve d'attribution EVSE. Aucun déploiement ; pin public inchangé. Reprise détaillée dans [CURRENT.md](archive/CURRENT-2026-10.md).

## 2026-10-13 — Début de l'audit fonctionnel du site publié

- Contrôle HTTP du pin et des six stations citées. Deux prix eMSP supposés mal affectés sont liés à des EVSE exacts : Lidl Electra 0,39 €/kWh et Electric 55 Bois-d'Arcy Electra 0,084 €/min ; les offres Electroverse Electric 55 sont également exactes. La source directe Electric 55 locale reste non publiable.
- Défaut reproduit du chargement direct Electra : `kind: direct` devenait un type de prise `DIRECT`, ce qui supprimait 724 règles avant calcul. [Production #66](https://github.com/yass3705/tesla-charge-companion-production/pull/66) ouverte, test ciblé et rebuild local validés. La liaison de plusieurs grilles à chaque EVSE reste à prouver.
- Base France du site plus ancienne que celle des overlays eMSP ; remplacement brut refusé après mesure des liens restaurés et perdus. [Production #67](https://github.com/yass3705/tesla-charge-companion-production/pull/67) prépare les descriptions de tarifs utilisés ; [#68](https://github.com/yass3705/tesla-charge-companion-production/pull/68) répare le test de garde Pages devenu obsolète, fusionnée à `4f2cae2` après CI verte. Aucun nouveau déploiement.

## 2026-10-13 — Première V9 GitHub Pages publiée

- [Workflow manuel Production #38326551657](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38326551657) terminé : `candidate=success`, `deploy=success`, déploiement `7026921334` avec statut GitHub `success`. Publication autorisée et approuvée par l'utilisateur, SHA `6e3eaef101d72bf6d4855a819bcc2e4408e94528`. URL https://yass3705.github.io/tesla-charge-companion-production/ servie et redirigée vers V9, `shell-config.json` public confirme le snapshot `2026-10-13-nine-country-be-belib-exact-candidate` et FR/NL/IT/ES/CH/DE/GB/MA/BE. La validation de l'interactivité utilisateur reste post-publication, distincte du succès Pages.

## 2026-10-13 — Préparation sécurisée de la première V9 publique

- Production [PR #65](https://github.com/yass3705/tesla-charge-companion-production/pull/65) fusionnée `6e3eaef101d72bf6d4855a819bcc2e4408e94528`. Elle ajoute un workflow manuel autonome `publish-v9-pinned-pages.yml` qui reproduit exactement le snapshot de développement épinglé plutôt que la variante dynamique R14 du workflow Global Mac. [CI sans publication #38325871695](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38325871695) verte. Pages est uniquement autorisé sous `workflow_dispatch`, `publish=true` et après validation du snapshot, des neuf pays, du navigateur et des SHA-256.
- **En attente** : lancement GitHub Actions par utilisateur authentifié, puis vérification du job Pages et de l'URL; aucun lancement, aucune publication live affirmée.

## 2026-10-13 — Vérification finale du pin après les changements UI

- Production `main=9631f4b` ; pin source neuf pays inchangé. [Run épinglé 38324386726](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38324386726) vert : neuf pays + Tesla, 2 442 fichiers et 743 661 633 octets vérifiés. CI globale navigateur #38324386772 verte ; Pages toujours sur `796e7fca` du 11 octobre. Les artefacts #60 et #64 diffèrent par le code Production, pas par les SHA Data Lab/Stable épinglés.

## 2026-10-13 — Voies tarifaires Tesla, libellés et PR obsolètes

- Production [#61](https://github.com/yass3705/tesla-charge-companion-production/pull/61) fusionnée (`1b23b11`) : Direct/Electra/Electroverse restent visibles aussi sur Tesla, même sans prix ; CI PR et `main` global/pin verts, Pages ignoré. [#62](https://github.com/yass3705/tesla-charge-companion-production/pull/62) fusionnée (`a56f6d0`) : frais fixes, blocs, minimums, paliers et frais différés affichés sans changer les montants ; CI PR et `main` global/pin verts.
- [Production #63](https://github.com/yass3705/tesla-charge-companion-production/pull/63) fusionnée (`a0db2fb`) : refus des conversions sans fichier FX daté et sourcé, tests ciblés, CI PR et `main` global/pin verts. [#64](https://github.com/yass3705/tesla-charge-companion-production/pull/64) fusionnée (`9631f4b`) pour le libellé `Prix calculé` ; première CI globale a trouvé une assertion navigateur littérale périmée, corrigée au commit `42bc3e2`, relance PR et `main` globale/pin vertes. [Run Electroverse 38323475271](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38323475271) : checkpoint partiel 319/1 427, arrêt au budget de 49 erreurs API comme la partition 12 précédente ; registre national 1 550/22 818, aucun manifeste. Suspendre les appels en attente d'une correction fondée. Aucun Pages/Cloudflare.
- Data Lab #72 (bootstrap REVE historique), #104 (ancien overlay PD1) et #123 (ancien état PARERA) fermées après comparaison avec les workflows, l'overlay et la classification FR plus récents sur `main`. Les autres PR restent ouvertes tant que leurs changements propres n'ont pas de validation sur les sources actuelles ; Production #28 a reçu le lien vers les ports ciblés #59/#61/#62. Aucun Pages/Cloudflare.

## 2026-10-13 — Bélib exact et reprise Electroverse

- Production [#59](https://github.com/yass3705/tesla-charge-companion-production/pull/59) fusionnée (`f923054`), 1 419 règles Bélib liées aux EVSE officiels ; moteur Production corrigé pour conserver l'identité et la puissance du connecteur. Six checks PR et quatre suites `main` réussis ; Pages ignoré.
- Production [#60](https://github.com/yass3705/tesla-charge-companion-production/pull/60) fusionnée (`2a76090`), nouveau pin de développement à neuf pays `2026-10-13-nine-country-be-belib-exact-candidate`, mêmes sources Data Lab/Stable. [CI PR 38322048812](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38322048812) et `main` #38322194033/#38322193937 vertes, 2 442 empreintes vérifiées ; ancien candidat préservé. Aucun Pages/Cloudflare.
- Data Lab [#219](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/219) ouverte en brouillon pour le filtre de connecteurs Electroverse FR ; ancienne #191 fermée après portage. Tests et scan public verts, mais recensement EVSE national incomplet (5/16 partitions et aucun manifeste) : pas de fusion ni de pin. La PR Production #28 reste en revue pour ses changements distincts.

## 2026-10-13 — Lots 2 et 3 : GeniePoint, pin et preuve d'abonnement

- Production [#56](https://github.com/yass3705/tesla-charge-companion-production/pull/56) fusionnée `a3a56c8a` : 46 offres walk-up GeniePoint exactes en plus, 281/1 138 prises tarifées, 857 sans montant ; CI global/pin verts, Pages ignoré. [#57](https://github.com/yass3705/tesla-charge-companion-production/pull/57) fusionnée `15309bf0` : nouveau pin de développement immuable `2026-10-13-uk-geniepoint-ad-hoc-candidate` validé sur PR ; anciens pins conservés. Ubitricity/Evyve bloqués par périmètre fournisseur, Zest/ChargePoint sans preuves tarifaires complètes.
- Data Lab [#203](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/203) fusionnée `047e1911` après tests, scan public et collecte Powerdot officielle ; remises Electroverse conservées comme métadonnées non tarifaires par EVSE. [Inventaire international](../docs/v9-emsp-international-coverage-differential-2026-10-13.md) : seuls les overlays FR ont une source exacte épinglée. Production [#58](https://github.com/yass3705/tesla-charge-companion-production/pull/58) fusionnée `6926c98b` après CI candidate/global/r9 verte : neuvième pays BE et 41 706 offres ad-hoc énergie seule TTC, 28 337 EVSE pris en charge sans montant ; nouveaux et anciens pins conservés. Runs `main` post-fusion encore à relever. Aucun Pages/Cloudflare.

## 2026-10-13 — Lot 1 V9 : échecs historiques différenciés, rejeu DOT-NL réparé

- Production `9bedc84` déjà fusionné corrige le doublon navigateur UK PCPR ; global, Midhope, pin et r9 verts sur `160e2e2`. La [PR #55](https://github.com/yass3705/tesla-charge-companion-production/pull/55) fusionnée en `cbe4dd286` corrige seulement l'assertion du rejeu DOT-NL figé : 24 connecteurs USD/XXX restent sans offre EUR, les 161 485 autres restent calculables dans chacun des six profils ; [CI 38318304587](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38318304587) réussie. La PR historique #45, dont le merge aurait régressé le candidat, est fermée avec justification. Aucun déploiement Pages/Cloudflare, aucun changement de pin ; détails et reprise dans [CURRENT.md](archive/CURRENT-2026-10.md).

## 2026-10-12 — Collecte Powerdot réelle validée sans publication

- [Run Data Lab 38298531234](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38298531234) terminé success : scan public, tests, collecte live et assertion CPO/eMSP réussis ; Powerdot Electroverse France 22 % pour 1,99 €/mois, direct CPO QR/station sans tarif national unique. Inventaire statique de 6 636 lignes, non live ; [artefact de collecte 11769846643](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38298531234/artifacts/11769846643). Aucun push de donnée canonique ni promotion Production ; correction contenue dans la PR #203 jusqu'à fusion validée.

## 2026-10-12 — Préparation Powerdot et IONITY dans la mémoire partagée

- Preuve d'abonnement Electroverse officielle : Powerdot FR 22 %, ES 29 %, BE 30 %, PT 25 % (1,99 €/mois) et IONITY France 40 % (11,99 €/mois indicatifs) ; aucune valeur de remise ne se substitue à un prix eMSP par EVSE.
- Branche Data Lab `fix/electroverse-subscriptions-powerdot-ionity-20261012` : correction de l'analyse de page par opérateur/pays, assert Powerdot 22 %, tests déterministes et registre de preuves `data/emsp/electroverse_subscription_public_evidence_202610.json`. Statut non fusionné, ni déploiement V9 ni changement historique.
- [Première CI PR #203](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38295400173) : 5/6 tests réussis ; le remplacement global `1,99 €` modifiait par erreur le montant IONITY `11,99 €` dans la fixture. Test corrigé par commit `7524144d`; contrôle complet non encore attesté.
- IZIVIA FAST/Express : [run 38288551568](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38288551568) réussi ; le FAST national était alors bloqué sur tarification et rapprochement. La résolution ultérieure 616/616 et sa promotion de développement sont consignées dans l'entrée IZIVIA plus bas.

## 2026-10-12 — Ubitricity : condition des frais après charge confirmée

- Data Lab [#215](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/215) fusionnée en `c7d8c9a40`, run 38311301464 réussi avec 17 tests. Production [#54](https://github.com/yass3705/tesla-charge-companion-production/pull/54) fusionnée en `160e2e22a` ; six checks PR et cinq runs `main` réussis, dont le global 38311766949. Le constructeur évite désormais le doublon `uk-pcpr.js` qui cassait le global sur le `main` précédent. Pages ignoré ; source Ubitricity inactive faute de collecte PCPR fraîche.
- L'utilisateur a vérifié sur le site PAYG que les frais des prises 7–22 kW ne commencent qu'après 60 minutes suivant la fin de recharge si le véhicule reste branché, et ne s'appliquent qu'entre 8 h et 20 h. La page officielle confirme 5 p/min. Le validateur remplace les anciens champs ignorés par V9 par `postChargeFee` avec grâce et exemption nocturne ; la nouvelle référence `b02a...` peut être évaluée seulement après collecte PCPR fraîche et identité exacte. Les 33 restent hors classement dans le snapshot actuel. Voir [l'audit](../docs/uk-ubitricity-rejected-tariffs-audit-2026-10-12.md).

## 2026-10-12 — IZIVIA FAST : 616/616 intégrées au pin de développement V9

- [CI exhaustive #38308710299](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38308710299) : 616/616 stations jointes, 1 212 tarifs directs, 0 erreur. [CI combinée FR + UK #38309263354](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38309263354) réussie, ainsi que la [CI de promotion #38309567151](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38309567151) (browser, manifeste, sécurité des pins). 12 affectations CHAdeMO non prises en compte.
- [Production PR #52](https://github.com/yass3705/tesla-charge-companion-production/pull/52) fusionnée `91b8273acac18dbea4f66fa65f8ee42b24690410` et pin développement `2026-10-12-izivia-fast-direct-candidate` contrôlé sur `main`, Data Lab `66ec5a67b5498a5e95ff5896d2d7b9ebc25fde60`. **Pas de Pages/release.** Anciennes versions de retour arrière conservées.

## 2026-10-12 — Rectification de la priorité PCPR Ubitricity

- Data Lab [#212](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/212) fusionnée en `eb0443662` et Production [#53](https://github.com/yass3705/tesla-charge-companion-production/pull/53) en `150f77c`. Run Ubitricity Data Lab 38309335991 réussi ; quatre checks PR et cinq runs Production post-fusion réussis. Le job Pages a été ignoré ; dernier déploiement `796e7fca`. Aucun nouveau prix Ubitricity actif.
- La règle OCPI est le premier élément compatible par dimension, dans l'ordre publié. L'ancien constat de conflit lundi 20 h–minuit sur 183 prises reposait sur une priorité erronée à la fenêtre courte et est retiré ; le PAYG devient un diagnostic. Les 33 prises à nouvelle référence publique sont 21 prises de 7,4 kW et 12 de 22 kW. Leurs composantes `PARKING_TIME` (2,46/2,52 GBP/h hors TVA, pas 60 s) ne détaillent pas la grâce et la plage horaire annoncées officiellement. Source V9 inactive faute de collecte PCPR fraîche. Voir [l'audit rectifié](../docs/uk-ubitricity-rejected-tariffs-audit-2026-10-12.md).

## 2026-10-12 — Ubitricity UK : correction du validateur et preuve des blocages résiduels

- Audit officiel public des 458 prises rattachées aux trois références PCPR rejetées : 202 prix désormais corroborés à la prise après TVA et priorité de la fenêtre courte, 183 avec conflit lundi soir, 33 avec nouvelle référence et frais de stationnement, 39 sites déplacés et un détail indisponible. Voir [le dossier source](../docs/uk-ubitricity-rejected-tariffs-audit-2026-10-12.md). Le run PCPR quotidien 38231569077 renvoie toujours 0 site / 0 tarif avec le jeton actuel. Correctif du validateur et tests fusionnés via [#209](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/209) (`a1efdd75f`) ; [run post-fusion 38307222593](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38307222593) réussi, appels au CPO et persistance ignorés. Source Production inactive, aucune publication.

## 2026-10-12 — Récupération IZIVIA FAST (candidate)

- [Run historique 38271411552](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38271411552) : 482 stations tarifées sur 620, 76 erreurs tarifaires, 59 non-appariements carte et 65 fiches carte en échec. Hypothèse testée : interruptions/rate limit de l'API pendant les requêtes concurrentes, non disparition nécessaire des sites.
- Branche Data Lab `fix/izivia-fast-recover-map-prices-20261012` : quatre workers, repasse séquentielle des détails et prix échoués, rapports de récupération, aucun tarif inventé. [Validation nationale sans publication 38299651696](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38299651696) déclenchée ; décision de fusion suspendue à la validation effective et aux preuves.
- [Validation effective run #38299651696](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38299651696) **success** : 620 stations et tarifs directs officiels, 616 avec connecteurs éligibles, quatre sans connecteur pris en charge. Détails carte 0 échec, aucune repasse sollicitée, couverture précédente 482 → 616 (+134). 665 codes carte, 45 codes carte hors inventaire ; pas d'élargissement des correspondances exactes. [Artefact](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38299651696/artifacts/11769129182). Le succès de la première passe ne prouve pas l'utilisation des retries. Aucune promotion Production.

## 2026-10-12 — Vingt CPO UK intégrés prudemment au candidat, Ubitricity toujours bloquée

- Data Lab [#207](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/207) fusionnée en `0942299c4`, puis Production [#51](https://github.com/yass3705/tesla-charge-companion-production/pull/51) en `660fe0b`. Les quatre checks de PR et cinq runs Production post-fusion ont réussi ; [run global 38304183240](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38304183240), Pages ignoré. Le dernier déploiement Pages reste `796e7fc` du 11 octobre. L'audit de 31/32 CPO présents concerne le candidat construit, pas le site publié. La PR documentaire #206 conflictuelle a été fermée après reprise de ses preuves dans #207.
- La consolidation précédente a été fusionnée via Data Lab [#204](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/204) (`f54dd4954`) puis Production [#50](https://github.com/yass3705/tesla-charge-companion-production/pull/50) (`4aa88f5ee`). Les cinq runs Production post-fusion ont réussi, Pages ignoré ; dernier déploiement connu `796e7fca`. La note de la PR documentaire #206 est reprise dans `CURRENT.md` après conflit avec des changements indépendants.
- La collecte publique GeniePoint a été épinglée en Data Lab : 306 sites, 1 138 prises, 530 tarifs et zéro référence tarifaire manquante. Le candidat Production ne classe que 235 offres exactes TTC. Les 19 autres CPO intégrables du lot sont traités comme prix vérifiés, inventaire de prises sans prix ou sites sans identité de prise, selon leurs preuves. Le [dossier Production](https://github.com/yass3705/tesla-charge-companion-production/blob/feat/uk-direct-ocpi-batch-20261012/docs/V9_UK_21_CPO_FOLLOWTHROUGH_20261012.md) détaille les limites.
- Audit du build global local : 31 des 32 CPO terminés présents en inventaire, 15 avec au moins une offre ; Ubitricity reste inactive sous blocage support. Tests du snapshot, manifeste, parité Stable et runtime multi-pays réussis. Aucune publication Pages. Les branches de travail doivent encore passer la CI GitHub avant fusion.

## 2026-10-12 — Candidat UK publié en PR de revue, quatre checks Production réussis

- [Data Lab #204](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/204) et [Production #50](https://github.com/yass3705/tesla-charge-companion-production/pull/50) ouvertes après accord utilisateur, non fusionnées. La CI de #50 a corrigé successivement la compatibilité des pins historiques, la parité Stable et les chemins relatifs des tests. Le [run global 38298692518](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38298692518), r9, développement épinglé et Ubitricity ont réussi ; job Pages ignoré. Le dernier déploiement Pages reste `796e7fca` du 11 octobre.
- Le candidat local final sous Data Lab `2ea858eeb` et Stable `3b2d4776` passe la parité, le manifeste SHA-256 et le smoke runtime. Les 21 CPO terminés absents du runtime restent un écart ouvert ; aucune promotion du pin de développement ni publication Pages.

## 2026-10-12 — Audit de couverture UK et candidat Connected Kerb/Allego local

- Les preuves du jour sont rassemblées dans `docs/uk-cpo-consolidation-2026-10-12.md`. Le candidat Production local intègre les 8 100 prises Connected Kerb validées et épingle Allego avec son audit ; Source EV et Midhope sont contrôlés. ChargePoint conserve zéro prix direct promu ; les trois références Ubitricity rejetées n'ont pas de nouvelle preuve.
- Contrôle de publication : 32 CPO marqués terminés, 11 présents dans des sources V9 actives, 9 avec au moins une offre, 21 absents. La publication UK complète reste ouverte. Branches locales `feat/uk-consolidation-20261012` dans Production et Data Lab, sans synchronisation GitHub ni déploiement Pages.

## 2026-10-12 — Source EV publié dans les pipelines Data Lab et Production, sans Pages

- Data Lab [#201](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/201) fusionnée (`dd53905ab`), puis [collecte 38294034888](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38294034888) réussie avec audit et scan public ; commit de données `054c48cbe`, 36 stations et 323 connecteurs exacts. La collecte continue quotidiennement à 03:43 UTC.
- Production [#49](https://github.com/yass3705/tesla-charge-companion-production/pull/49) fusionnée (`1f1b593b`) après quatre checks réussis. Le [run global post-fusion 38294581197](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38294581197) a réussi avec Source EV et le parcours navigateur ; Pages ignoré. Dernier déploiement Pages inchangé à `796e7fc` ; aucune promotion du pin de développement.

## 2026-10-12 — Source EV quotidien validé localement, Evyve transmis au support

- Le [run Source EV 38289984508](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38289984508) a collecté 36 sites publics actifs et 321 connecteurs Type 2/CCS avec prix exact. L'audit indépendant et son ajout au workflow quotidien sont préparés sur `feat/source-ev-daily-audit-20261012` (`d099e7a10`, puis fusion locale `8da6c953b`) ; l'activation candidate sous pin et audit concordants est préparée dans Production sur `feat/v9-source-ev-integration-20261012`. Build local avec les SHA Stable `3b2d4776` et Data Lab `8da6c953b`, validateur, manifeste et smoke runtime Alloa réussis. Scan public du dépôt Data Lab réussi. Aucun changement n'est encore publié depuis ces branches locales.
- Le [run Evyve 38288653559](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38288653559) prouve que le jeton distinct renvoie pourtant 869 sites Blink ; le collecteur a rejeté cette réponse. L'utilisateur sollicitera le support pour corriger le périmètre Evyve/GB*EVY.

## 2026-10-12 — Compatibilité historique r9 Electra préparée localement

- Le [workflow r9](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38181406471) exigeait l'overlay Electroverse EVSE compilé introduit après son pin Data Lab `fece067b`. La branche Production locale `fix/v9-r9-electra-historical-overlay`, commit `6474b5b`, recompile uniquement les sources r9 vérifiées, contrôle les rejets et conserve les gardes complètes des snapshots récents. Voir la [preuve technique Production](https://github.com/yass3705/tesla-charge-companion-production/blob/fix/v9-r9-electra-historical-overlay/docs/R9_ELECTRA_HISTORICAL_CI.md) après publication autorisée.
- Reconstruction, parité, manifestes, graphe, smoke et tests tarifaires locaux réussis. NL r9 reste sans résultat Amsterdam en mode hors ligne ; r8 manuel reste incompatible séparément. Aucun push, PR, fusion, promotion ou déploiement n'a été effectué pour ce correctif.

## 2026-10-12 — Vérifications GitHub avant fusion des PR #195 et #39

- [Production #40](https://github.com/yass3705/tesla-charge-companion-production/pull/40) fusionnée dans `main` par `c48ad07aeb4085606e205ce0fdb59fa33253ddce` ; [run RC1 38178557177](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38178557177) réussi sur l'artefact historique figé. Ancien timeout expliqué par l'incompatibilité test/contrat RC1.
- [Production #39](https://github.com/yass3705/tesla-charge-companion-production/pull/39) mise à jour au HEAD `e5ea99cb0bbcdb35c921b914ba509c56846877c3` : [audit DE](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38180622767), [Ubitricity](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38180625542), [candidat épinglé + navigateur](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38180625476), [global V9 + navigateur](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38180625622) tous réussis ; étapes Pages et job deploy ignorés.
- La [PR Data Lab #195](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/195) reste uniquement documentaire. La fusion à venir changera le SHA de `main` Data Lab sans forcément modifier les deux fichiers nationaux DE ; tout nouvel identifiant checkout doit être enregistré explicitement dans le manifeste de provenances de Production #39 **après vérification des identités des blobs**. Ne pas neutraliser ce contrôle fail-closed.
- Limite toujours signalée : provenance de l'archive source Electra historique absente et contrôles du manifeste compilé/tuiles sur le pin autorisé. Aucune publication V9 ni promotion de snapshot autorisée par ces opérations.

## 2026-10-11 — Correction locale de la provenance IONITY allemande

- [Run Production 38172211767](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38172211767) échoué sur le candidat de développement immuable : 199/3 observés contre 200/4 imposés par une assertion plus récente. Son artefact uploadé n'est pas validé. Aucun déploiement Pages.
- Branche Production locale `fix/de-ionity-snapshot-provenance`, commit `548ae48068e78f8980324401a43ce98c9bff880e` : manifeste de provenance IONITY, vérification du checkout épinglé, comptes et identités fail-closed, tests des générations historiques et récentes, validation du snapshot reconstruit et rectification du format Electra historique. Les huit sites ambigus demeurent en quarantaine ; aucune base Data Lab n'a changé. Mémoire préparée sur `docs/de-ionity-provenance-ci-local`, sans push ni PR.

## 2026-10-11 — Revalidation des PR avant fusion

- Production [#36](https://github.com/yass3705/tesla-charge-companion-production/pull/36) : merge local sans conflit de `origin/main=226530f6` (PR #37 et #38) dans la branche tarifaire, commit `ee4f9deee5e03d8c36d42d08248a06f908330cda`. Les validations tarifaires et les gardes Pages coexistent ; r8 reste manuel. Data Lab [#194](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/194) reste basé sur son `origin/main` actuel.
- Snapshot candidat local `2026-10-11-r36` construit avec les commits exacts Stable `b1284080` et Data Lab `01f6c2a1`, puis validé. Tests ciblés locaux réussis pour fuseaux, OCPI, SOC80, Tesla, Midhope, Electroverse, regroupements, smoke multinationaux et protection Pages. [CI PR 38171626049](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38171626049) réussie, parcours navigateur compris ; étapes et job Pages ignorés. Playwright absent localement, donc parcours navigateur local non exécuté. Aucun artefact `dist/` suivi, déploiement ni fusion.

## 2026-10-11 — Revue corrective des PR tarifaires

- Production [#36](https://github.com/yass3705/tesla-charge-companion-production/pull/36), commit `ca8e3e55ddb7a0f017fc564b4f457a46c831ea7b` : priorité des fuseaux source, tests DST/date/chronologie, exclusion des totaux incomplets des classements et distinction Tesla corrigées localement ; validation CI à relever après push.
- Data Lab [#194](https://github.com/yass3705/tesla-charge-companion-data-lab/pull/194) : critères actuels de l'interface ajoutés à la [politique](../docs/v9-pricing-result-labels-policy-2026-10-10.md) sans réécrire la décision historique. Stable reste aligné ; Updater Test a avancé d'un commit indépendant sur `origin/main`, laissé intact.
- Après push : [validation Production 38166416425](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38166416425) réussie, job Pages ignoré ; [build r8 38166413200](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38166413200) bloqué par l'overlay Electroverse épinglé absent. Aucun déploiement Pages de la PR observé ; dernier déploiement `main=796e7fc`.

## 2026-10-11 — PR de revue et correction de fixture CI

- GitHub a refusé les premiers SHA locaux à cause d'un e-mail d'auteur privé. Les commits ont été recréés avec l'adresse GitHub `noreply` sans changer la logique. PR Production #36 et Data Lab #194 ouvertes et liées, sans fusion.
- Build r8 historique échoué sur un overlay Electroverse épinglé absent ; validation PR Production échouée après les tests runtime sur une fixture navigateur omettant `result.complete:true`. Commit Production `1dda721` corrige cette fixture et a été poussé pour revérification. Le job Pages de la validation PR était `skipped` ; aucun nouveau déploiement confirmé.
- Validation PR Production relancée sur `1dda721` : [run 38165386824](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/38165386824) `success`, parcours navigateur réussi ; configuration Pages, upload et déploiement `skipped`. Le dernier déploiement Pages observé reste celui du SHA `796e7fc`, antérieur aux PR.

## 2026-10-11 — Revue ciblée avant commits locaux

- Nouveau fetch sans avance distante dans les quatre dépôts. Revue OCPI : `pricing.timeZone` appliqué ; fuseau manquant ou invalide sur règle horaire désormais incalculable ; cas DST dans les deux sens et passage de minuit testés. SOC80 et classement par catégorie revérifiés. Commit Production local `7b471d6` sur `fix/v9-tariff-labels-local` ; `dist/` exclu du commit. Publication toujours soumise à accord.

## 2026-10-11 — Validation Node 22 et branches locales de correction

- Fetch des quatre dépôts ; Data Lab avancé en fast forward au commit `01f6c2a1d`. Branches locales `fix/v9-tariff-labels-local` (Production) et `docs/v9-tariff-labels-validation-local` (Data Lab).
- Tests Midhope et frais différés relancés localement sous Node 22. Le build local Production a débloqué SOC80 et OCPI ; OCPI a révélé que la règle `pricing.timeZone` n'était pas appliquée par le moteur. Rectification des libellés dans la politique Data Lab et correction locale du bridge/moteur Production. Snapshot local validé, SOC80, OCPI (aussi sous `TZ=UTC`), classements par catégorie et Midhope passent ; aucun push, workflow ni déploiement.

## 2026-10-11 — Continuité commune en préparation

- Nouveau fetch des quatre dépôts ; #192 est fusionnée dans Data Lab `main=b5ef9caf8`, les trois autres `main` n'ont pas avancé. Data Lab local a été avancé sans fusion depuis `28f1aba30`.
- Branche documentaire `docs/tcc-v9-agents-continuity` issue de ce `main` : ajout d'un `AGENTS.md` versionné et compléments ciblés du protocole de reprise. Aucun ancien `AGENTS.md` n'était présent à la racine de `/Users/yassine/Projects/TCC` lors de l'inspection ; le lien symbolique local pointe vers la référence Data Lab.

## 2026-10-11 — Préparation de la première publication

- Branche locale Data Lab `docs/tcc-v9-shared-memory` créée à partir de `main=28f1aba30` ; publication et fusion soumises à validation distincte. Seuls `memory/README.md`, `memory/CURRENT.md` et `memory/HISTORY.md` appartiennent à cette préparation.
- Références directes vers la documentation du dépôt privé retirées de l'index public ; contrôle de confidentialité et déclencheurs Actions vérifiés avant commit local.

## 2026-10-11 — Synchronisation locale autorisée et vérification fonctionnelle

- Nouveau fetch ; contrôle d'ascendance, d'absence de modifications suivies et d'absence de collision `memory/` avec Data Lab distant. Pull en avance rapide réussi dans Data Lab (24 commits), Stable (2) et Updater Test (1) ; Production était déjà à jour. SHA finaux dans [CURRENT.md](archive/CURRENT-2026-10.md). Aucun commit, push, workflow ou déploiement effectué.
- Lecture HTTP du shell V9 public : `snapshotId=2026-10-11-r38134963436`, candidat Stable `ce1b2649666de6528cecea0bcf7c87ef248e4483`. Développement Production distinct : `2026-10-03-nl-datalab-candidate` / Data Lab `40806cdd10c428579ed7c6b0bbecca0a01b70d12`.
- Vérification statique du moteur : frais différés non prouvés → `complete:false`; Midhope utilise `Europe/London` et la garde du 24 octobre est retirée par l'adaptateur. L'interface et les métadonnées du registre gardent des libellés antérieurs ; écarts décrits dans `CURRENT.md`.
- Tests Midhope non exécutables sur ce Mac : `node` disponible est v6.7.0, sans support du programme de tests `.mjs` ni de `--test`. Les tests du dépôt n'ont donc pas été déclarés passés localement.

## 2026-10-11 — Audit distant en lecture seule

- `git fetch origin` dans les quatre dépôts : Production inchangé ; Data Lab +24 commits ; Stable +2 ; Updater Test +1. Aucun commit local absent de GitHub, aucun pull/commit/push effectué. Les SHA et les sujets sont dans [CURRENT.md](archive/CURRENT-2026-10.md).
- La dernière archive de couverture France distante est un audit validé, non une publication V9. L'index des règles a été complété avec les politiques EVSE actif, frais différés, captures Electra et UK Midhope.
- Points non résolus : divergence de vocabulaire des libellés, garde Midhope annulée par rectification tardive, sections de statut Production périmées et preuve contractuelle absente pour 78 offres Electra eMSP.

## 2026-10-11 — Initialisation locale

- Inventaire des quatre dépôts sur `main`, arbres propres, sans interrogation distante. SHA consignés dans [CURRENT.md](archive/CURRENT-2026-10.md).
- Création d'un index transversal vers les documents existants et d'une procédure de reprise Mac/mobile. Aucun code métier, donnée ou workflow modifié ; aucune publication effectuée.
- Point de cohérence à traiter : terminologie des ambiguïtés entre le périmètre eMSP et la politique détaillée des libellés (voir `CURRENT.md`).

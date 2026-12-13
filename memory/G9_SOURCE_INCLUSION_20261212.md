# Inclusion des sources TCC sur GitHub Pages — 12 décembre 2026

Le [run 49013311674](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49013311674) a lu la configuration, le manifeste et les deux registres à l’adresse définitive. Les SHA-256 du registre de sources et du journal de renouvellement correspondent aux manifestes. Le registre de collecte de référence comporte 135 entrées, dont des agrégats, des méthodes d’acquisition et des sources internes. Les 63 lignes du registre d’exécution décrivent des adaptateurs et des fichiers. Les deux inventaires ne partagent pas une correspondance univoque.

Le site annonce `2026-12-12-r48989154135`. Son moteur attend `353ddb6b572cd1d141d37fd9b51e958b16f457749440d1093e36f8705a5c4156`. La branche de données indique `3920277fd9b5158799db4a021ac2875b618170d2` avec le moteur `b7d4060582722139aaf1bf08fccb8bffa698516e06160469635e85538d4cb66e`. Le contrôle du navigateur écarte cette génération incompatible et conserve les données intégrées à GitHub Pages. Le reçu REVE intégré est daté de 14:44:03 UTC, contre 16:53:16 UTC dans le pack distant. Le [déploiement du moteur compatible](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/48994270558) attend toujours le contrôle GitHub Pages.

Le contrôle de manifestes couvre les chemins d’entrée déclarés par chaque source active. Aucun de ces chemins n’est absent. `user-stations` dépend du navigateur et ne déclare aucun fichier publié. La présence d’un fichier certifie son inclusion dans le manifeste. La couverture tarifaire, la lecture de chaque tuile et l’admission de chaque EVSE restent des contrôles distincts.

| Pays | Actives | Désactivées | Reçu accepté | Reçu partiel | Référence sans reçu récent |
| --- | ---: | ---: | ---: | ---: | ---: |
| FR | 24 | 8 | 2 | 0 | 22 |
| NL | 1 | 2 | 1 | 0 | 0 |
| BE | 1 | 0 | 0 | 0 | 1 |
| DE | 2 | 0 | 0 | 0 | 2 |
| ES | 2 | 0 | 0 | 1 | 1 |
| IT | 4 | 0 | 0 | 0 | 4 |
| CH | 3 | 0 | 0 | 0 | 3 |
| GB | 7 | 2 | 2 | 0 | 5 |
| MA | 5 | 0 | 1 | 0 | 4 |
| Transversales | 2 | 0 | 0 | 0 | 2 |
| Total | 51 | 12 | 6 | 1 | 44 |

## Registre effectivement servi

| Source runtime | Pays | État | Date UTC de l’extraction intégrée | Reçu Data Lab |
| --- | --- | --- | --- | --- |
| `tesla-global` | * | Référence sans reçu récent | — | — |
| `france-national` | FR | Reçu accepté | 2026-12-11 18:14:17 | [48844964109](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48844964109) |
| `france-crosswalk` | FR | Référence sans reçu récent | — | — |
| `france-provider-crosswalk` | FR | Référence sans reçu récent | — | — |
| `france-irve-dynamic` | FR | Référence sans reçu récent | — | — |
| `france-canonical-direct-offers` | FR | Référence sans reçu récent | — | — |
| `france-belib-offers` | FR | Référence sans reçu récent | — | — |
| `france-e55c-offers` | FR | Référence sans reçu récent | — | — |
| `france-etotem-offers` | FR | Référence sans reçu récent | — | — |
| `france-qovoltis-offers` | FR | Référence sans reçu récent | — | — |
| `france-freshmile-offers` | FR | Référence sans reçu récent | — | — |
| `france-bump-offers` | FR | Référence sans reçu récent | — | — |
| `france-izivia-offers` | FR | Référence sans reçu récent | — | — |
| `france-loadmotion-offers` | FR | Référence sans reçu récent | — | — |
| `france-zewatt-offers` | FR | Référence sans reçu récent | — | — |
| `france-zephyre-offers` | FR | Référence sans reçu récent | — | — |
| `france-emsp-offers` | FR | Désactivée | — | — |
| `france-ionity-offers` | FR | Référence sans reçu récent | — | — |
| `ionity-direct-france` | FR | Désactivée | — | — |
| `atlante-direct-france` | FR | Référence sans reçu récent | — | — |
| `powerdot-direct-france` | FR | Référence sans reçu récent | — | — |
| `belib-direct-france` | FR | Désactivée | — | — |
| `e55c-direct-france` | FR | Désactivée | — | — |
| `etotem-direct-france` | FR | Désactivée | — | — |
| `netherlands-dotnl` | NL | Désactivée | — | — |
| `netherlands-direct-offers` | NL | Désactivée | — | — |
| `spain-reve` | ES | Référence sans reçu récent | — | — |
| `spain-reve-offers` | ES | Reçu partiel | 2026-12-12 14:44:03 | [48987047689](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48987047689) |
| `italy-pun` | IT | Référence sans reçu récent | — | — |
| `italy-verified-offers` | IT | Référence sans reçu récent | — | — |
| `switzerland-national` | CH | Référence sans reçu récent | — | — |
| `switzerland-verified-offers` | CH | Référence sans reçu récent | — | — |
| `morocco-evgo-native` | MA | Reçu accepté | 2026-12-12 11:52:38 | [48970917215](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48970917215) |
| `morocco-fastvolt-public` | MA | Référence sans reçu récent | — | — |
| `morocco-kilowatt-public` | MA | Référence sans reçu récent | — | — |
| `morocco-totalenergies-hosts` | MA | Référence sans reçu récent | — | — |
| `allego-uk-pcpr-direct` | GB | Référence sans reçu récent | — | — |
| `user-stations` | * | Référence sans reçu récent | — | — |
| `morocco-shell-al-jazira` | MA | Référence sans reçu récent | — | — |
| `germany-production-snapshot` | DE | Référence sans reçu récent | — | — |
| `germany-ionity-isolated-r8` | DE | Référence sans reçu récent | — | — |
| `uk-production-open-feeds` | GB | Référence sans reçu récent | — | — |
| `uk-gridserve-pcpr-direct` | GB | Reçu accepté | 2026-12-11 19:46:20 | [48861627635](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48861627635) |
| `uk-ubitricity-pcpr-payg` | GB | Désactivée | — | — |
| `uk-connected-kerb-guest-direct` | GB | Référence sans reçu récent | — | — |
| `uk-connected-kerb-midhope-guest-verified` | GB | Référence sans reçu récent | — | — |
| `uk-eco-movement-pcpr-cpo-direct` | GB | Désactivée | — | — |
| `uk-blink-pcpr-direct` | GB | Reçu accepté | 2026-12-11 19:46:22 | [48861627635](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48861627635) |
| `uk-source-ev-pcpr-direct` | GB | Référence sans reçu récent | — | — |
| `france-electra-platform` | FR | Référence sans reçu récent | — | — |
| `france-electroverse-r8` | FR | Référence sans reçu récent | — | — |
| `france-ionity-r8` | FR | Référence sans reçu récent | — | — |
| `italy-atlante-r8` | IT | Référence sans reçu récent | — | — |
| `italy-ionity-r8` | IT | Référence sans reçu récent | — | — |
| `switzerland-avia-r8` | CH | Référence sans reçu récent | — | — |
| `france-izivia-fast-connector-correction` | FR | Désactivée | — | — |
| `france-izivia-fast-direct-exact` | FR | Désactivée | — | — |
| `france-electra-direct-exact` | FR | Référence sans reçu récent | — | — |
| `france-spie-metropolis-direct-exact` | FR | Désactivée | — | — |
| `netherlands-dotnl-national` | NL | Reçu accepté | 2026-12-11 19:46:49 | [48861627635](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48861627635) |
| `belgium-nap-national` | BE | Référence sans reçu récent | — | — |
| `france-e55c-exact` | FR | Référence sans reçu récent | — | — |
| `france-labornebleue-live` | FR | Reçu accepté | 2026-12-12 03:26:35 | [48925046608](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48925046608) |

## Écarts confirmés avec les versions précédentes

- IZIVIA FAST et SPIE Métropolis ont des entrées exactes désactivées. Le workflow global reprend `2026-10-06-r14-complete-left-join.json`, qui omet les activations présentes dans `2026-10-15-v9-tesla-mac-ingress-verified.json`.
- EnergyVision officiel Belgique figure dans la configuration précédente et n’a aucune entrée distincte dans le registre publié. La Belgique est servie par le NAP. La présence d’une station EnergyVision via le NAP ne certifie pas la reprise des tarifs officiels.
- Le supplément Bélib et les deux compléments Bump de la précédente configuration sont absents du profil global. Le registre maintient les routes Bélib et Bump générales. L’audit n’attribue pas la couverture des anciens compléments à ces routes.
- Electra et Electroverse disposent de routes tarifaires françaises actives, avec jointure IRVE contrôlée. Le site ne démontre ni l’admission des derniers relevés ni la couverture des autres pays pour ces canaux.
- Certaines routes désactivées ont une route de remplacement active. Cela concerne notamment DOT-NL et IONITY France. Une ligne désactivée ne compte donc pas automatiquement comme un opérateur absent.

## Extractions repérées dans Data Lab

La recherche par le nom standard du ZIP porte sur les 135 identifiants de `v9_rebuild/sources.json`. Elle trouve 101 identifiants avec une archive encore disponible sous ce nom. Les 34 autres peuvent utiliser un nom spécialisé, une archive expirée ou un processus sans archive de collecte. La date ci-dessous correspond à la création de l’artefact. La qualification de son contenu et sa consommation runtime doivent être confirmées avec le reçu.

Exemples d’écarts avec le site audité. Les artefacts IRVE France (16627354373), DOT-NL (16632132698), Blink (16631308563) et Gridserve (16632017352) proviennent de runs planifiés réussis et sont postérieurs aux reçus servis. Le catalogue Data Lab contient aussi des archives identifiées pour le NAP belge, EnergyVision, Allego et Source EV. Aucun reçu de la version servie ne prouve leur admission. La dernière extension REVE est retrouvée via la chaîne de génération dédiée.

| Identifiant de collecte | Dernier artefact au nom standard, non expiré | Création UTC |
| --- | --- | --- |
| `BE:energyvision` | [16575149644](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48889367736/artifacts/16575149644) | 2026-12-11 22:29:38 |
| `BE:final_gap_archive` | — | — |
| `BE:nap` | [15996165569](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47668182461/artifacts/15996165569) | 2026-12-06 15:43:26 |
| `CH:ail_emoti` | — | — |
| `CH:autosense_amag` | [16626979755](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16626979755) | 2026-12-12 16:56:32 |
| `CH:avia_guest` | — | — |
| `CH:cci_move` | — | — |
| `CH:chevp_evpass` | [16628056013](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16628056013) | 2026-12-12 16:56:36 |
| `CH:cpi_finalization` | — | — |
| `CH:easy_closeouts` | — | — |
| `CH:ebs_closeout` | — | — |
| `CH:ebs_ecarup` | — | — |
| `CH:ecarup_coordinate` | [16301335303](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48329827585/artifacts/16301335303) | 2026-12-09 15:24:12 |
| `CH:ecarup_finalization` | [16301695835](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48329827585/artifacts/16301695835) | 2026-12-09 15:24:14 |
| `CH:ecarup_owner` | [16300931046](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48329827585/artifacts/16300931046) | 2026-12-09 15:24:10 |
| `CH:ewd_official` | [16627074295](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16627074295) | 2026-12-12 16:56:30 |
| `CH:ewo_ecarup` | [16301635857](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48329827585/artifacts/16301635857) | 2026-12-09 15:24:16 |
| `CH:fastned_official` | [16627916537](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16627916537) | 2026-12-12 16:56:35 |
| `CH:ionity_national` | [16627906649](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16627906649) | 2026-12-12 16:56:38 |
| `CH:iwb_basel` | — | — |
| `CH:lidl_official` | [16628480038](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16628480038) | 2026-12-12 16:56:39 |
| `CH:migrol_official` | [16627657136](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16627657136) | 2026-12-12 16:56:31 |
| `CH:mmn_move` | — | — |
| `CH:partino_restricted` | [16627597334](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16627597334) | 2026-12-12 16:56:33 |
| `CH:plenitude_closeout` | — | — |
| `CH:plenitude_official` | [16627971335](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16627971335) | 2026-12-12 16:56:40 |
| `CH:powerup_closeout` | [16628126788](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16628126788) | 2026-12-12 16:57:27 |
| `CH:powerup_monta` | [16628111758](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16628111758) | 2026-12-12 16:57:26 |
| `CH:saascharge_official` | [16627856683](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16627856683) | 2026-12-12 16:56:37 |
| `CH:shell_evpass` | [16626994744](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16626994744) | 2026-12-12 16:56:36 |
| `CH:soc_move` | — | — |
| `CH:swiss_bundle` | — | — |
| `CH:swiss_integration` | — | — |
| `CH:swisscharge_full` | [16451174165](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48633461470/artifacts/16451174165) | 2026-12-10 20:13:45 |
| `CH:tae_matterhorn` | [16628500009](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16628500009) | 2026-12-12 16:56:34 |
| `ES:fixed_tariff_core` | [16321924926](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48382032099/artifacts/16321924926) | 2026-12-09 19:08:13 |
| `ES:fixed_tariff_secondary` | [16591480359](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591480359) | 2026-12-12 02:02:56 |
| `ES:reve_national` | — | — |
| `ES:reve_stream` | — | — |
| `FR:alize_toulouse` | [16575581260](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48889367736/artifacts/16575581260) | 2026-12-11 22:29:38 |
| `FR:allego_official` | [16590044913](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16590044913) | 2026-12-12 02:03:23 |
| `FR:allego_stations` | [16322414327](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48380527775/artifacts/16322414327) | 2026-12-09 19:01:36 |
| `FR:atlante_direct` | — | — |
| `FR:atlante_fr_it` | [16334029880](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48403306366/artifacts/16334029880) | 2026-12-09 21:01:50 |
| `FR:atlante_official` | [16479885297](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48695211578/artifacts/16479885297) | 2026-12-11 02:07:35 |
| `FR:avia_picoty_extract` | [16326607500](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48385718894/artifacts/16326607500) | 2026-12-09 19:26:24 |
| `FR:avia_picoty_inventory` | [16325792033](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48384920824/artifacts/16325792033) | 2026-12-09 19:22:17 |
| `FR:belib` | [15687438738](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47041317903/artifacts/15687438738) | 2026-12-03 05:17:26 |
| `FR:bfc_fixed_watch` | [16628937315](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49003558111/artifacts/16628937315) | 2026-12-12 17:25:06 |
| `FR:bump_inventory_family` | [16334601211](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48403306366/artifacts/16334601211) | 2026-12-09 20:57:48 |
| `FR:bump_official` | [16590983320](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16590983320) | 2026-12-12 02:03:29 |
| `FR:bump_tariffs` | [16342698483](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48423390810/artifacts/16342698483) | 2026-12-09 22:47:39 |
| `FR:canonical` | — | — |
| `FR:chargezy_te63` | [16317700152](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48369240097/artifacts/16317700152) | 2026-12-09 18:04:23 |
| `FR:delmonicos_watch` | [16632017358](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49010092817/artifacts/16632017358) | 2026-12-12 18:28:32 |
| `FR:driveco_evse` | [16591201026](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591201026) | 2026-12-12 01:57:54 |
| `FR:driveco_official` | [16108564773](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47931039359/artifacts/16108564773) | 2026-12-07 22:13:33 |
| `FR:eborn_official` | [16591002634](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591002634) | 2026-12-12 02:00:26 |
| `FR:electra_platform` | — | — |
| `FR:electra_residual_audit` | — | — |
| `FR:electric55_chain` | [16592273563](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48919913128/artifacts/16592273563) | 2026-12-12 02:36:09 |
| `FR:electric55_official` | [16589509330](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48915977493/artifacts/16589509330) | 2026-12-12 01:56:28 |
| `FR:electroverse_daily` | [15914117199](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47475575155/artifacts/15914117199) | 2026-12-05 03:57:33 |
| `FR:electroverse_full` | — | — |
| `FR:electroverse_overlay` | [15914237248](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47475575155/artifacts/15914237248) | 2026-12-05 03:57:38 |
| `FR:electroverse_status` | — | — |
| `FR:etotem_inventory` | [16569105980](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48873701986/artifacts/16569105980) | 2026-12-11 20:55:26 |
| `FR:etotem_official` | [16587731254](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48908431411/artifacts/16587731254) | 2026-12-12 00:49:00 |
| `FR:evadea_official` | [16591107439](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591107439) | 2026-12-12 02:04:10 |
| `FR:fastned_inventory_family` | [16333474290](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48403306366/artifacts/16333474290) | 2026-12-09 20:57:28 |
| `FR:fastned_official` | [16591445860](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591445860) | 2026-12-12 01:59:34 |
| `FR:fixed_tariff_core` | [15687669464](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47041317903/artifacts/15687669464) | 2026-12-03 05:16:34 |
| `FR:fixed_tariff_secondary` | [16628990903](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49002896102/artifacts/16628990903) | 2026-12-12 17:19:00 |
| `FR:fixed_tariff_watch` | [15687844408](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47041317903/artifacts/15687844408) | 2026-12-03 05:16:44 |
| `FR:freshmile_inventory` | [16581332558](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48898836580/artifacts/16581332558) | 2026-12-11 23:34:31 |
| `FR:freshmile_official` | [16591485083](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591485083) | 2026-12-12 02:01:10 |
| `FR:greenspot` | [16445070224](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48622210313/artifacts/16445070224) | 2026-12-10 18:59:24 |
| `FR:iecharge_official` | [16589609876](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16589609876) | 2026-12-12 02:01:59 |
| `FR:ionity_direct_family` | [16633266667](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49012851012/artifacts/16633266667) | 2026-12-12 18:55:35 |
| `FR:ionity_official` | [16591116732](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591116732) | 2026-12-12 01:59:44 |
| `FR:irve_national` | [16627354373](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717/artifacts/16627354373) | 2026-12-12 16:56:54 |
| `FR:izivia_fast` | — | — |
| `FR:izivia_official` | [16591297153](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591297153) | 2026-12-12 02:04:41 |
| `FR:labornebleue_direct` | [16595441496](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48925046608/artifacts/16595441496) | 2026-12-12 03:26:36 |
| `FR:lidl_plus_official` | [16589609903](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16589609903) | 2026-12-12 02:02:08 |
| `FR:loadmotion` | [16056732614](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47811309469/artifacts/16056732614) | 2026-12-07 11:54:44 |
| `FR:metropolis_official` | [16591142018](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591142018) | 2026-12-12 02:01:37 |
| `FR:mobisdec_official` | [16591971188](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591971188) | 2026-12-12 02:05:14 |
| `FR:mobive` | [15688388374](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47041317903/artifacts/15688388374) | 2026-12-03 05:16:47 |
| `FR:ouestcharge` | [16575154130](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48889367736/artifacts/16575154130) | 2026-12-11 22:29:47 |
| `FR:ozecar` | [16449298069](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48633461470/artifacts/16449298069) | 2026-12-10 19:56:46 |
| `FR:plenitude_official` | [16590658756](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48915665438/artifacts/16590658756) | 2026-12-12 01:53:22 |
| `FR:pluginn_fastcharge_official` | [16591630168](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591630168) | 2026-12-12 02:02:42 |
| `FR:powerdot_official` | [16592011272](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16592011272) | 2026-12-12 02:05:45 |
| `FR:qovoltis_official` | [16590309204](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16590309204) | 2026-12-12 02:01:04 |
| `FR:qwello_saone_et_loire` | [16592827986](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48920063530/artifacts/16592827986) | 2026-12-12 02:36:22 |
| `FR:reveo_official` | [16592175037](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16592175037) | 2026-12-12 02:05:51 |
| `FR:sdey` | [16590779312](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16590779312) | 2026-12-12 01:57:49 |
| `FR:shell_recharge_official` | — | — |
| `FR:siceco_cotedor` | [16590699732](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16590699732) | 2026-12-12 01:58:28 |
| `FR:sied70` | [16591455674](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591455674) | 2026-12-12 01:58:27 |
| `FR:sieeen_nievre` | [16591371072](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591371072) | 2026-12-12 01:58:56 |
| `FR:sigeif` | [16575324148](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48889367736/artifacts/16575324148) | 2026-12-11 22:29:54 |
| `FR:soregies_mobilites_official` | [16591525795](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591525795) | 2026-12-12 02:06:32 |
| `FR:syded_doubs` | [16591276123](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591276123) | 2026-12-12 01:59:02 |
| `FR:tde90_belfort` | [16591316179](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468/artifacts/16591316179) | 2026-12-12 01:59:28 |
| `FR:totalenergies_official` | [16586697725](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48906802385/artifacts/16586697725) | 2026-12-12 00:35:34 |
| `FR:treated_reliability` | — | — |
| `FR:vianeo_official` | [16586164582](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48907875983/artifacts/16586164582) | 2026-12-12 00:44:18 |
| `FR:waat_inventory` | [16333623828](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48403306366/artifacts/16333623828) | 2026-12-09 20:56:36 |
| `FR:waat_monta_public` | — | — |
| `FR:waat_monta_sharded` | [16334122211](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48403306366/artifacts/16334122211) | 2026-12-09 20:59:26 |
| `FR:zephyre` | [16569520866](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48874064867/artifacts/16569520866) | 2026-12-11 20:58:00 |
| `FR:zewatt` | [15680897745](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47024660821/artifacts/15680897745) | 2026-12-03 03:06:35 |
| `FR:zunder_official` | [16587797544](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48909022393/artifacts/16587797544) | 2026-12-12 00:54:11 |
| `GB:allego_uk_pcpr` | [16632205734](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49009849453/artifacts/16632205734) | 2026-12-12 18:26:05 |
| `GB:blink_pcpr` | [16631308563](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49010092817/artifacts/16631308563) | 2026-12-12 18:28:37 |
| `GB:connected_kerb_app` | — | — |
| `GB:connected_kerb_operator` | [16629056494](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49002896102/artifacts/16629056494) | 2026-12-12 17:21:51 |
| `GB:eco_movement_pcpr` | [16633156901](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49012960761/artifacts/16633156901) | 2026-12-12 18:56:18 |
| `GB:evyve_pcpr` | — | — |
| `GB:gridserve_pcpr` | [16632017352](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49010092817/artifacts/16632017352) | 2026-12-12 18:28:30 |
| `GB:midhope_verified` | — | — |
| `GB:source_ev_pcpr` | [16633238491](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49013093556/artifacts/16633238491) | 2026-12-12 18:57:46 |
| `GB:ubitricity_pcpr` | [16629065987](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49002896102/artifacts/16629065987) | 2026-12-12 17:20:11 |
| `GL:fx` | [16632897171](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49012851012/artifacts/16632897171) | 2026-12-12 18:55:10 |
| `GL:suc_tracker` | — | — |
| `GL:tesla_mac` | — | — |
| `MA:evgo` | [16614474833](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48970917215/artifacts/16614474833) | 2026-12-12 11:53:02 |
| `MA:fastvolt_inventory` | [16569985760](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48875395132/artifacts/16569985760) | 2026-12-11 21:05:06 |
| `MA:kilowatt_inventory` | — | — |
| `MA:kilowatt_reconcile` | — | — |
| `MA:kilowatt_tariff_overlay` | — | — |
| `NL:dotnl` | [16632132698](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49010092817/artifacts/16632132698) | 2026-12-12 18:30:40 |
| `UK:validated_open_feeds` | [16629128871](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49002896102/artifacts/16629128871) | 2026-12-12 17:34:52 |

## Rejeu du chargement sur ordinateur et mobile

Le [run 49013236317](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49013236317), [artefact 16632794161](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49013236317/artifacts/16632794161), vérifie les recherches des neuf pays sur l’application publiée. Les deux tailles d’écran ont relevé `dataRevision: null` sur `2026-12-12-r48989154135`, ce qui confirme en situation le retour aux données intégrées. Le [troisième passage du workflow de données](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/48989052413/attempts/3) relit les nouveaux artefacts déjà disponibles avec le moteur du site actif. Il s’agit d’un rafraîchissement de données et le job de publication du site reste désactivé.

## Catalogue compatible republié

Le troisième passage du workflow de données a réussi. Le job `deploy` est resté ignoré. Le commit `2789059492d130abe590de349f1687fa1d5ad669` contient 2 173 fichiers déclarés et son empreinte moteur correspond au site publié. Les reçus IRVE France, DOT-NL, Blink, Gridserve et REVE partielle ont avancé. EVGO et La Borne Bleue conservent leurs derniers reçus. Le [rejeu des index et des recherches actives](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49014089777) contrôle cette génération à la même adresse.

| Source | Extraction intégrée UTC | Reçu |
| --- | --- | --- |
| IRVE France | 12 décembre 16:56:18 | [49000544717](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717) |
| DOT-NL | 12 décembre 18:28:56 | [49010092817](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49010092817) |
| Blink Royaume-Uni | 12 décembre 18:28:35 | [49010092817](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49010092817) |
| Gridserve Royaume-Uni | 12 décembre 18:28:29 | [49010092817](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49010092817) |
| REVE Espagne, 15 146 offres partielles | 12 décembre 18:58:59 | [49013204030](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49013204030) |
| EVGO Maroc | 12 décembre 11:52:38 | [48970917215](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48970917215) |
| La Borne Bleue France | 12 décembre 03:26:35 | [48925046608](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48925046608) |

Le [rapport de rapprochement IRVE de cette génération](https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/2789059492d130abe590de349f1687fa1d5ad669/snapshot-inputs/FR/irve-source-review.json.gz) fournit les identifiants d’offres, d’EVSE et des stations antérieures et actuelles. Il signale 29 401 offres Electra à revoir, touchant 19 555 identifiants de station, et 26 243 offres Electroverse, touchant 11 608 identifiants de station. Les deux ensembles peuvent se recouper. Le rapport maintient le blocage de l’admission automatique des tarifs bruts et distingue la collecte fournisseur de la jointure nationale.

Le [rejeu final 49014089777](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49014089777) a réussi. Le navigateur a lu le commit compatible sur ordinateur et mobile pendant les recherches des neuf pays. Les 1 587 tuiles ou pages référencées sont dans chacun des deux manifestes. Le contrôle a comparé les empreintes indiquées dans les index aux manifestes de publication et n’a relevé aucun écart. Parmi les 51 routes actives déclarées, les 50 routes alimentées par des fichiers se sont chargées sans erreur lors des recherches. La route interne `user-stations` est déclarée mais le moteur n’a aucun chargeur pour elle. [Preuve complète](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49014089777/artifacts/16632749790).

## Admission de nouvelles sources dans le build global

La [PR Production 156](https://github.com/yass3705/tesla-charge-companion-production/pull/156) et son [build global 49020047760](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49020047760) sont validés. Les archives indépendantes ont été relues avec le SHA publié par GitHub et avec les empreintes des fichiers internes. Le NAP belge du run 47668182461 conserve ses 18 pages. EnergyVision du run 48889367736 contient 4 277 identités EVSE uniques et la jointure de contrôle avec le NAP retenu ne renvoie aucune identité commune. Les tarifs restent soumis aux règles existantes par prise, courant, puissance, statut et conditions. Le test du moteur retrouve une offre EnergyVision au site de provenance exact.

Allego UK du run 49009849453 fournit 244 prises et trois tarifs. Les 162 prises dont les règles de stationnement par palier restent incertaines conservent le prix d’énergie séparé. Source EV du run 49013093556 fournit 356 prises publiques et 16 offres exactes. La recette vérifie le rattachement au site et à la prise d’une offre de la nouvelle extraction.

Les [correctifs français et la continuité des rafraîchissements](https://github.com/yass3705/tesla-charge-companion-production/pull/157) reprennent la preuve IZIVIA du 5 décembre. L’IRVE du 12 décembre présente encore `FRIZFEFAST9711` et `FRIZFEFAST9713` en CCS 150 kW sur `FRIZFPFAST97`. Le Type 2 `FRIZFEFAST9712` reste hors de l’offre. Les calculs de contrôle donnent 3,30 €, 3,85 € et 50 € selon le scénario. La grille Métropolis du run 48916122468 a été vérifiée contre ses conditions et rattachée à l’IRVE servie. 699 des 740 anciens rattachements restent exacts. Le fichier compilé consigne les 41 identités écartées. DRIVECO du run 48916122468 fournit 1 232 prix de base sur des EVSE DRIVECO vérifiés dans la base nationale relue localement. Les composantes de stationnement non qualifiées restent séparées.

La [PR des bases nationales suisse et britannique](https://github.com/yass3705/tesla-charge-companion-production/pull/158) qualifie la génération suisse du run 49000544717, issue de la base fédérale du 12 décembre à 16:56:09 UTC. Le repli tarifaire suisse conserve les offres dont la station, l’EVSE, le courant et la puissance correspondent exactement aux deux générations. Le rapport donne les offres retenues et les identités à revoir, ainsi que les lignes nationales hors du domaine de couverture. Le bundle britannique du run 49002896102 rassemble les 12 flux publics, dont quatre partiels. Le contrôle réconcilie 11 500 emplacements, 23 035 EVSE et 23 063 connecteurs avec le reçu.

Sur l’Italie et l’Allemagne, les bases et les overlays en service restent en références historiques sans reçu national frais rattaché à la publication. Le flux REVE récent actualise les prix partiels et ne remplace pas le statique espagnol. Au Maroc, le reçu EVGO ne certifie pas FastVolt, Kilowatt ni TotalEnergies. Les réadmissions exactes Electra et Electroverse restent ouvertes pour les identités mises en revue. Les candidats canoniques Data Lab qui déclarent `runtimeAdmission:false` sont conservés comme preuves de préparation. L’approbation G9 reste réservée au propriétaire après essai du site.

## Prix observés sur la génération `2789059492`

Les recherches publiques de la même session portent sur la recharge de 20 à 80 %, avec 45 kWh facturables dans les exemples ci-dessous. Le tableau reprend le calcul capturé sur ordinateur, avec les mêmes sites observés à 390 px. L’écart horaire entre les deux parcours change normalement le coût néerlandais. Les itinéraires externes ont été désactivés dans le navigateur de CI. Le test porte sur les recherches, la lecture des données et les résultats affichés. [Run 49014089777](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49014089777/artifacts/16632749790).

| Pays et recherche | Offre et prise observées | Calcul et état de preuve |
| --- | --- | --- |
| France, Paris | Bump QPark, `FRBMPEBMP0640`, 7,4 kW | 0 € est explicite dans `QPark - Free - Base Tarif`, avec `sessionFeeEur: 0.0` sur l’EVSE concernée. [Tarifs Bump servis](https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/2789059492d130abe590de349f1687fa1d5ad669/runtime/data/v9/france-bump-offers.json). |
| Pays-Bas, Amsterdam | Ubitricity, `NL:UB2:951`, point DOT-NL 22 kW | 19,059333 kWh à 0,35 €/kWh puis 25,940667 kWh à 0,32 €/kWh donnent 14,97 €. |
| Belgique, Bruxelles | EVECHARGE, `1234886193*1`, 7,36 kW | 45 à 0,5445 €/kWh donnent 24,50 €. L’exemple lit le NAP embarqué dans cette génération. |
| Allemagne, Berlin | Tesla Gleisdreieck, `main`, 250 kW | 45 à 0,29 €/kWh donnent 13,05 €. Le catalogue BNetzA/AFIR embarqué est généré le 29 août 2026 à 16:55 UTC. Son manifeste ne donne aucune date d’extraction pour la base nationale complète. |
| Espagne, Madrid | Eranovum, `ES*ERA*E253691*1`, 22 kW | 45 à 0,3509 €/kWh donnent 15,79 € dans REVE partielle. L’inventaire statique servi est daté du 27 septembre. |
| Italie, Rome | Enel X Way, `IT*ENX*E18XP22T5LB4U000353*1`, 2,3 kW | 45 à 0,67 €/kWh donnent 30,15 €. L’inventaire PUN servi est daté du 30 août. |
| Suisse, Zurich | Saascharge, `CH*SCH*EQ43Z511607SCH`, 22 kW | Le site affiche 35,57 CHF pour 38,44 € de composantes calculées. La correction de devise native attend la publication du moteur. L’inventaire dans cette génération est daté du 15 octobre. |
| Royaume-Uni, Londres | Blink, `GBBLKE2078010001`, 7,36 kW | 45 à 0,72 GBP/kWh donnent 32,40 GBP. L’agrégat britannique de cette génération est daté du 13 octobre. |
| Maroc, Casablanca | Tesla, `main`, 150 kW | Le site affiche 6 MAD à partir du forfait de connexion historique. La correction d’admission du tarif Tesla Maroc attend la publication du moteur. Le reçu EVGO reste indépendant. |

Le [build global 49021171324](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49021171324) a qualifié la reprise IZIVIA, Métropolis et DRIVECO. La PR 157 est fusionnée dans le [commit Production ace3dcd](https://github.com/yass3705/tesla-charge-companion-production/commit/ace3dcdde7f1b8f0089cc0d597fc281ab386a4a4). Le build suisse ajoute la vérification des empreintes de l’inventaire accepté et de chaque tuile ainsi que le rapprochement des nombres de stations et de configurations avec le reçu. Les contrôles parité des autres entrées restent actifs. [Build global 49021576917](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49021576917).

Le [commit Production 7a4e79a](https://github.com/yass3705/tesla-charge-companion-production/commit/7a4e79abc13fc78fd9037627dd17fac4caef98ed) fusionne la PR 158 après réussite de la parité, de la recette runtime et de la recette navigateur globale. Le [rejeu global 49021576917](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49021576917) lit l’extraction REVE de 20:05:51 UTC. Ses 39 621 lignes tarifaires et 25 823 lignes de statut ont produit 15 379 offres exactes. Parmi les lignes de référence non retenues, 18 484 nécessitent une réconciliation d’identité, 9 064 ne sont pas encore extraites et 1 354 nécessitent un contrôle des tarifs. Les flux de statut et de prix ne décrivent pas la topologie du connecteur. La prise, la puissance et le site doivent rester vérifiables par la base nationale et les identifiants de raccordement. [Extraction REVE](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49020052475/artifacts/16636382601).

Le [déploiement combiné 49022089995](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49022089995) remplace la publication 48994270558, annulée après la validation du build des trois lots. Cette publication garde l’adresse GitHub Pages existante. Les comptes d’accès et la protection de l’environnement `github-pages` restent identiques. Le build de publication `build-deploy` a réussi. Le job `deploy` 150787439491 attend l’approbation du propriétaire dans `github-pages`. Le tag de l’application et le commit de données réellement lus devront être relevés dans le navigateur à l’issue du déploiement. Le [renouvellement de données 49022555409](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49022555409) vérifie séparément le mécanisme de sélection du moteur déjà déployé.

Le checkpoint fournisseur Electroverse du [run 49019522463](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49019522463) a été relu via sa preuve publique. Le lot couvre 200 sites demandés, 173 vérifiés, 27 en attente et 608 prix explicites avant jointure à l’IRVE. `publication` vaut `false`. Ces chiffres décrivent le lot de collecte et ne servent pas à estimer l’inventaire fournisseur total ni les offres effectivement affichées. Le [rapport Electra et Electroverse des EVSE à réconcilier](https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/2789059492d130abe590de349f1687fa1d5ad669/snapshot-inputs/FR/irve-source-review.json.gz) reste le contrôle des rattachements côté TCC. [Reçu du checkpoint](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49019522463/artifacts/16636695605).

L’archive FastVolt du 11 décembre à 21:05:05 UTC et le fichier servi généré le 24 août contiennent exactement les mêmes 100 enregistrements et les mêmes champs par `charger_id`, dont 97 emplacements éligibles et trois entrées de test ou de réserve. Le relevé date le fichier servi du 24 août et établit l’égalité de contenu avec la nouvelle collecte. L’affichage de la date de cette nouvelle preuve reste à raccorder. L’inventaire Kilowatt servi est généré le 24 août, la politique tarifaire Kilowatt le 19 octobre et la surcouche native TotalEnergies le 20 octobre. [Archive FastVolt](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48875395132/artifacts/16569985760).

## Rafraîchissement du site actif pendant l’attente du déploiement

Le [run 49022555409](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49022555409) a détecté le déploiement 48989154135, reconstruit les données avec son moteur et publié la révision [10ba47f](https://github.com/yass3705/tesla-charge-companion-production/commit/10ba47f7f55a96147d1b62d08b2cabb719ca0972) sans lancer `deploy`. Le manifeste de 2 173 fichiers contient le reçu REVE de 20:05:51 UTC et 15 379 offres exactes. La tuile Madrid passe de 2 259 à 2 286 offres. Le tarif Eranovum `ES*ERA*E253691*1` reste à 0,3509 €/kWh. La nouvelle génération ajoute notamment le tarif Telpark Serrano 41 de `ES*EPK*ESER0002*1` en AC 22 kW à 0,390033 €/kWh. Le [rejeu public](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49022990196) relève la révision du navigateur aux deux tailles d’écran pendant la propagation du pointeur.

Le [rejeu public 49022990196](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49022990196/artifacts/16637113882) confirme la lecture de `10ba47f` sur les deux écrans, au même déploiement `2026-12-12-r48989154135` que le [rejeu 49014089777](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49014089777) qui lisait `2789059`. Les deux nouvelles extractions REVE de 18:58:59 UTC puis de 20:05:51 UTC sont arrivées à la même adresse GitHub Pages pendant que le job `deploy` restait désactivé sur les renouvellements.

Après l’approbation du propriétaire, le [déploiement 49022089995](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49022089995) a atteint `success` le 12 décembre à 20:37:32 UTC. Le commit d’application est `7a4e79abc13fc78fd9037627dd17fac4caef98ed`. Le [rejeu automatique des neuf recherches](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49023366931), le [rejeu des index de sources](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49023387656) et la [recette Fécamp/Lidl/abonnement](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49023387814) ciblent cette publication. Le [renouvellement de données 49023401182](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49023401182) vérifie que le même processus sélectionne désormais le nouveau moteur publié.

Le [rejeu ciblé 49023539327](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49023539327/artifacts/16637618703) valide l’application déployée aux deux dimensions. Fécamp affiche un résultat par site attendu, ALDI conserve ses quatre voies sans Direct exploitable, et les deux prises CCS 150 kW `FRIZFEFAST9711` et `FRIZFEFAST9713` calculent 15,75 € pour 45 kWh au tarif de 0,35 €/kWh. Le Type 2 est hors tarif IZIVIA. Le premier rejeu lisait l’ID dans le descriptif et manquait les identifiants présents dans les titres des PDC. Le test corrigé vérifie ces titres et conserve l’assertion sur les deux identités exactes. Lidl France affiche son adresse IRVE vérifiée de Saint-Cyr-l’École. À Champs-sur-Marne, le scénario testé donne 28,90 € en Direct et 12,00 € avec l’abonnement annuel, au plafond de la plage de nuit. Les 10 €/an apparaissent dans le sélecteur. Les prises `FRSIPE770830031` et `FRSIPE770830032` reçoivent la règle de 6,50 €/h en Direct et celle de 5,50 €/h avec plafond de 12 € de 20 h à 8 h avec abonnement. [Tarifs exacts de la source](https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/10ba47f7f55a96147d1b62d08b2cabb719ca0972/snapshot-inputs/FR/direct/labornebleue-direct.json).

## Recette de l’application publiée à 20:37 UTC

Le [rejeu public 49023387656](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49023387656/artifacts/16638027761) a identifié le déploiement `2026-12-12-r49022089995` en 1 280 et 390 px. Le pack précédent était encore pointé et l’application a utilisé les données embarquées compatibles. Aux deux dimensions, 55 routes actives sur 65 étaient déclarées, 54 sources de données ont été chargées et la seule route interne sans chargeur reste `user-stations`. Aucun fichier déclaré par une source active ne manque dans le manifeste. Les 1 540 références de tuiles et pages contrôlées correspondent aux index. Les neuf recherches renvoient des résultats, sans erreur de source ni débordement horizontal. Les calculs enregistrés utilisent 45 kWh.

| Recherche | Prix calculé et prise | Données et limite |
| --- | --- | --- |
| Paris et Fécamp | Bump QPark `FRBMPEBMP0640` à 0 € explicite. McDonald’s IZIVIA, deux CCS de 150 kW à 15,75 €. | IRVE le 12 décembre 16:56 UTC. IZIVIA vérifié le 5 décembre, Métropolis et DRIVECO du 12 décembre. Le détail des jointures Electra et Electroverse restant à revoir est versionné. |
| Amsterdam | Velian, DOT-NL 11 kW à 0,3872 €/kWh, 17,42 €. | DOT-NL du 12 décembre 18:28 UTC. Les voies ou règles sans preuve exacte sont exclues. |
| Bruxelles | EVECHARGE `1234886193*1`, 7,36 kW à 0,5445 €/kWh, 24,50 €. | NAP du 6 décembre 15:43 UTC et EnergyVision du 11 décembre 22:29 UTC. Certains opérateurs et tarifs restent partiels. |
| Berlin | Tesla Gleisdreieck 250 kW à 0,29 €/kWh, 13,05 €. | BNetzA/AFIR généré le 29 août. Les bases historiques et le complément IONITY sont chargés. Reçu national récent non établi. |
| Madrid | Eranovum `ES*ERA*E253691*1`, 22 kW à 0,3509 €/kWh, 15,79 €. | Statique national généré le 27 septembre. 15 379 prix admis de REVE partielle au 12 décembre 20:05 UTC. |
| Rome | Enel X Way `IT*ENX*E18XP22T5LB4U000353*1`, 2,3 kW à 0,58 €/kWh, 26,10 €. | PUN généré le 30 août, compléments Atlante et IONITY chargés. Reçu national récent non établi. |
| Zurich | Saascharge `CH*SCH*EQ43Z511607SCH`, 22 kW, 35,84 CHF. | 45 à 0,50 CHF/kWh et 266,79842 minutes à 0,05 CHF/min. Inventaire fédéral du 12 décembre 16:56 UTC. Règles vérifiées le 15 octobre, 3 574 anciens rattachements écartés. |
| Londres | Blink `GBBLKE2078010001`, 7,36 kW à 0,72 GBP/kWh, 32,40 GBP. | Flux ouverts du 12 décembre 17:18 UTC, quatre flux partiels. Blink, Gridserve, Allego et Source EV du 12 décembre. |
| Casablanca | Tesla 150 kW, 81,55 MAD en 30,29 min selon la puissance délivrée. | EVGO du 12 décembre 11:52 UTC. Les trois tranches de puissance de la session appliquent 3,50, 2,30 et 1,10 MAD/min. Le reçu EVGO ne certifie pas tous les opérateurs marocains. |

Le [run 49023401182](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49023401182) a publié le [commit de données 7e04310](https://github.com/yass3705/tesla-charge-companion-production/commit/7e04310d881514d9ab9d3aaaa267ba55f2a87eb9) pour le nouveau moteur. `deploy` reste ignoré. Le journal de 65 routes comprend 12 reçus acceptés, trois partiels, deux derniers relevés vérifiés, 38 références actives sans reçu récent et dix routes désactivées. Le [rejeu 49023885803](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49023885803) exige la lecture de cette révision distante par l’application déployée.

Le [rejeu ciblé 49024466197](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49024466197/artifacts/16638650122) confirme le commit distant `7e04310` sur ordinateur et mobile pendant les recherches réelles. Au 23 quai aux Fleurs à Paris, sur l’EVSE `FRV75EPX04011` en AC 7 kW, les deux voies sont visibles et calculées pour 45 kWh et 419,25465 min. Electra eMSP donne 30,78 € à 0,33 €/kWh plus 0,038 €/min. Electroverse donne 31,62 € à 0,33 €/kWh plus 0,04 €/min. La session se termine avant les seuils tarifaires de durée. Les deux résultats proviennent d’offres de plateformes distinctes déjà admises sur l’EVSE. Les deux premières tentatives du contrôle distant ont relevé un repli pendant la propagation du pointeur puis un contrôle trop tôt dans la vérification navigateur. Le rejeu ciblé lit le commit exact sur les deux écrans. [Données Electra](https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/7e04310d881514d9ab9d3aaaa267ba55f2a87eb9/snapshot-inputs/FR/platforms/electra/t_97_4.json.gz) · [Données Electroverse](https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/7e04310d881514d9ab9d3aaaa267ba55f2a87eb9/snapshot-inputs/FR/platforms/electroverse/t_97_4.json.gz).

Le [rejeu complet 49024527716](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49024527716/artifacts/16638312568) confirme les 18 recherches et les calculs du tableau en lisant `7e04310` aux deux tailles d’écran. Le manifeste distant et le moteur déployé correspondent. Les 1 540 références d’index ont passé le contrôle.

Un contrôle supplémentaire à Madrid a retrouvé Telpark Serrano 41 dans les résultats, avec une offre exacte du dernier lot présente dans la tuile. Le prix de cette offre restait incalculable parce que le renouvellement transmettait le calendrier OCPI sans conversion de fuseau ni des jours. La [PR 159](https://github.com/yass3705/tesla-charge-companion-production/pull/159) normalise le calendrier REVE et rattache le stationnement OCPI au temps après recharge. Les tests de non-régression contrôlent un vendredi, un samedi, une heure hors plage et le stationnement. Le rejeu local sur l’extraction intégrale retrouve 17,551485 € pour 45 kWh sur `ES*EPK*ESER0002*1`. Le rafraîchissement doit publier ces nouvelles données avec le moteur déjà servi et vérifier l’offre dans le navigateur. [Échec ciblé ayant révélé le problème](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49024712786).

Le calcul de contrôle de la PR 159 a retraité l’intégralité du checkpoint REVE de 20:05, sans nouvelle collecte. Il conserve 15 326 offres à portée vérifiée et tient en revue 53 anciennes offres supplémentaires dont la fenêtre déclarée est `00:00–00:00`. La source ne précise pas si cette fenêtre représente une journée complète ou une période vide. Le lot conserve 2 670 offres avec une fenêtre horaire d’énergie. [Build global de la correction](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49025174665).

Le [build global 49025174665](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49025174665) a passé les contrôles. La [correction du calendrier 715663a](https://github.com/yass3705/tesla-charge-companion-production/commit/715663a56dfba8f80b66fc62eba971161cebbc51) est fusionnée. Le [renouvellement 49025646724](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49025646724) utilise le compilateur de données corrigé, avec le moteur du job Pages 49022089995. La vérification finale du prix vise le même site, le même connecteur et la même adresse GitHub Pages.

Le [run 49025646724](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49025646724) a publié `7d487819903bd997d67bff50289b77cfaee5f918` sans déploiement d’application. Le [rejeu d’investigation 49026803717](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49026803717) confirme que la tuile REVE se charge, que la station `db498c11-3b1e-406b-87b9-6abca4467b81` possède bien `ES*EPK*ESER0002*1` en AC 22 kW, et qu’il reste trois offres visibles sur les neuf rattachées. La réduction intervient dans le dédoublonnage des tarifs aux mêmes prix et conditions. Sa clé ignorait les identifiants de prise. La [PR 160](https://github.com/yass3705/tesla-charge-companion-production/pull/160) garde les neuf rattachements et retrouve 17,551485 € sur cette prise dans un rejeu du moteur corrigé sur les octets publics. Le module vaut pour tous les pays. Cette correction de moteur exige le contrôle GitHub Pages existant.

La [dernière extraction REVE disponible](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49026337366/artifacts/16638742791) est celle du 12 décembre à 21:07:41 UTC. Le calcul local a relu 39 921 lignes de tarif et 26 018 lignes de statut. Il admet 15 550 offres exactes. Sur la base historique, 18 503 lignes restent en revue d’identité, 8 808 sont en attente d’extraction et 1 420 nécessitent une revue tarifaire. Le [renouvellement 49026763302](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49026763302) vise ce nouveau lot avec le moteur actuellement servi.

Le [run 49026763302](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49026763302) a publié le [commit de données b6864ec](https://github.com/yass3705/tesla-charge-companion-production/commit/b6864ec49cc2b17395ee3479224c3be24ad5cca5) avec les 15 550 offres REVE admissibles de 21:07:41 UTC. Le job Pages est resté ignoré. Le [rejeu public 49027277666](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49027277666) vérifie que la même application lit cette révision. La [correction du périmètre des prises](https://github.com/yass3705/tesla-charge-companion-production/commit/da2fce23348db6d83c355916782f1c160557a54d) est fusionnée après le [build global 49027075636](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49027075636). Le [run de publication 49027586711](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49027586711) doit confirmer le calcul de la prise dans l’interface publique.

Le [rejeu public 49027277666](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49027277666/artifacts/16639189476) confirme la lecture de `b6864ec` sur ordinateur et mobile pendant les neuf recherches, sur le déploiement `2026-12-12-r49022089995`. Le tarif de la prise Telpark `ES*EPK*EMPC0028*1` en AC 22 kW à Madrid donne 17,55 € pour 45 kWh. Le nouveau relevé du 12 décembre à 21:07:41 UTC est arrivé à l’adresse définitive sans nouveau déploiement de l’application. Le contrôle distinct de Telpark Serrano 41 reste rattaché à la publication du correctif qui préserve toutes les prises.

Le build de publication `build-deploy` du [run 49027586711](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49027586711) a réussi. Le job `deploy` 150805092218 attend l’approbation du propriétaire dans `github-pages`. Le dernier déploiement public reste 49022089995 et lit `b6864ec` selon le rejeu des neuf pays. Le périmètre des prises du correctif n’est pas encore vérifié sur l’adresse en production.

Le checkpoint Electroverse plus récent du [run 49026930244](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49026930244/artifacts/16639825991), créé à 21:17:11 UTC, confirme un autre lot de 200 sites demandés, 174 vérifiés, 26 en attente et 471 prix explicites avant jointure. Il indique toujours `publication:false`. Les résultats TCC d’Electroverse continuent de dépendre de la portée de jointure IRVE déjà vérifiée.

## 12 décembre 2026 — Contrôle des prises puis reprise de Bois-d’Arcy

La [publication 49027586711](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49027586711) du [correctif de dédoublonnage par prise](https://github.com/yass3705/tesla-charge-companion-production/commit/da2fce23348db6d83c355916782f1c160557a54d) a abouti à 21 h 45 UTC. Les [recherches des neuf pays](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49030261862) et le [rejeu ciblé en 390 et 1280 px](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49032852987/artifacts/16641393494) passent. Le second contrôle retrouve à Madrid l’offre REVE de Serrano 41 à 17,55 € sur 22 kW, avec les données embarquées. Le [renouvellement des données](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49032855725) a ensuite publié la révision 799c3b2a0b7153d37c4ebe438db0cc2f14e2b228 sans déployer l’application.

La [PR 161](https://github.com/yass3705/tesla-charge-companion-production/pull/161) traite les captures du propriétaire.

- La compilation FAST se limitait aux preuves unitaires de Fécamp. Le [relevé réseau du 12 décembre](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48916122468) confirme uniquement le plancher. La [fiche station du 19 octobre](https://github.com/yass3705/tesla-charge-companion-data-lab/blob/main/data/operator_direct/izivia_station_tariffs_latest.json) confirme les conditions sur le site 404. La jointure contrôle identifiant, adresse, opérateur, prise, puissance, effectif et unicité nationale. Sur la base IRVE analysée, 2 286 prises sont admissibles dans 650 stations, dont les deux prises déjà revues à Fécamp. 66 sites comportent au moins une relation à revoir. Les effectifs sont des observations. À Bois-d’Arcy, 40411 et 40413 sont CCS 150 kW et 40412 est Type 2 22 kW. Tarif par kWh entamé fixé au branchement, 0,30 € de 9 h à 11 h et de 15 h à 17 h, 0,35 € sinon. Après 60 min, 0,30 € par minute entamée.
- La [règle Electra](https://intercom.help/go-electra/fr/articles/16918336-les-prix-variables) fixe le prix de l’énergie au démarrage. Il peut varier selon le jour et la semaine. Le calcul à FRELCE2EV6 nécessite le fuseau de la station. Le détail doit distinguer les jours, la date de collecte, les abonnements et la voie eMSP. La grille Direct du 20 octobre doit être vérifiée dans l’application avant une recharge réelle.
- Recalculer rejoint le groupe adresse et rayon. Simuler conserve sa place. G9 demeure une décision du propriétaire.

Le [contrôle de la révision 799c3b2](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49033419287/artifacts/16641823785) confirme les 18 recherches sur le site définitif. Il s’agit du même relevé REVE du 12 décembre à 21 h 07 UTC, recompilé pour le nouveau moteur.

### Intermarché Dole

La base nationale décrit dix fiches au 9 rue Léon Bel, avec dix identifiants de point différents. Chaque point porte les deux connecteurs EF et Type 2. La localisation Electra 39bbecf8-d642-4d2d-a309-700c710d86b0 confirme ces dix identités, le nom, l’adresse, l’opérateur et les coordonnées. L’archive du 19 octobre fournit uniquement une composante FLAT de montant nul et currentPricePerKwh est absent. La gratuité de l’énergie n’est donc pas établie. La PR 161 utilise la preuve de localisation commune pour regrouper les résultats et les repères sans déplacer les offres. Chaque prise reste consultable. La vérification des prix sans composante énergie concerne toutes les localisations du fichier Electra France.

Les [contrôles Chrome du build 49034765084](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49034765084/job/150826867392) ont validé une fiche, un repère et dix points distincts à Dole, tous sans prix Electra exploitable. Le scénario Bois-d’Arcy du samedi à 9 h 45 comprend un trajet simulé de 2,5 km, donc 45,375 kWh. Le Direct FAST est à 13,80 € pour les deux CCS et 76,80 € pour la Type 2 avec la durée supplémentaire. La prise Electra FRELCE2EV6 est à 22,23 € en Direct et via Electra, 13,16 € via Electra+ Smart hors abonnement. La [fusion 114ac4d](https://github.com/yass3705/tesla-charge-companion-production/commit/114ac4d647dc394634c135af57e24d9a06267945) a été suivie du [lancement de publication 49035249503](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49035249503). Contrôle sur l’adresse définitive encore nécessaire.

## Réévaluation du 13 décembre 2026

La [publication 49035249503](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49035249503) a été contrôlée sur Pages avec [Dole, Bois-d’Arcy et Fécamp](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49045828166). Après [renouvellement des données seules](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49045830669), le [contrôle des neuf pays](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49046350585) a réussi sur la révision 8e83d384329e1b14a925be0aca948e926bdbd0ac.

Le [diagnostic détaillé](../reports/tariff-scenarios/reevaluation-20261213/README.md) utilise les entrées de cette révision et le [moteur 3818feb](https://github.com/yass3705/tesla-charge-companion-production/commit/3818feb). Le moteur vérifie les composantes d’origine pour rétablir les frais différés, préserve les exclusions sur les prises déplacées et sépare le prix de base du supplément incertain. Les tests incluent les plafonds locaux, la facturation unique et les abonnements hors mensualité. [Contrôle global](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49046550312) réussi. [Fusion a46b9cd](https://github.com/yass3705/tesla-charge-companion-production/commit/a46b9cda1d6e6008190e8486ae5d2a225db6d1a5). [Déploiement demandé](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49046952299). Aucune validation G9. En cas de régression, annuler la fusion #162 sur Production puis reconstruire la version précédente 114ac4d et ne servir que ses données compatibles.

## 13 décembre 2026 — Règles des opérateurs et diagnostic filtré

[Publication de la PR 162](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49046952299) et [premier contrôle Pages](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49048786851) réussis. Le [renouvellement des seules données](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49049129458) a servi la révision df0f3c1cd39ef5a317ac5d6228981f4822274784, confirmée par [contrôle réel des neuf pays](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49049595585). Les données contiennent les deux offres Charge Pass et les grilles de temps Electra. [Prix témoins et registre](../reports/tariff-scenarios/reevaluation-20261213/preuves.md).

La [PR 163](https://github.com/yass3705/tesla-charge-companion-production/pull/163) conserve les prix du connecteur REVE. Le [barème Endesa](https://www.endesaxway.com/content/dam/endesa-x-way/pdfs/TarifarioEE_2026_04.01.pdf) précise que l’heure de départ fixe le tarif pour les kWh consommés. Le rejeu des 2 313 offres concernées à 22 h 59 et 23 h locales a utilisé la puissance nationale du connecteur. Les [conditions Duferco](https://dufercoenergia.com/dufercomobility/servizi-ricarica) retiennent le créneau le plus cher traversé pendant la charge, dimanches et jours fériés compris. Les 1 648 bases ont été testées en laissant le supplément non documenté dans la liste.

Les tarifs multiples Electra ne sont admis que si leurs en-têtes commerciaux et leurs calculs indépendants concordent. Les périodes complémentaires à prix identique ne sont arrondies qu’une fois. Sur les entrées df0f3c1c, le moteur 1807e87 a évalué 469 264 lignes avant classement. 1 026 alertes françaises et 2 522 espagnoles ont disparu dans les scénarios testés. Les 14 676 lignes encore signalées comprennent 8 435 cas où seul le supplément reste inconnu. Le [classeur](../reports/tariff-scenarios/reevaluation-20261213/README.md) ne contient plus les cas résolus. Les relations à vérifier sont séparées des prix. Les décomptes sont des observations de ce rejeu, jamais des seuils.

Le propriétaire demande de retirer uniquement la revue humaine de github-pages. La requête de mise à jour de l’environnement a reçu HTTP 403. Conserver la politique de branche main et le refus de contournement administrateur. Ne pas modifier les accès. G9 reste ouverte. En cas de régression de la PR 163, revenir à a46b9cd avec ses données compatibles.

## 13 décembre 2026 — Remplacement de la publication expirée

Le propriétaire a supprimé la validation manuelle. L’environnement github-pages ne garde que la règle de branche main avec contournement administrateur désactivé. L’ancienne tentative 49050218345 a expiré. Le [nouveau déploiement](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49097287146) de 974666cff801669e4115b1b9a00788e018a2e217 a réussi sans approbation. Le manifeste 2026-12-13-r49097287146 a été vérifié sur [le site définitif](https://yass3705.github.io/tesla-charge-companion-production/v9-production-shell/).

[Avant](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49097795497) et [après](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49098174046) le [renouvellement indépendant des données](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49097780566), Chrome a chargé les offres du site à 390 et 1 280 pixels. Les calculs suivants utilisent le moteur publié sur les offres exactes récupérées par la recherche, avec 20 kWh et des départs locaux le 14 décembre.

| Prise | Contrôle | Totaux |
|---|---|---|
| Mantes-la-Jolie · FRBE3E783610101 · Electra eMSP | Départ 8 h, charge 3 h, puis 0 ou 10 h branché en supplément | 7,00 € et 10,00 € |
| Casalbordino · ITDUFE0003991 · Duferco | Une heure à partir de 7 h 30 ou 7 h | 14,80 € et 10,40 € |
| Fira Gran Via · ESESXE23XC11M2J03DB001541 · Endesa | Départs à 22 h 59 et 23 h | 7,018 € et 6,05 € |

La révision ec93b9f0b61fa3b5117801f4e399475f59eb11a0 contient 18 093 offres REVE partielles du 13 décembre 09 h 50 UTC. Le classeur actualisé recense 14 685 alertes sur 471 111 lignes testées, dont 8 435 suppléments seuls à confirmer. Les neuf alertes supplémentaires sont espagnoles. Les scénarios du classeur ne couvrent pas toutes les conditions. La validation G9 reste ouverte.

Le premier contrôle strict après renouvellement a reçu l’ancien pointeur df0f3c1c et refusé de valider le chargement. Le [second passage sans modification des assertions](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49098161258/attempts/2) a confirmé ec93b9f0 sur les deux écrans et la recherche dans les neuf pays. [Prix témoins et dates](../reports/tariff-scenarios/reevaluation-20261213/preuves.md).

## 13 décembre 2026 — Paris à 50 km et congestion par station

La [PR 164](https://github.com/yass3705/tesla-charge-companion-production/pull/164) est [publiée sur GitHub Pages](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49103401221). Le [contrôle de navigation](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49103708220) a effectué les recherches dans les neuf pays aux deux largeurs. G9 reste à valider par l’utilisateur.

L’[ancienne recherche](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49101806151) répétait la sélection des 40 mêmes stations pour chaque lot. Elle durait 349,8 s à 1 280 px et 347,8 s à 390 px. Le moteur prépare désormais une fois l’ensemble du rayon, les offres et les trajets. Les pages réutilisent ces résultats et les détails sont calculés sur les identifiants retenus. Le budget routier ne limite pas la liste. La [première mesure après publication](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49103718429) classe 6 473 sites en 11,2 s et 11,7 s. La deuxième page distincte prend 0,88 s et 0,85 s. Ces mesures Chrome sur GitHub Actions utilisent les coordonnées du centre de Paris et une batterie de 20 à 80 % sans heure de fin. Les appels publics de géocodage et de routage sont désactivés dans le test. Le nombre de sites observé ne constitue pas un seuil de validation.

La case de chaque station avec congestion isolable est cochée par défaut en l’absence d’heure de fin. Le choix met à jour les prises concernées, les montants, le coût au kilomètre et le classement. Une heure de fin rétablit le calcul automatique. À Bois-d’Arcy, le test sur FRELCE2EV6 du samedi 12 décembre à 9 h 45 de 20 à 95 % a vérifié le passage de 38,42 € à 27,56 € puis le retour au montant initial et la suppression du choix avec une fin à midi.

Après [renouvellement automatique des données lancé pour la nouvelle version](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49103716039), le [contrôle final](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49104059428) a vérifié la révision 8af558d1da34731f4b381c6ee936c2bf069f074f sur les deux écrans. Les recherches ont classé 6 473 sites sans erreur source en 12,17 s et 11,49 s, puis chargé la page suivante en 0,91 s et 0,86 s. La version Production est b7b66fbe68868adf7f3cbd3fe455464029d009a9. La version précédente était 974666cff801669e4115b1b9a00788e018a2e217.

## 13 décembre 2026 — Congestion globale et aperçu par station

La [PR 165](https://github.com/yass3705/tesla-charge-companion-production/pull/165), commit 6da1dda7d05155ba6bc65026abafb11a4a4f1f85, est [publiée sur GitHub Pages](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49106548187). Sans heure de fin, seul le choix près de l’objectif batterie modifie le classement. La tuile affiche un aperçu indépendant en conservant sa position. Le [contrôle de navigation des neuf pays](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49106871292) est passé. G9 reste à valider par l’utilisateur.

À Bonneuil–KFC, le créneau du kWh masquait les tranches de congestion de la règle valable toute la journée dans la même offre Electra. Les tranches restent maintenant applicables sur les prises DC admissibles. Aucun prix Direct n’est recopié vers les autres canaux. L’activation simule la saturation, sans affirmer que la station est actuellement saturée.

Le [test navigateur sur Pages](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49106890373) a vérifié la station FRELCP13642682 à 1 km autour de ses coordonnées, le 12 décembre à 9 h 45, batterie de 20 à 100 %, sans requête de trajet public. Direct et Electra passent chacun de 51,41 € à 29,40 €. L’aperçu conserve la septième place. La désactivation globale reclasse la station troisième. L’aperçu inverse conserve la troisième place. La réactivation globale rétablit le classement initial. Ces positions observées ne sont pas des seuils de validation.

Après le [renouvellement](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49106887823), le premier test a détecté le pointeur précédent 8af558d1 en cache. Le [second passage sans modification](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49107285805/attempts/2) a vérifié la révision 04100a07bc7acfffc41c8c564e9ff8aca6df94a0 et les mêmes montants sur les écrans de 1 280 et 390 px.

## 13 décembre 2026 — Accès grand public et noms de lieux

La [PR 166](https://github.com/yass3705/tesla-charge-companion-production/pull/166), commit f7d36c855b34ebdfc69bb5bd18a94eebbc3f788c, a été [publiée sur GitHub Pages](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49111117576). Les [recherches des neuf pays](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49111465535) ont passé les contrôles de navigation. G9 reste à valider par l’utilisateur.

Le [renouvellement](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49111484650) a sélectionné 727483c74ca1f6776f8552e553ba9e81292c97df. Le script Production scripts/audit_v9_places.cjs rejoue les inventaires nationaux sur les fichiers publiés. Le décompte porte sur les fiches après résolution des identités et avant regroupement en tuiles. Il ne prouve pas l’accès physique. Les nombres observés ne sont pas des seuils.

| Pays | Fiches | Retraits et exclusions antérieures | Lieux à vérifier hors classement | Intitulés modifiés |
|---|---:|---:|---:|---:|
| France | 53 562 | 16 | 114 | 2 462 |
| Pays-Bas | 88 177 | 0 | 26 | 23 |
| Belgique | 18 437 | 0 | 4 | 0 |
| Allemagne | 63 524 | 0 | 0 | 18 |
| Espagne | 13 982 | 0 | 0 | 271 |
| Italie | 29 187 | 0 | 0 | 0 |
| Suisse | 13 037 | 3 | 13 | 0 |
| Royaume-Uni | 23 400 | 29 | 6 | 15 |
| Maroc | 182 | 0 | 0 | 0 |
| Total | 303 488 | 48 | 163 | 2 789 |

Sur le reste, 46 102 fiches indiquent un accès déclaré, 16 020 demandent de vérifier les conditions ou l’établissement et 241 155 restent sans indication exploitable. Les horaires, le tarif et la présence de places PMR ne suffisent pas à établir l’accès. Les codes IRVE sont issus du CSV vérifié de la même collecte et des identifiants de points retenus. Ni le CSV brut ni les observations libres ne sont publiés. Les restrictions de stationnement DOT-NL et OCPI sont exploitées quand elles existent.

Les 89 fiches IRVE Safran Nacelles LH sont déclarées libres mais le [siège et site industriel](https://www.safran-group.com/fr/implantations/france/safran-nacelles-gonfreville-lorcher-2077788) ne confirme pas l’entrée du grand public sur ces parkings. Elles restent consultables hors classement et hors carte. Le nom de l’établissement repose sur les données physiques de la fiche. Les prix eMSP et la seule proximité géographique ne sont pas des preuves d’enseigne. Les quatre magasins ALDI ont été recoupés avec les fiches officielles de [Harfleur](https://www.aldi.fr/magasins-et-horaires-d-ouverture/harfleur/21-route-d%27oudalle/3435802.html), [Yvetot](https://www.aldi.fr/magasins-et-horaires-d-ouverture/yvetot/60-rue-joseph-coddeville/3436077.html), [Graville](https://www.aldi.fr/magasins-et-horaires-d-ouverture/le-havre/216-boulevard-de-graville/3435752.html) et [Caucriauville](https://www.aldi.fr/magasins-et-horaires-d-ouverture/le-havre/35-rue-adele-robert/3436094.html).

Le [contrôle final sur la révision renouvelée](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49112021602) a vérifié à 1 280 et 390 px les 89 fiches Safran isolées, les quatre intitulés ALDI de la liste et du classement de la carte, les recherches à 50 km de Paris et les choix de congestion à Bonneuil.

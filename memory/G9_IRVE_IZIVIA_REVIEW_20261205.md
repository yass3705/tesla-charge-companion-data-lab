# 5 décembre 2026 — TCC recette G9, constats vérifiés

La G9 reste ouverte. Le brouillon G8 n’a pas bougé. Ces constats n’autorisent ni l’admission de nouvelles données, ni une promotion publique.

## Affichage

Le correctif Production `79a409bd909fb1582d3650fd271829565bb1a687` est vert sous Firefox, à 1280 et 390 px, sur la copie isolée `35a5635f2caa2304fe8a87896a662e5fc0289a9b722332bb9023e8d01079e97d` de la génération G8. [Run de qualification privé](https://github.com/yass3705/tesla-charge-companion-private-storage/actions/runs/47548581176). Deux ALDI distingués par adresse, titres E.Leclerc Fécamp et McDonald’s Fécamp, date du catalogue distincte, groupe ibis ouvrable donnant accès aux deux fiches/PDC, tri coût/km conservé et pas de débordement à 390 px. Test de présentation, pas un déploiement ni une certification de la nouvelle génération.

## Nouveau statique national et rapprochement Electroverse

Archives IRVE 15929121722 et Electroverse 15914117199, 15914237248, 15913767696 vérifiées. Nouveau canonique exact `ba3ce4d3560c5d5c94ddb40a163116f9f447a7e2952839a5dd28efa36b9c1a26` : 53 001 stations et 174 349 PDC. Le statut national séparé en identifie 103 407 en service pour le périmètre de l’audit. Réconciliation raw CSV et catalogue : 126 439 profils actifs ; preuve de portée des puissances `e66c7d295bd35b7a58d466a8afcb9581d3944fe02ab49c7fb7fd52b91b42663f`.

Audit G5 exact-only : 9 539 profils MATCH_VALIDATED. Répétition avec le périmètre de puissance reconstitué et la règle AC 1 kW déjà approuvée, sans modifier les règles : 13 562 MATCH_VALIDATED, 55 929 non résolus, 56 948 sans candidat dans le cache ; SHA du registre isolé `38015d4ab058b6ea0d4eb325a524aee4a99ec2ae4103de30eb3ef2df63536153`. Les compteurs de rapprochement ne sont pas un inventaire de tarifs applicables. Sur les 14 956 liens effectivement servis par l’ancien brouillon, 12 994 satisfont les contrôles de rapprochement directs de l’audit avec le même profil national et le même tuple tarifaire, 1 080 exigent une décision de puissance revue, 878 n’ont pas un profil national exact unique, et quatre n’ont pas un tuple fournisseur exact. Les changements d'identifiant de site doivent être conciliés et la preuve d’accès public appliquée. Ne pas réutiliser les entiers d’identifiants SQLite entre générations. Ne pas changer simplement le SHA du descripteur Electroverse.

## IZIVIA FAST de Fécamp, tarif direct revisité

La [carte IZIVIA officielle](https://izivia.com/carte-bornes-de-recharge-izivia) et son tarif de station ont été consultés le 5 décembre pour la station exacte FRIZFPFAST97. La fiche actuelle confirme deux CCS 150 kW ; le Type 2 22 kW présent dans l’IRVE et l’ancienne carte ne figure plus dans la fiche officielle courante. Ne pas étendre le prix AC. La réponse de prix SHA `ff2ace1eeb4a33f54ea0e0f11c3f46863af70b078c9c9846576cf133cae9c420` confirme 0,30 €/kWh à 9–11 h et 15–17 h, 0,35 € aux autres heures, barème de départ valable pour la session, kWh et minutes entamés, zéro pendant les 60 premières minutes puis 0,30 €/min, et un **plafond de 50 €** absent de l’ancienne preuve. Ne pas réutiliser le prix d’octobre comme s’il était complet, ni classer sans vérifier le traitement du plafond, les limites horaires et la portée exacte du temps facturé. Cette preuve ne qualifie pas d’autres stations ni Electroverse.

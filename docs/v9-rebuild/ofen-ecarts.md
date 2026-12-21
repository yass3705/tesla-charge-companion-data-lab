# Suisse — pourquoi conserver les deux inventaires

[Comparaison en lecture seule](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50830056164) du 21 décembre 2026. Source [OFEN](https://www.bfe.admin.ch/fr/je-recharge-mon-auto-api), accord requis avant utilisation commerciale. Base TCC 5aafa7662f030679eb005a9d58b662ed0f0453c7, dernier DIEMO non vide inspecté du 17 décembre à 08:29 UTC.

Sur 19 824 clés TCC, 8 008 codes bruts communs et 8 979 clés communes après casse, tirets, étoiles et espaces. Parmi les 10 845 restants, 154 ont plusieurs occurrences TCC. Aucune collision entre formes TCC distinctes ni correspondance supplémentaire avec uid. Le diagnostic spatial utilise la dernière position rencontrée par clé, jamais pour transférer une offre.

|Opérateur TCC|Écart|Aussi DIEMO|Aucun emplacement OCPI à 20 m|
|---|---:|---:|---:|
|eCarUp|6821|6299|6704|
|Move|2440|2016|2004|
|GoFast|563|0|193|
|Eponet AG|288|288|209|
|Saascharge|218|218|29|
|PLUG N ROLL|134|134|68|
|Ensemble|10845|9181|9440|

1 363 autres clés n'ont que des EVSE identifiées différemment à proximité, 36 ont une voisine sans code et 6 uniquement des emplacements vides. Exemple AVIA VOLT Suisse AG CHAVIE10739 dans le deuxième groupe. Les différences de diffusion sont plausibles, les suppressions ou changements d'identité restent indémontrés.

Sur DIEMO, 1 664 absentes et 527 multiples restent indéterminées. Sur les 8 654 uniques, 126 accès restreints, 2 tests et 8 526 accès publics (6 724 librement accessibles et 1 802 à accès payant, sans conclusion sur le prix de l’énergie). Parmi les publics, 7 803 Type 2 ou CCS Combo 2 avec puissance positive déclarée, 639 sans puissance positive documentée, 81 autres profils avec puissance et 3 autres sans puissance. Les 84 autres portent uniquement CHAdeMO (83) ou Type J (1). Le filtre technique suppose un véhicule sans adaptateur. Il ne garantit ni admission par contrat ni disponibilité. Ne pas utiliser les valeurs par défaut 11/50 kW du compilateur comme preuves. Aucun retrait ni changement tarifaire.

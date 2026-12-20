# Recette FR du 20 décembre, sans promotion

Base Git 2bf1f173565272f0f5c6a4aae45517443a32161b, révision 2fe8426db8465d3ddaa55e39602ac86018837fa7. IRVE accepté 50600555197 / 17355926405 du 20 à 08:14:07 UTC. REVE 50579096988 / 17346668051. Le chemin général de3702849 scripts/build_snapshot.py 1261–1286 recopie les tuiles précompilées, sauf R9 historique. Une collecte réussie ne les remplace donc pas à elle seule.

## Reçus cumulés de recette

Run 50605443732, commit 241bbd79a93c97521fd40a3b28ee23f9d40c006b. Les artefacts de décision contiennent les IDs et catégories. Les nombres ne se cumulent pas entre lignes.

|Run producteur|État archivé|Groupes complets|Devis modifiés|Reçu Actions|SHA256 du reçu|
|---|---|---:|---:|---|---|
|50427000211|17284911641|2|443|17357218238|42fe31d72c7a44194660ce64a1126424903ae66dd7ce38e11e5f9b9d43bbd481|
|50565059689|17341621456|3|556|17357865932|39683a5bfb64956c5c6dcd899165894d8afe1d33c728f315748b88c40a56c408|
|50583502505|17349782019|3|556|17357741578|3c3fd1e063e0ea67baea24b1c689f460b5a4aec3346ea7fcc8579762275789a5|

18 000 sur 22 818 emplacements. Dernier groupe inachevé exclu. 404 + 39 + 113 prix changés, à périmètre et règles hors prix identiques. Aucun retrait parmi 89 991 offres. Les ID absents de la recompilation ne prouvent pas une disparition fournisseur. Test moteur 20 kWh, 30 minutes à midi UTC, sans post-charge.

Electra eMSP, résiduels du 19 octobre contre IRVE courant, scripts/residual20.py sur all.json.gz et residuals.json décompressé. 53 101 lignes, 1 509 exactes, 22 545 normalisées, 4 348 collisions et 24 699 sans correspondance. Parmi les 24 054 correspondances uniques côté IRVE, 22 581 sans attribution de grille, 1 221 auparavant sans EVSE national, 220 non actives exclues et 32 sans tarif au catalogue. Aucune attribution par seule identité.

## Brouillon de transfert

Conserver dans un registre privé append-only le reçu par cycle, offset et manifeste, empreinte du contenu du groupe indépendant du run, empreinte du moteur, origine et décisions. Réénumérer les checkpoints autorisés par pagination à chaque préparation de recette. plan.py simule le rapprochement après authentification et exclut doublons, conflits et groupes incomplets. Relire le tip avant acquittement et reconstruire si changement. Refuser tout changement hors overlay FR Electroverse et toute perte. Révoquer le candidat en ignorant son reçu. Aucun écrivain actif. Les empreintes versionnées ne remplacent pas les fichiers Actions après expiration.

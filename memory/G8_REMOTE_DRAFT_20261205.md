# TCC V9 — Recette technique G8 du 5 décembre 2026

## Candidat et décision
**G8 PASS.** G9 ouverte pour recette utilisateur.
- Code `807ddae1cdd7b6d8958fef8b8b5b45fe0a3482de`, snapshot `fcd75fcff55d9d93f43c18dea57ce76042a65172a75fc4ebf626d1a397499645`, bundle `4af0ba2ab62f820889020866b69068d4c0a2ac3959110f01bddb5662422029b3`, SHA du manifeste effectivement reçu `33e3843e8d8d6c3eac8de8b49ecd3065e6c37116e97c0fb0b187b315924b7462`.
- Brouillon isolé, non indexable, jamais publié : URL communiquée seulement dans le chat de recette.
- 3 728 fichiers listés, plus le manifeste (376 593 603 octets avec manifeste). 42 sources. Diff du paquet de référence : moteur de prix, modèle de session et interface uniquement, aucun tarif ou catalogue source modifié.
- Stockage restauré et vérifié sur 11 505 fichiers. Deux retours arrière exacts restent accessibles, ainsi que le brouillon de référence. Le pointeur de publication Netlify et le site public GitHub Pages (index et manifeste) sont inchangés. Aucun changement de collecte, de secrets de projet ou de Mac.

## Chaîne réelle
[Filiation et reçus](https://github.com/yass3705/tesla-charge-companion-production/blob/dd78b8e5fbeab8bc7ed893d89a470ab8f0859f87/docs/v9-rebuild/evidence/g8-candidate-lineage-20261205.md) : renouvellement Data Lab `47107871283/1`, ZIP dérivé `15720488072` (320 empreintes internes exactes, 136 reçus), import `15720209546` (CH et DRIVECO export/import exacts, 2/29 et 27 derniers états conservés), La Borne Bleue `15720747225` (gzip 34 329 octets, SHA `58acfcc6f5cf9a3a19fdf70c3ff7510f34a18a26f74cd6bb15925f016a29d55b`). Ces contrôles ne transforment pas les imports isolés suivants en admissions runtime. Les tarifs du brouillon appartiennent à un instantané validé, pas à une interrogation en direct.

## Intégrité réellement servie
Vérificateur canonique `check_v9_remote_preview.py --all-fragments` sur HTTPS : `remote_static_verified`, 3 358 fragments signés, 2 448 shards indépendamment téléchargés et comparés, huit conteneurs opérateurs complets vérifiés, jointure France et crosswalk exacts, manifeste et modules exacts, `noindex`. SHA du reçu des shards `8b174e78cb1a15f175f9283d2a0be7b6507a6ac32005a67b9a0b0949d572c77d`. Les preuves de navigateur et de livraison GitHub sont séparées (le vérificateur statique ne les marque pas comme vérifiées).

## Firefox natif distant sur l'URL immuable
[Run privé 47542483606, job 145743650260](https://github.com/yass3705/tesla-charge-companion-private-storage/actions/runs/47542483606/job/145743650260), commit du workflow `0a6a12d69619ed2b8c4a68d2660900b49156f395`, lecture seule, étape 10 en succès. 11 empreintes de classement identiques à 1280 et 390 px, aucune erreur source. Simulation, paramètres batterie, carte utilisable au clavier, pagination 20/40/60, filtres opérateur et 50 kW, catalogue Tesla autonome, formulaire et report, rayon 100 km dans le groupe adresse sur ordinateur et mobile. Les abonnements non qualifiés restent exclus. À Paris, contrôle de performance G7 sur les mêmes octets : 5 km, 604 stations, 438 chiffrées, 9,170 s contre 12,005 s sur le parent dans le même runner lors de la répétition locale. Le cas de charge à 100 km en très forte densité n'est pas un critère bloquant.

Recherche | Pays | Stations | Chiffrées | Classement SHA-256
---|---|---:|---:|---
Fécamp Carrefour Allego | FR | 17 | 6 | e8f1591a09c66316ac4855568252acd20a306ab1719add85d2b07bd633b93049
Rouen | FR | 210 | 43 | 0180d62446f27d4ef1a77b3a1437a9ca7df61dedcfa3fdd1bb856801835b8548
Lyon | FR | 231 | 137 | 74f15d4c3015226cdfdcdc4be97645fb85688eaa83d7d41f21b738cd7b8dc136
Milan | IT | 11 | 11 | d844fad9bbc0758aebc1634f309c296d36679d80a6c7132ee713d1dbb3fc2b8c
Berlin | DE | 813 | 2 | 1a897dd39bdb43794c71deed2d9ad4ab9bd52388e2625aa9609103b5672b0e99
Amsterdam | NL | 1369 | 308 | ed1c764ebfe27e1cde911d39c91fd56e0bbe25f059cea306dffdd2494e36774f
London | GB | 2434 | 1 | 8f7617808d3854322afa6d255f01f39bf09c5b5c675969d7a41c7d3d792d1469
Brussels | BE | 955 | 119 | 282b84f392fca1e08ed053163487b3f0b5688d5a184f8edc669edce825743836
Zurich | CH | 188 | 28 | 6e4fb4c0a2cf6daf144e17776930f35f7b0636f0a84c0f416807d9a95c5bcc00
Madrid | ES | 323 | 2 | 1175a7a00e0ea75d5c4461b45556bf4a752d8c4749dc96f9bbcbd9bf8807b088
Agadir | MA | 2 | 1 | c6a9f46a5e02ae5c98d9eef775e53dbbe522fbe3705a0ca40e78270fc8a7f457

## Recherche du motif G5, depuis la prise de la fiche réellement servie
Carrefour Fécamp / Allego : fiche cible accessible, 8 points (4 AC, 4 DC), les trois canaux sont affichés, aucun tarif calculé ni brut, « Prix non disponible ». Le journal actif épinglé par le descripteur distant a été recherché par la **référence exacte de source effectivement affichée** `FRALLEGO9004281`, et non par rapprochement supposé du suffixe. Il contient un tarif source mais aucune association admissible : 4 comparaisons AC sans preuve de l'identité individuelle, 8 comparaisons DC à courant incompatible. Le même résultat est retrouvable dans l'archive précédente. Les deux identifiants examinés ne figurent pas dans les bindings tarifaires servis. Une source tarifée ne devient pas un prix proposé sans jointure sûre. Descripteur distant effectivement reçu SHA `64f7a3eae72ed1b2902cb5480327ebc4c228f46560ea2b60f2d34fbb9837ebf6`. L'identité simulée v6 ne constitue pas une admission.

## Suite
La recette G9 est à effectuer par l'utilisateur sur le brouillon exact. Toute migration publique exige un feu vert distinct.

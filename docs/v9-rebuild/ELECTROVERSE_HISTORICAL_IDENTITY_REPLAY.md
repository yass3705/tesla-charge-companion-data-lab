# Rejouer la jointure historique Electroverse, sans renouveler la collecte

Le fichier importé par Data Lab (`617bb577af4e666ea8978b813db8f550e7b92e6a`) est **à l'octet près** celui produit par l'ancien workflow `36271842757` : blob Git `00281c116c4bd10b4d74130c028e23f97a87d223`. Le script source de cette cartographie est la version introduite à `683ee49f51aa35c7e0f0ad797c47d8c8463f75fd`, blob `4334625c443b2162b91e31cde40a4d9dd1bf3a5f`. Ne pas utiliser le fichier plus tard modifié par des exceptions en guise de version initiale.

1. **Station.** Le constructeur historique lit uniquement les coordonnées de l'inventaire vectoriel Electroverse et les stations de l'IRVE. Il collecte des voisins à 50 m et retient les plus proches réciproques à 15 m maximum ; de chaque côté, le deuxième candidat doit être au moins 10 m plus loin. Les identifiants de PDC viennent de l'IRVE. Un code opérateur numérique pouvait être copié du champ de carte `display_operator` ; il n'entre pas dans la règle. GPS seul ne prouve pas une prise.
2. **Prise.** Le chemin de base de `build_electroverse_france_evse_overlay.mjs` retrouvait dans la station le `physicalReference` normalisé, unique côté IRVE national. Les règles plus récentes pour suffixes, correspondances de groupes, cas opérateur ou preuve applicative sont distinctes et ne sont pas rejouées comme si elles étaient automatiques.
3. **Vérification stricte.** Le diagnostic ne retient qu'un code complet cohérent, un propriétaire national et un propriétaire fournisseur uniques, la cohérence du libellé opérateur issu indépendamment des deux jeux, la proximité actuelle et un seul connecteur compatible en type, courant et puissance. Pas de rapprochement à partir d'une adresse ou d'un nom seuls ; pas d'alias inventé, ni de prix groupés. Une correspondance ainsi préparée reste un candidat d'identité à examiner, **pas** un tarif admissible ni une entrée du registre opérateur de G5.

## Reproduire sur la génération pilote réelle

Vérifier que les checkouts propres et locaux correspondent au journal `313b109b2b68558766de941fa3c567b33e959670` et au pointeur public TCC `5aafa7662f030679eb005a9d58b662ed0f0453c7` (parent `2ab279a555714d498f212b06ddc58b15c95f3dd8`), et que la console dispose localement du mapping d'origine et du code historique dont les blobs sont donnés ci-dessus. Le checkout TCC doit inclure son manifeste, la preuve et l'inventaire IRVE français, et tout `snapshot-inputs/FR/platforms/electroverse`.

    node --test tests/ev_fr_historical_identity.test.mjs
    node scripts/ev_fr_historical_replay.mjs JOURNAL PROD HISTORIC_MAP HISTORIC_SOURCE

Le lecteur vérifie les empreintes des reçus et des objets d'entrée, reconstruit les candidats de station avec le morceau de code historique **exécuté** mais coupé de toute entrée/sortie, vérifie la parité des paires, puis compare les identifiants des candidats du jour à toutes les tuiles Electroverse du TCC épinglé. Le fichier historique sert à comparer les correspondances ou à vérifier la provenance, jamais à remplacer un prix récent. Les agrégats n'incluent aucun secret ni jeton.

Aucun nouvel appel au fournisseur, aucune activation et aucune publication. La tarification complète, les exceptions de groupe, les statuts à appliquer à TCC et l'écriture restent distincts.

## Résultat de la recette réelle

Les 6 tests ciblés passent. Le code historique et sa transposition ont rendu exactement les mêmes 29 325 paires de stations sur les deux jeux épinglés. 4 172 des 5 520 sites détaillés du pilote ont une paire géographique. La règle historique de PDC exact rend 3 471 observations EVSE, dont 1 241 ne figurent pas dans la cartographie originelle pour la station correspondante. Après les contrôles d'identité plus stricts : 361 PDC sans doublon, dont 228 déjà présents et 133 absents des 318 tuiles Electroverse du TCC épinglé (84 766 IDs distincts). Les 133 portent tous une composante énergie ; statut brut : 66 disponibles, 21 en charge, 40 inconnus, 6 hors service. Aucun prix admis, aucune publication. Ces tests vérifient les garde-fous, pas une précision de terrain exhaustive.

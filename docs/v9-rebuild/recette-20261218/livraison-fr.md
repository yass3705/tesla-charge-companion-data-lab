# Livraison isolée France · 18 décembre 2026

## Périmètre et intégrité

[Production 5c6e1d5](https://github.com/yass3705/tesla-charge-companion-production/tree/5c6e1d540b22b8c2285acc78a57dc20a10993d3f) associe les PR 196 et 198. Le [workflow en lecture seule](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/50384162886) reprend le paquet du shell 50318558192 contrôlé par SHA-256 et réinstalle les fichiers du manifeste public d58ae1f5eebfb8e95f6d308f70b70e8639315d1f, pointeur 683c03380961ece3e0fe5e702b9945928a92d855. Il compile les transitions IRVE, intègre le moteur de session, recalcule l’empreinte moteur du shell et le manifeste du paquet complet. La seule différence dans les données publiques est la revue IRVE française. Les fichiers Espagne sont identiques, y compris l’overlay 50375589833, artefact 17261892852, génération e6d3ca15317d4293a28feed1e823c2652723e261957480389c035d43dbfac496. Aucune mutation des collectes.

[ZIP 17266015546](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/50384162886/artifacts/17266015546) de 130 271 932 octets, SHA-256 d78bb61e1a6153927959631c36515900ff66786edb6e325a7c5e3b1c33cfa501, expiration GitHub le 17 janvier 2027 à 20 h 42 UTC. [Reçus](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/50384162886/artifacts/17265601270) et [comparaison permanente](candidat-fr.json). Le shell garde son identifiant de base. Pour distinguer ce candidat utiliser le SHA du ZIP et le commit de construction.

## Recette

48 recherches par clic sur Simuler, 12 parcours × 2 largeurs × 2 builds locaux. Chrome à 1 280 et 390 px, 5 km, batterie de 20 à 80 %, classement coût/km. Réseau extérieur bloqué, calcul d’itinéraire réel non testé. Le diff porte sur les tuples station, canal, offre, EVSE, connecteur, montant avec multiplicité. Les 9 villes et Honfleur ne changent pas. Saint-Léonard conserve 8 calculs Direct, passe de 11 à 37 Electra et de 23 à 49 Electroverse. Au Havre, 153 → 150 Electroverse, retrait de trois zéros sans preuve. Aucun autre retrait. Les résultats représentent des calculs dans les zones testées, pas un inventaire national ni une validation de chaque tarif.

## Suisse et Italie hors livraison

[Suisse, deux inventaires et comparaison des occurrences](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50384428642). Le décompte utilise les objets d’offre complets, car un simple ensemble d’identifiants masque deux lignes. Les 3 589 exclusions du candidat suisse se décomposent ainsi.

| Premier motif | Direct | Abonnement |
|---|---:|---:|
| EVSE absent des extractions du 16 et du 17 décembre | 1517 | 424 |
| Présent dans le brut, hors projection | 63 | 55 |
| Plusieurs cibles dans le nouvel index | 527 | 521 |
| Multiplicité ancienne ou doublon | 141 | 141 |
| Opérateur changé | 74 | 72 |
| Type ou puissance changé | 37 | 5 |
| Autre preuve de site divergente | 10 | 0 |
| Identifiant de station seul | 2 | 0 |

Ne déduire aucune fermeture de la seule absence. Préserver les offres et leurs preuves historiques, exclure toute réattribution automatique. La PR 197 reste séparée.

[Italie, journal original](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38734681101). Les 75 025 identifiants de référence ont été recomptés à l’emplacement 0 du groupe historique. Le nouveau format utilise la liste en position 6. La clé du groupe candidat identifie un connecteur. Préserver les deux lecteurs séparés. Sur les 7 230 identifiants sortis, 4 914 existent encore sans connecteur alimenté pris en charge, 2 316 sont absents du relevé, aucun connecteur admissible n’est perdu par la projection. 284 identifiants changent de station et 18 changent de puissance, catégories potentiellement sécantes. Les 1 414 statuts REMOVED du relevé ne peuvent pas être reliés à ces écarts sans l’archive détaillée. Aucun effacement justifié individuellement. HRA et HER coexistent dans le fichier servi (832 et 305 références), comme 220 et EDN, BPA et TCA. Ne pas les substituer globalement. Le ZIP du run ne figure plus dans les artefacts accessibles. Conserver le dernier bon catalogue.

## Renouvellements distincts

La [construction séparée](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/50382714253) a sélectionné des archives plus récentes que les reçus servis pour EVGO Maroc (17264822979), La Borne Bleue (17243034407), Métropolis (17239383753) et DRIVECO (17239397175). Elles ne sont pas intégrées dans le candidat France. Ionity UK conserve la dernière version valable après échec d’un invariant. Le reçu de flux REVE de 14 h 04 est antérieur au lot servi de 19 h 51. Le marqueur du manifeste public prévaut. Cycle complet non démontré. Voir [table des sources](sources.csv).

## Garde de livraison

1. Ne pas transmettre ce ZIP de branche directement au déploiement. Le workflow protégé exige une préparation manuelle sur main par le propriétaire, première tentative réussie, avec le SHA de main et un identifiant de snapshot propre. Aucun feu vert donné ici.
2. Après accord distinct, intégrer uniquement les deux correctifs FR par la voie protégée. Préparer le paquet via deploy-v9-global-mac-preview.yml avec prepare_reve_handoff, sans publication. La préparation doit reprendre le dernier pointeur réel, recompiler les transitions et préserver ensemble la base et les offres Espagne. Arrêter si le différentiel de données dépasse la revue FR ou si le shell diffère hors empreinte et identifiants de version. Ne pas substituer un renouvellement suisse ou italien.
3. Rejouer la comparaison locale sur le paquet de préparation et son témoin actualisé, vérifier le manifeste, les 52 ajouts et les zéros exclus. Si le pointeur ou la génération change, recommencer avec la nouvelle base sans bloquer REVE. Vérifier la compatibilité du nouveau moteur avec le manifeste de données avant bascule. Le test local n’autorise pas à déclarer la bascule distante validée.
4. Après feu vert de publication, suivre deploy-exact-reve-ui-handoff.yml avec le run de préparation admis, vérifier les contrôles de concurrence, le couple moteur/données et le dernier overlay, puis verify-v9-live-pages.yml sur la révision effectivement servie. En cas d’écart, conserver ou rétablir le dernier moteur validé avec ses données compatibles, sans écraser les lots ultérieurs. G9 reste à Yassine.

## Contrôles complémentaires

[Réouverture de l’archive et matrice Chrome](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/50385095410) · [Résultats](abonnements-fr.json). Les 2 826 fichiers du manifeste du candidat ont été revérifiés, soit 771 451 557 octets. Les 2 185 fichiers du manifeste de données publiques ont été contrôlés à la construction. Le [contrôle préalable en lecture seule](controle-livraison.py) s’exécute depuis un clone de Production contenant les deux révisions de données. Il refuse une nouvelle pointe ou un nouveau déploiement. Ce contrôle ne remplace pas le verrou du workflow protégé.

Les 11 sélections par largeur ont été comparées au témoin, puis désactivées. Les résultats de session par abonnement et les nombres de lignes Electra+ tarifées sont identiques avant et après. Les 137 calculs Bélib’ non-résident, 160 résident et 13 La Borne Bleue à Paris, ainsi que les 2 et 16 calculs Move Comfort à Zurich, proviennent du moteur de session. La colonne rendered mesure uniquement les lignes Electra+ calculées par le rendu détaillé, absentes de la liste des offres de session. À Paris, 3 lignes Essentiel et 37 Smart, à Serris 26 et 26, au Havre aucune. Il ne s’agit pas de stations distinctes ni d’une comparaison exhaustive des montants Electra+ par prise. Le test tarifaire Electra+ indépendant couvre la remise sur énergie et la conservation du forfait. Les autres abonnements géographiques restent hors preuve.

[Contrôle suisse du 16 au 17 décembre](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50384657792). Les 118 exclusions de projection correspondent au contrôle pays ou GPS. Deux candidats à une conservation de l’offre historique, CH*MIG*E*247036 et CH*SCH*EJTSW552505SCH, ont chacun une occurrence dans chaque inventaire brut, la même prise de 22 kW, les mêmes caractéristiques de site et aucune restriction tarifaire par station. Proposition limitée à ces deux empreintes d’offre du journal, avec revalidation des identifiants littéraux uniques et du groupe entier à chaque import. Elles ne certifient pas un nouveau prix. Aucune reliaison suisse activée.

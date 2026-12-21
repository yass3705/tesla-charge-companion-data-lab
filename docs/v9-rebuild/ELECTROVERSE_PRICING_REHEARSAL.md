# Recette locale des tarifs Electroverse sur identités historiques strictes

## Résultat 21 décembre 2026

**Cette recette n'est pas publiable.** L'identité a été fortement corroborée par le chemin historique, mais la règle G5 actuellement installée exige toujours une preuve indépendante de l'opérateur fournisseur dans son registre. Aucun contournement, aucun reçu d'admission et aucune publication. La tarification a été testée sur les seules données fraîches du pilote.

- 361 identités examinées, dont 133 PDC absents de l'overlay TCC épinglé. Les 127 nouveaux tarifs calculables sur tous les scénarios sont répartis en 87 disponibles/en charge et 40 au statut inconnu, conservés pour examen. Six prises sont explicitement hors service ; pas d'approximation.
- 166 tarifs existants de même canal et même portée comparés exactement : 159 grilles identiques, 7 différentes. Les 62 prises non opérationnelles ne sont pas proposées à l'actualisation. Tous les prix déjà en ligne sont conservés à l'identique.
- 13 scénarios par grille : 3 809 scénarios pour les grilles admises en **recette** (1 651 nouvelles, 2 158 comparaisons existantes), jours ouvrés/week-end, nuit, traversée de fenêtre, seuils autour de deux et quatre heures et frais après charge. Le contrôle négatif sans tarif n'obtient aucun prix. La durée de connexion comprend explicitement les minutes de recharge et de stationnement.
- Les 87 candidats actifs sont simulés en mémoire sur six tuiles existantes. Les 89 991 offres originales restent identiques. Retour arrière par restauration des octets exacts et comparaison SHA-256 de la totalité des 318 tuiles. Aucun autre fichier/source/pays n'est écrit ou manipulé.
- Exemple : Herblay Action CCS et Type 2, 20 kWh donnent 11,20 € dans le scénario de jour, sans extrapolation. Meaux Canton passe de 9,00 € à 11,80 € pour 20 kWh dans une comparaison exacte du même canal, sans modifier TCC.

## Reproduire

Reprendre les checkouts épinglés de la recette historique, puis fournir à part le compilateur d'origine `scripts/build_electroverse_france_evse_overlay.mjs` à l'objet Git `8fe74fa21e109faa69db98392bfeab8cb2ef8ef1` (SHA-256 `0263bd3d2b06d50748ddee0a8d3cd64c582c0aed2072f671dd6c79c75e626e60`) sous le nom local `price-compiler-source.mjs`. Télécharger le moteur public exact [pricing-engine.js](https://yass3705.github.io/tesla-charge-companion-production/runtime/assets/v9/pricing-engine.js), SHA-256 `fb08ae28be4a897a1585f9e7a6a46bec4ab158f94b1370eec42c9136c8848e2c`. Effectuer la recette depuis un répertoire temporaire, hors des checkouts des données. Deux entrées sont vérifiées avant usage ; seuls les calculs purs du compilateur historique sont chargés, sans ses autres accès ou sorties.

    node --test tests/ev_fr_pricing_qualification.test.mjs
    PRICE_QUAL=1 node scripts/ev_fr_pricing_rehearsal.mjs JOURNAL PROD HISTORIC_MAP HISTORIC_SOURCE

Le second appel marque les résultats exclusivement comme aperçu non publiable. Il n'écrit que le fichier local de cas du moteur (pas dans les données). L'aperçu ne remplace ni offre existante ni autre canal. La limite de sept jours, la devise EUR explicite, l'énergie strictement positive et les autres composants explicitement renseignés s'appliquent. L'auteur de nouvelles grilles temporelles doit préciser les fenêtres, les seuils et le tarif, pas remplacer un horizon fini par un tarif permanent. Les dates de fin, marqueurs non reconnus, frais manquants/VAT non explicite ou comparaison abonnement/canal ambiguë sont bloqués.

Le shell public TCC et le fichier de moteur ont été vérifiés au navigateur, mais le moteur n'est pas accessible depuis le contexte de lecture du navigateur pour y injecter les entrées de recette. Le pilote isolé a donc été exercé avec **le même moteur déployé**, localement, pas comme un test d'affichage complet du site. Aucune modification du site ni appel fournisseur.

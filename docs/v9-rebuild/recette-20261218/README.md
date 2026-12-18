# Recette technique V9 · 18 décembre 2026

Le [site](https://yass3705.github.io/tesla-charge-companion-production/v9-production-shell/) sert le shell 2026-12-18-r50318558192. Publication Pages 50319282676. Le pointeur 683c03380961ece3e0fe5e702b9945928a92d855 désigne d58ae1f5eebfb8e95f6d308f70b70e8639315d1f. Le SHA-256 du manifeste vaut e0ff5e10b5f86321ff1995cfe04e889bf32a8ab636a7c60464c7531c732bf3b0. Les résultats des candidats sont isolés. Aucun déploiement et aucune validation G9.

## 1. France

[PR 198](https://github.com/yass3705/tesla-charge-companion-production/pull/198) · [PR 196](https://github.com/yass3705/tesla-charge-companion-production/pull/196) · [Compilation et navigateur](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50382057202)

IRVE du 18 décembre 08 h 20 UTC, 53 695 stations, 175 499 PDC. Les deux catalogues compilés restent ceux du 19 octobre (Electra) et du 10 octobre (Electroverse, certaines lectures en septembre). L'archive Electra du 14 décembre est évaluée séparément. Voir [qualification](../QUALIFICATION_EMSP_FR_20261218.md) pour les motifs et les huit paires Carrefour. Aucun tarif de site de Carrefour propagé. Aucune preuve de couverture exhaustive du fournisseur Electroverse.

Le compilateur 844c1ad6e56824c9b4c452d3cb1ecf3c3067e4da vérifie les deux empreintes de station avant et après, les groupes entiers de 20 et 6 PDC, leur unicité nationale et les manifestes dont les tuiles sont contrôlées. Il conserve les autres exclusions à l'identique (29 395 et 26 249). Pas de réécriture de prix ni de durée de validité. Les offres sont au niveau EVSE vérifié. Les 30 configurations IRVE ne constituent pas 30 observations fournisseur indépendantes.

Dans le navigateur isolé, seule la revue recalculée avec son manifeste et le moteur de session de la PR 196 remplacent les ressources correspondantes. Le clic Simuler à Saint-Léonard rapporte 26 offres chargées et 26 calculées par plateforme sur chaque écran, 8 résultats Direct dont un Lidl et 11 cartes. À 5 kWh et 60 minutes à midi UTC, 30 configurations par canal à 1,25 €. Sur le pays, 68 276 → 68 302 offres Electra calculables, 63 592 → 63 618 Electroverse avec le garde-fou zéro des deux côtés.

| PDC dans le candidat | Electra eMSP | Electroverse |
|---|---:|---:|
| Prix calculé sans conflit détecté | 68 116 | 58 231 |
| Ambiguïté détectée | 608 | 484 |
| Offre rapprochée mais incalculable | 6 291 | 117 |
| Grille au site uniquement | 54 322 | non vérifiable |
| Site sans grille dans la copie | 32 | non vérifiable |
| Couverture ou rapprochement non démontré | 46 130 | 116 667 |

[Ventilation par réseau](reseaux.csv). Chaque colonne totalise 175 499. Un prix calculé ne certifie ni sa fraîcheur ni une nouvelle identité G5. Les 32 absences concernent la copie Electra d'octobre. Aucune absence actuelle n'est établie par cette seule copie. Les diagnostics de distance, puissance et statut restent distincts.

PR 196, 166 calculs de configuration passant de zéro à indéterminé et aucun autre changement dans ce rejeu. La gratuité prouvée est conservée sur fixture. Les trois PDC M2108 portent energy_price_not_published dans les deux canaux. Aucun tarif de remplacement.

Lidl Direct, [rejeu](lidl.cjs) du profil lidl-plus-ac sur les configurations AC 22 kW uniquement, 1 185 calculs à 1,45 € pour 5 kWh. Depuis Production lancer node avec ce script suivi des chemins vers france-direct-offers.json, france-static/all.json.gz et le dossier des modules assemblés comme dans le workflow. Aucun tarif promotionnel extrapolé. IZIVIA FAST, essai 59/60/61 minutes de charge continue à midi UTC pour 5 kWh, 1,75 / 1,75 / 2,05 € sur FRIZFEFAST9711 et FRIZFEFAST122. Le test izivia-fast-direct-pricing accepte désormais les bornes de puissance identiques de la source réelle. Tests complémentaires réussis sur les bandes Electroverse, frais SOC80, Electra Plus, résumé des abonnements, fuseaux et regroupements. Ces tests ne constituent pas une validation géographique exhaustive.

## 2. Provenance

[Tableau des 65 sources](sources.csv) · [Vérification](verifier.py). À lancer depuis un clone Production avec la révision publique disponible et gh authentifié. Le contrôle porte sur les SHA-256 des fichiers Git, les identifiants et empreintes des archives GitHub lorsqu'un reçu existe. Les 14 rapprochements d'artefacts ne signifient pas que 14 ZIP ont été décodés. 11 sources acceptées, 3 partielles, 2 avec conservation de la dernière valable, 10 désactivées et 39 sans reçu courant. Les dates des fichiers restent distinctes des dates de collecte. Les archives homonymes plus récentes ne sont pas certifiées interchangeables.

- [Suisse](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50381298058). Archive 17207827776 sans inventaire admissible. Archive 17095146676 du 17 décembre 08 h 29 UTC effectivement relue et compilée. 13 004 stations et 19 645 EVSE contre 13 432 et 19 978 servis. 14 740 offres Direct et 1 496 abonnements historiques conservés. 3 107 offres exclues pour EVSE manquant ou ambigu et 482 pour station, connecteur ou puissance modifiés. Ne pas présenter les tarifs du 15 octobre comme renouvelés.
- [Italie](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/38734681101). L'inventaire servi du 30 août est identique à la référence Stable 0a6d2c34 par SHA-256 8cbeeb5daa8f4945dc7d872525991993895af5db6aaf813770c7edb726f5f752. Le journal du 15 octobre prouve la parité interne des 71 846 occurrences connecteur du candidat. 67 795 EVSE communs, 7 230 anciens seuls, 3 779 nouveaux seuls, 284 changements de station, 18 écarts de puissance. Parité tarifaire non certifiée. Archive du run indisponible, aucun remplacement.
- Espagne. Entre les publications 50324742523 et 50375870831, 28 753 identifiants Direct REVE dans chacune, 15 offres modifiées, aucune perte ni addition. Manifeste du 18 décembre à 19 h 51 UTC, collectionComplete=false. Le reçu agrégé de 14 h 04 ne date pas le dernier lot. Cycle complet non établi.

## 3. Navigateur

[Recette du site effectivement publié](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/50382160265) · [Résultats par ville et largeur](parcours.json) · [France](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/50381351891) · [Abonnements](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/50382471624)

Les 18 recherches à 5 km ont abouti sur Chrome 1 280 et 390 px, sans débordement, classement coût/km. Le scénario emploie les coordonnées et désactive le routage public. Les 88 fichiers communs ont été contrôlés par empreinte. 54 sources actives vues sur les deux écrans, hors données locales utilisateur. Les compteurs par canal recensent des calculs et peuvent inclure plusieurs configurations de la même prise. Les zéros observés ne constituent pas une certification de gratuité. Paris avec Bélib’ non-résident sélectionné, 137 calculs abonnés et 137 publics sur chaque écran, puis retour sans abonnement et filtre Bélib’ public. Le parcours ne valide pas chaque abonnement de chaque opérateur.

[Contrôle navigateur M2108](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/50382786093). La seule substitution dans le parcours publié est le moteur de session de la PR 196. Aucune offre à zéro sur les deux écrans. Trois résultats incomplets par canal. Le site public conserve son comportement antérieur tant que le correctif n'est pas déployé.

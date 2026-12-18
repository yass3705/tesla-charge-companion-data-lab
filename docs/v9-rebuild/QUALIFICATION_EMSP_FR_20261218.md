# France · simulation hors publication du 18 décembre 2026

[Relecture du ZIP](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50327917193) · [Test de régression rouge](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50375497896) · [Rejeu du candidat](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50375814157) · [Garde des prix nuls](https://github.com/yass3705/tesla-charge-companion-production/pull/196)

Les résultats concernent les deux plateformes eMSP, hors Direct. Le scénario est fixé au 18 décembre à midi UTC, 5 kWh et 60 minutes en charge. La simulation utilise le chargeur du registre, les exclusions IRVE, les frais vérifiés, le rapprochement et le moteur de session. Chaque offre est évaluée séparément. Aucune actualisation fournisseur ni publication. Le nombre de prix calculables ne mesure pas leur fraîcheur.

| Exigence | Contrôle | Résultat |
|---|---|---|
| Provenance | ZIP 16813384995 du 14 décembre contrôlé par SHA-256 et CRC, IRVE du 18 décembre, données 97fefac2234a3e908f0094d3c26166390aa05104 | Aucun écart sur les plateformes FR, registre, revue et inventaire compact avec 19535d3a39e019736339c9bf673717f78cbd380d |
| Conservation | Comparer les offres du 19 octobre aux offres de décembre | 3 242 références anciennes absentes du nouveau lot conservées. Aucune offre de décembre promue |
| G5 et déplacement | Deux stations Leclerc, instantané IRVE du 15 octobre 045283b7c074255485138cb9960a678acfffa85b vérifié par le condensat du registre | 20 et 6 PDC uniques, mêmes opérateur, nom, adresse, horaires et configurations, déplacements de 1,33 m et 0 m. Rejet si opérateur, adresse, GPS ou configurations altérés |
| Entrée TCC | Retirer de la revue dans une copie les seules 26 exclusions relocated_unique par canal, en gardant les preuves | 0 puis 26 PDC par canal, 30 configurations à 1,25 € chacun, dont ZZWN2 et RGQV2. Offres calculables Electra 68 276 → 68 302 et Electroverse 63 592 → 63 618 avec la PR 196 des deux côtés |
| Prix nul | tests/fr-emsp-zero.cjs | Gratuité explicite verifiedZeroEnergy conservée sur fixture. M2108 reste sans prix confirmé. Aucun exemple gratuit réel ainsi marqué vérifié |
| G5 et portée | Rapprocher Carrefour par identifiant complet puis contrôler chaque paire | Aucun alias validé, aucune offre eMSP Electra attribuée |

## Carrefour Fécamp

France, Allego, rue Charles Leborgne. Le site fournisseur est à 52,2 m de FRALLPEVCARSFCAMP et 0,3 m de FREVCP000155. Chaque suffixe ci-dessous a une référence physique FRALLEGO complète chez Electra et aucune FREVCE. Chaque paire figure dans IRVE. Les identifiants nationaux divergent malgré les configurations compatibles.

| Suffixes communs aux deux préfixes | IRVE de chaque côté | Limite fournisseur |
|---|---|---|
| 9004281, 9004282, 9004341, 9004342 | CCS DC 150 kW | 150 kW est un maximum de site |
| 9007021, 9007022, 9007331, 9007332 | EF et Type 2 AC 22 kW | Type 2 et CCS annoncés au site, aucune preuve EF individuelle |

Deux tarifs de site sans preuve EVSE → connecteur → tarif. Le motif est tariff_attribution_missing_evse_evidence. Il manque aussi une équivalence autorisée entre les préfixes. La règle expérimentale G5 v6 Electroverse ne vaut pas autorisation pour Electra.

## Décompte exclusif des références normalisées Electra de décembre

107 272 offres, 103 389 références, dont 101 789 dans IRVE. Le premier obstacle rencontré détermine la classe. L'égalité de prix ne valide pas les autres attributs.

| Classe | Nombre |
|---|---:|
| Même référence et prix compilé identique | 74 533 |
| Sans EVSE brut de même identifiant | 8 738 |
| Multiplicité IRVE, offre ou source | 4 144 |
| Hors inventaire IRVE | 1 600 |
| Changement de site | 110 |
| Distance | 396 |
| Opérateur non confirmé par nom | 7 245 |
| Plusieurs tarifs ou types au site | 4 631 |
| Configuration, statut ou multiplicité EVSE | 1 989 |
| Puissance, règle, montant | 1 de chaque |

Le filtrage est volontairement conservateur. Un écart de nom ou un état de charge ne prouve pas une incompatibilité permanente. La simulation garde les offres d'octobre et ne rajeunit pas leur date. Les statistiques par réseau du rejeu décrivent ce catalogue conservé. La colonne des sources brutes du rejeu correspond à octobre. La qualification de décembre est séparée dans qualification.json.

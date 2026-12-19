# France • preuve de rapprochement du 19 décembre 2026

[Exécution 50460683541](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50460683541) sur 574252424264971a1a714b6a0652c697de0409d1, diagnostic 17298598874. Le workflow proof19 vérifie le ZIP 16813384995 du 14 décembre et le manifeste Production c08dc4666e82df99f9617259cffb79525e13e153. Aucun appel fournisseur. Les identifiants sont normalisés NFKC, casse et séparateurs OCPI. Un état admis signifie présence hors liste de revue sur cet ID dans les tuiles historiques, sans garantie de simulation, d’unicité du connecteur ou de validité actuelle. Aucun tarif Direct utilisé.

| Sur 175 499 identifiants IRVE normalisés | Electra eMSP 19 octobre | Electroverse 10 octobre |
|---|---:|---:|
| Présents hors revue | 74 538 | 58 832 |
| Retenus en revue | 26 714 | 19 564 |
| Sans correspondance dans ces tuiles | 74 247 | 97 103 |

Pour ces 74 247, le ZIP Electra donne 40 205 sans ID exact normalisé, 1 901 à occurrences multiples, 30 377 autres grilles non qualifiées et 1 764 grilles simples au site. Aucune absence commerciale prouvée. L’audit côté résidus compte séparément des couples emplacement/PDC, dont 19 843 hors IRVE, 3 524 grilles non qualifiées, 975 identités ambiguës et 1 209 candidats. Ne pas additionner les deux populations. Aucun des 1 209 ne présente de lien direct EVSE → tarif dans les champs examinés. Aucun alias supplémentaire admis.

- BUMP FRBMPEBMP10486 et 487 (même préfixe), avenue Fritz Lang. Opérateur concordant, écart 0,3 m, statut AVAILABLE au relevé, 22 kW AC Type 2 côté IRVE. La source indique Schuko et Type 2 au site et 0,32 EUR/kWh dans la grille. Ni portée explicite par prise ni validité au 19 décembre démontrées.
- Carrefour Fécamp. Les suffixes 9004281/2, 9004341/2, 9007021/2 et 9007331/2 existent sous FRALLEGO et FREVCE en IRVE. Deux grilles sous FRALLEGO et aucune ligne FREVCE correspondante dans le ZIP. Aucun transfert par suffixe, puissance ou proximité.
- Electroverse. La release privée electroverse-checkpoint-lot-223 contient seulement electroverse-checkpoints.tar, actif 900165874, 624 640 octets. Le workflow de validation attend checkpoint.json et manifest.json. Le reçu de conservation 50258996967 ne démontre pas de lecture du contenu tarifaire. Aucun tarif récent déduit. L’artefact historique 16683737531 est annoncé expirant le 20 décembre à 16 h 14 UTC. Aucun déchiffrement ni redémarrage.
- Non-régression Leclerc et parcours dans la [PR Production 202](https://github.com/yass3705/tesla-charge-companion-production/pull/202). G9 reste ouvert.

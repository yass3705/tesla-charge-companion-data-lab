# Electra eMSP France — audit du 20 décembre 2026

[Rejeu GitHub](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50636932418) au commit d2b6484f50ef4f065b35eb9b5ebf7e94ea232264. Les contrôles précédents 50612598185, 50612806386 et 50613071501 ont été repris avec contrôle d’unicité des lignes témoins. Aucun changement de prix proposé.

## Entrées

- Production v9-public-data 802692f107bac7f6e632c8ca9bfb47d7860339c0, révision dfa630382549edafa68257e41cf6125d4e93c24d. Depuis 2bf1f173, seuls les deux manifestes racine et les fichiers REVE Espagne ont changé. IRVE acceptée le 20 à 08:14:07 UTC (extraction, run 50600555197, artefact 17355926405). Catalogue historique Electra du 19 octobre, 41 378 sites, 168 074 EVSE.
- Run 49399274598 du 14 décembre, archives 16813384995 et 16816595430. Empreintes ZIP vérifiées dans .github/workflows/scope20.yml. Dernière archive disponible sous le nom tcc-v9-collection-FR_electra_platform. Projection GraphQL identique malgré des versions de script distinctes. La sélection initiale des sites compatibles limite la couverture.
- 42 489 sites, 177 422 EVSE, 172 972 codes distincts dont 126 416 retrouvés dans l’IRVE et 46 556 sans correspondance normalisée. La liste EVSE conserve id, evseId, physicalReference et status. Les chargeTariffs sont au site. Aucun pointeur observé vers une grille par prise, groupe de connecteurs ou contrat. Aucune restriction minPower/maxPower renseignée. Cette limite concerne l’archive disponible.

## Côté IRVE

Sur 175 571 identifiants normalisés, 74 487 ont une offre hors revue (calculabilité individuelle non garantie), 26 690 uniquement en revue et 74 394 sans entrée Electra. Ces unités ne comptent pas des prises physiques uniques.

| Parmi les 74 394 sans entrée | Codes |
|---|---:|
| Non observés sous ce code normalisé le 14 | 40 353 |
| Occurrences fournisseur multiples | 1 902 |
| Correspondance unique, plusieurs grilles | 26 613 |
| Correspondance unique, grille complexe seule | 3 762 |
| Correspondance unique, grille simple seule | 1 764 |

Les 32 139 correspondances uniques comprennent 2 592 littérales et 29 547 normalisées. Pour 19 413, au moins une composante positive hors énergie figure au site. Depuis octobre, 5 313 codes apparaissent, 35 changent de localisation référencée, 26 791 restent stables. Une grille unique ne prouve pas son éligibilité.

Autre ventilation des mêmes 74 394, en donnant priorité aux offres compilées en décembre. Parmi elles, 2 769 codes ont déjà été compilés (3 131 offres sans attributionEvidence), 6 368 autres figurent dans le brut mais manquaient dans l’IRVE embarquée, 25 590 sont présents des deux côtés sans offre compilée et 39 667 sont absents du brut par code et de la compilation. Les 1 209 candidats antérieurs ne constituent pas des ajouts acquis. Les cinq liens manuels historiques ne retrouvent plus leur identifiant tarifaire. Aucune absence commerciale certaine déduite.

## Simulateur Pages

Chrome à 1 366 et 390 px, coordonnées préremplies, rayon 1 km, charge 20 → 80 %, appels externes bloqués. Même nombre de totaux strictement positifs aux deux largeurs, sans répétition de code dans les lignes témoins. Un total absent ou non positif n’établit aucune gratuité.

| Site | Electra eMSP | Electroverse |
|---|---:|---:|
| Leroy Merlin Bois-d’Arcy | 0/2 | 0/2 |
| Carrefour Fécamp | 0/8 | 8/8 |
| E.Leclerc Fécamp–Saint-Léonard | 26/26 | 26/26 |

- FRBMPEBMP10486 et FRBMPEBMP10487 sont absents en octobre et de l’IRVE embarquée en décembre. Le 14, chacun retrouve une occurrence au site à 0,32 €/kWh. La capture locale du 19 montre le groupe Lent 22 kW à ce montant, sans lien durable vers ces codes ni confirmation au 20.
- [Huit paires Carrefour](https://github.com/yass3705/tesla-charge-companion-data-lab/blob/8a6af280b971545910bc56a2e8e29b619cfb0549/docs/v9-rebuild/irve-alias-pilot-carrefour-fecamp.md). Seize codes IRVE pour huit lignes affichées. Le 14, deux grilles côté FRALLEGO, sans affectation à chaque EVSE. La capture du 19 distingue quatre CCS 150 kW à 0,49 €/kWh et quatre Type 2 limitées à 7 kW à 0,36 €/kWh (IRVE 22 kW). Le +3 €/h affiché ne précise pas son groupe. Les valeurs PARKING_TIME historiques 27 entre 2 700 et 13 500 s et 3 entre 3 600 et 18 000 s ne prouvent aucune règle actuelle.
- Les 25 références physiques alternatives restent à contrôler. Exiger identité et portée contractuelle datées, frais applicables et non-régression des offres avant modification. Aucun transfert entre canaux.

[Preuve agrégée par réseau et résultats navigateur](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50636932418/artifacts/17370990048), SHA-256 d4b65dbc57e73348f1e7161747b0379209f8931671dbacf7c38ae7278e3fe9dc.

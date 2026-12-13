# TCC · Réévaluation des tarifs du 13 décembre 2026

[Prix témoins des neuf pays et registre des extractions](preuves.md)

[Classeur de diagnostic](TCC-tarifs-20261213.xlsx) · [Relations en attente et grilles recalculées](relations-et-grilles.zip) · [Correction Production](https://github.com/yass3705/tesla-charge-companion-production/pull/162)

Données publiques TCC du 13 décembre 2026, révision 8e83d384329e1b14a925be0aca948e926bdbd0ac.

Moteur Production 3818feb en rejeu local sur les données publiées. Le résultat ne certifie pas la mise en ligne du moteur.

Les 78 identifiants historiques sont dédupliqués. Les 33 changements de station sont exclus des tarifs chargés.

Bilan par ligne tarifaire chargée, avant jointure à la prise et classement. Une ligne peut couvrir plusieurs points.

Les stations sans offre, les sources privées et les offres retenues avant chargement ne sont pas comptées comme des erreurs de calcul.

A, B et C sont des tests synthétiques de 20 kWh en 60 min, de 20 à 70 %, même si la puissance du point diffère.

A commence le 14/12 à 09 h UTC, B le 13/12 à 21 h UTC. Débranchement immédiat dans les deux cas.

C commence le 14/12 à 18 h 30 UTC avec 190 min de stationnement supplémentaire. Montants en devise source, hors abonnement.

Cellule vide si preuve insuffisante, session non calculée ou total incertain. Les colonnes de station restent vides sans lien unique.

Diagnostic conserve chaque code. Bilan ne retient que le premier motif selon l’ordre des lignes, même si plusieurs codes coexistent.

Les 21 tests distincts du 11 octobre utilisent 20 kWh et les durées indiquées. Les contrôles de nuit portent sur le plafond SIGEIF.

Une absence d’alerte dans ces scénarios ne garantit ni la couverture du pays ni la validité de toutes les sessions.

## Cas historiques par type

|Décision|Opérateur|EVSE|Site source|Station actuelle|
|---|---|---|---|---|
|1 · Station à confirmer|Freshmile|FRFR1ENMHX1|Crédit Agricole Friville-Escarbotin|FRFR1P1987847593722281676|
|1 · Station à confirmer|Freshmile|FRFR1ENMHX2|Crédit Agricole Friville-Escarbotin|FRFR1P1987847593722281676|
|1 · Station à confirmer|Freshmile|FRFR1ENMSQ1|Crédit Agricole Crecy-en-Ponthieu|FRFR1P4378597561132655189|
|1 · Station à confirmer|Freshmile|FRFR1ENMSQ2|Crédit Agricole Crecy-en-Ponthieu|FRFR1P4378597561132655189|
|1 · Station à confirmer|Freshmile|FRLE2ELTRZ1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELTRZ2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELTWG1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELTWG2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELVLS1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELVLS2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELWVN1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2ELWVN2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMEDB1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMEDB2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMGSW1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMGSW2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMHGW1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMHGW2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMHNS1|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRLE2EMHNS2|E.Leclerc, La Réserve|FRLE2P8835418751617579401|
|1 · Station à confirmer|Freshmile|FRS80EDUSC1|TE80 - Cayeux-sur-Mer - Rue Thiers|FRS80P5191581809659037644|
|1 · Station à confirmer|Freshmile|FRS80EDUSC2|TE80 - Cayeux-sur-Mer - Rue Thiers|FRS80P5191581809659037644|
|1 · Station à confirmer|Freshmile|FRS80EGMGK1|TE80 - Ault - Rue de la Plaine|FRS80P7825586715516071983|
|1 · Station à confirmer|Freshmile|FRS80EGMGK2|TE80 - Ault - Rue de la Plaine|FRS80P7825586715516071983|
|1 · Station à confirmer|Freshmile|FRS80EGSFC1|TE80 - Fressenneville - Tilleuls|FRS80P1811875366562126767|
|1 · Station à confirmer|Freshmile|FRS80EGSFC2|TE80 - Fressenneville - Tilleuls|FRS80P1811875366562126767|
|1 · Station à confirmer|Freshmile|FRS80EHMDB1|TE80 - Oust-Marest - Rue Adolphe Mihatseck|FRS80P6985950086597715258|
|1 · Station à confirmer|Freshmile|FRS80EHMDB2|TE80 - Oust-Marest - Rue Adolphe Mihatseck|FRS80P6985950086597715258|
|1 · Station à confirmer|Freshmile|FRS80ERLJP1|TE80 - Saint-Quentin-la-Motte-Croix - Rue Pierre Debroutelle|FRS80P8455266504736361464|
|1 · Station à confirmer|Freshmile|FRS80ERLJP2|TE80 - Saint-Quentin-la-Motte-Croix - Rue Pierre Debroutelle|FRS80P8455266504736361464|
|2 · Station et paliers|Freshmile|FRFR1EMGTC1|TotalEnergies, Saint-André|FRFR1P3286258510803398123|
|2 · Station et paliers|Freshmile|FRFR1ENQRV1|TotalEnergies, Bd Sud|FRFR1P5130590061179787406|
|2 · Station et paliers|Freshmile|FRFR1EVFHX1|TotalEnergies, Bd Sud|FRFR1P5130590061179787406|
|3 · Prix absent|Izivia|FROTHEOTHR54111|REPORAMA LES GARENNES - RANG DU FLIERS|FROTHPOTHR54111|
|3 · Prix absent|Izivia|FROTHEOTHR54112|REPORAMA LES GARENNES - RANG DU FLIERS|FROTHPOTHR54112|
|3 · Prix absent|Izivia|FROTHEOTHR54311|LES JARDINS DE LA MER - MERLIMONT|FROTHPOTHR54311|
|3 · Prix absent|Izivia|FROTHEOTHR54312|LES JARDINS DE LA MER - MERLIMONT|FROTHPOTHR54312|
|3 · Prix absent|Izivia|FROTHEOTHR54411|REPORAMA FLIERS - RANG DU FLIERS|FROTHPOTHR54411|
|3 · Prix absent|Izivia|FROTHEOTHR54412|REPORAMA FLIERS - RANG DU FLIERS|FROTHPOTHR54412|
|3 · Prix absent|Izivia|FROTHEOTHR5811|CCI - Oust Marest - Oust-Marest|FROTHPOTHR5811|
|3 · Prix absent|Izivia|FROTHEOTHR5821|CCI - Oust Marest - Oust-Marest|FROTHPOTHR5821|
|3 · Prix absent|Izivia|FROTHEOTHR5831|CCI - Oust Marest - Oust-Marest|FROTHPOTHR5831|
|3 · Prix absent|Izivia|FROTHEOTHR5841|CCI - Oust Marest - Oust-Marest|FROTHPOTHR5841|
|4 · Calcul rétabli|Easy Charge|FRECHECQQWX1|CUCQ - Place Jean Sapin|FRECHPCQQWX|
|4 · Calcul rétabli|Easy Charge|FRECHECQQWX2|CUCQ - Place Jean Sapin|FRECHPCQQWX|
|4 · Calcul rétabli|Freshmile|FRS80EBGGJ1|TE80 - Saint-Quentin-la-Motte - Parking Eglise|FRS80PSTQUENTEGLISE|
|4 · Calcul rétabli|Freshmile|FRS80EBGGJ2|TE80 - Saint-Quentin-la-Motte - Parking Eglise|FRS80PSTQUENTEGLISE|
|4 · Calcul rétabli|Freshmile|FRS80ECETB1|TE80 - Friville-Escarbotin - Mairie|FRS80PWBRCYE|
|4 · Calcul rétabli|Freshmile|FRS80ECETB2|TE80 - Friville-Escarbotin - Mairie|FRS80PWBRCYE|
|4 · Calcul rétabli|Freshmile|FRS80EFAEC1|TE80 - Mers-les-Bains - Canadiens|FRS80PSTFUZJ|
|4 · Calcul rétabli|Freshmile|FRS80EFAEC2|TE80 - Mers-les-Bains - Canadiens|FRS80PSTFUZJ|
|4 · Calcul rétabli|Freshmile|FRS80EFAKL1|TE80 - Friaucourt - Mairie|FRS80PBEEUFP|
|4 · Calcul rétabli|Freshmile|FRS80EFAKL2|TE80 - Friaucourt - Mairie|FRS80PBEEUFP|
|4 · Calcul rétabli|Freshmile|FRS80EFMEU1|TE80 - Saint-Quentin-la-Motte - Long Champ|FRS80PZSEFWZ|
|4 · Calcul rétabli|Freshmile|FRS80EFMEU2|TE80 - Saint-Quentin-la-Motte - Long Champ|FRS80PZSEFWZ|
|4 · Calcul rétabli|Freshmile|FRS80EHAFQ1|TE80 - Fort-Mahon - Paris|FRS80PFORTMAHONPARIS|
|4 · Calcul rétabli|Freshmile|FRS80EHAFQ2|TE80 - Fort-Mahon - Paris|FRS80PFORTMAHONPARIS|
|4 · Calcul rétabli|Freshmile|FRS80EHHCB1|TE80 - Cayeux-sur-Mer - Corderies|FRS80P58C7C56DB5CE3|
|4 · Calcul rétabli|Freshmile|FRS80EHHCB2|TE80 - Cayeux-sur-Mer - Corderies|FRS80P58C7C56DB5CE3|
|4 · Calcul rétabli|Freshmile|FRS80EHMHE1|TE80 - Fort-Mahon - Pierre et Vacances Village|FRS80PSJSVRY|
|4 · Calcul rétabli|Freshmile|FRS80EHMHE2|TE80 - Fort-Mahon - Pierre et Vacances Village|FRS80PSJSVRY|
|4 · Calcul rétabli|Freshmile|FRS80ESNDF1|TE80 - Friville-Escarbotin - Marettes|FRS80PFRIVILLEESCAR|
|4 · Calcul rétabli|Pass pass|FRH01E621080011|BERCK - Esplanade Parmentier|FRH01P62108001|
|4 · Calcul rétabli|Pass pass|FRH01E621080012|BERCK - Esplanade Parmentier|FRH01P62108001|
|4 · Calcul rétabli|Pass pass|FRH01E621080013|BERCK - Esplanade Parmentier|FRH01P62108001|
|4 · Calcul rétabli|Pass pass|FRH01E621080014|BERCK - Esplanade Parmentier|FRH01P62108001|
|4 · Calcul rétabli|Pass pass|FRH01E621080021|BERCK - Place de l'Hôtel de Ville - Sainte Marie|FRH01P62108002|
|4 · Calcul rétabli|Pass pass|FRH01E621080022|BERCK - Place de l'Hôtel de Ville - Sainte Marie|FRH01P62108002|
|4 · Calcul rétabli|Pass pass|FRH01E621080031|BERCK - Place Cassin|FRH01P62108003|
|4 · Calcul rétabli|Pass pass|FRH01E621080032|BERCK - Place Cassin|FRH01P62108003|
|4 · Calcul rétabli|Pass pass|FRH01E621080041|BERCK-SUR-MER - Parking Rue des Vagues|FRH01P62108004|
|4 · Calcul rétabli|Pass pass|FRH01E621080042|BERCK-SUR-MER - Parking Rue des Vagues|FRH01P62108004|
|4 · Calcul rétabli|Pass pass|FRH01E621080051|BERCK-SUR-MER - Place du 18 juin - CINOS|FRH01P62108005|
|4 · Calcul rétabli|Pass pass|FRH01E621080052|BERCK-SUR-MER - Place du 18 juin - CINOS|FRH01P62108005|
|4 · Calcul rétabli|Pass pass|FRH01E622890011|ECUIRES - Chemin Blanc|FRH01P62289001|
|4 · Calcul rétabli|Pass pass|FRH01E622890012|ECUIRES - Chemin Blanc|FRH01P62289001|
|4 · Calcul rétabli|Pass pass|FRH01E6268800111|RANG DU FLIERS - Rue de l’église|FRH01P62688001|
|4 · Calcul rétabli|Pass pass|FRH01E62688001222|RANG DU FLIERS - Rue de l’église|FRH01P62688001|

## Lecture des résultats

L’[ancienne matrice](../electra-78-afterminutes-evidence-matrix-2026-10-11.json) contenait 110 observations pour 78 offres. La source Electra eMSP du 19 octobre à 10 h 55 UTC est celle du registre relu le 13 décembre. Les 35 calculs rétablis ont des composantes TIME et PARKING_TIME concordantes et une énergie positive. Une même minute ne compte qu’une fois. Pour 20 kWh, le scénario A donne 9,20 € chez Freshmile, 7,20 € chez Pass Pass et 7,80 € chez Easy Charge. Les scénarios B et C contrôlent la nuit et la durée prolongée. Les 21 tests de référence SIGEIF et Plug Inn, dont les deux formules Charge Pass, retrouvent les montants attendus hors mensualité.

Les 30 premières lignes attendent un contrôle d’identité IRVE, même lorsque les coordonnées coïncident. Les trois suivantes cumulent changement de station et paliers concurrents sans base énergie publiée. Pour les dix offres IZIVIA via Electra eMSP, un montant fixe nul ne prouve pas une recharge gratuite. Ces exclusions ne s’appliquent pas aux autres canaux de la même prise.

## Diagnostic élargi

Sur 469 262 lignes chargées, 18 224 présentent au moins une alerte sur les trois scénarios. Pour 6 787 d’entre elles, seul le supplément après recharge reste à confirmer. Les 11 437 autres comprennent des absences de données et des questions de validité, ainsi que des calculs impossibles uniquement sur certains créneaux. Le classeur contient les 18 224 lignes, leurs codes et les montants exploitables. Les 78 cas historiques recoupent ce diagnostic et ne s’ajoutent pas à ces volumes.

Parmi les 2 554 lignes classées en frais différés, 1 026 ont plusieurs grilles dont les composantes affichées semblent identiques. Vérifier la portée et les conditions propres à chaque grille avant de les dédupliquer. Pour 831 lignes, la source n’indique aucune composante ENERGY. Pour 545, il faut vérifier les paliers ou les restrictions. Les 152 restantes distinguent le stationnement de l’énergie et nécessitent une confirmation de l’origine du délai.

Le ZIP contient les 26 296 lignes Electra avec grille horaire reconstituée et les deux listes distinctes de jointures IRVE en attente, soit 29 401 lignes Electra et 26 243 Electroverse. Ces deux listes ne comptent ni l’inventaire complet des plateformes ni les seuls tarifs incalculables.

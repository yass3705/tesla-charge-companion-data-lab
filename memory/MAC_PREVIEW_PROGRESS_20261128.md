# TCC V9 — Reprise Mac du 28 novembre 2026

Ce relevé complète le [passage de relais GitHub](GITHUB_HANDOFF_20261128.md). ChatGPT conserve les collectes, cadences, transferts, registres et imports GitHub. Le Mac traite le runtime, la recette locale, l’intégration des entrées déjà signées et la préparation Netlify. Ce fichier séparé évite une écriture concurrente dans le journal des collectes.

## État local validé

- Production `8f186365310b5eb15769483618844bf7d73c3df4` sur `rebuild/v9-20261020`. La CI Production de reconstruction 46161413727 et les tests locaux actifs réussissent. Le paquet local à 33 sources utilise le bundle `0402c18fb416e552ffa79d132852d7712eb8bd8758eb05d2c3cf1ccb55ef03ff` et le manifeste `25c1aff0d89f4e9c859b4738539b0e4c8d6bf4b6ce5b0f385c7e5ec4e024cd65`.
- Amsterdam 100 km à froid sur Firefox passe de 55,585 s à 48,202 s dans la comparaison locale appariée. Les signatures des 64 019 stations, du classement, des montants, de la page et de la carte sont identiques. Ce résultat est conservé comme mesure de charge. La décision du 28 novembre reporte l’optimisation résiduelle après finalisation et retire cette latence des critères bloquants G7/G8.
- Firefox vérifie onze recherches sur neuf pays, 24 parcours tarifaires, Tesla autonome, les contrôles G9 ordinateur/mobile et la projection Electroverse signée. Le candidat préserve les mêmes données, taux et projection que la référence. Le brouillon antérieur est le rollback. La recette de ce nouveau paquet reste locale.

Voir la [preuve Mac dans Production](https://github.com/yass3705/tesla-charge-companion-production/blob/rebuild/v9-20261020/docs/v9-rebuild/evidence/mac-prepreview-20261128.json) et la [procédure d’intégration locale](https://github.com/yass3705/tesla-charge-companion-production/blob/rebuild/v9-20261020/docs/v9-rebuild/MAC_PREVIEW_ACCEPTANCE.md).

## Prochaine reprise

La priorité Mac est l’intégration des données qualifiées et la recette finale, incluant la performance des recherches courantes. Le Mac utilisera le reçu de transfert, le manifeste, le SHA et la décision de périmètre de chaque nouvelle entrée qualifiée par ChatGPT. Il reconstruira uniquement les sources modifiées avec l’outil d’extension et vérifiera de nouveau la compatibilité de la projection Electroverse si le catalogue IRVE change. Les validations navigateur de la prochaine composition précèdent le transfert vers un brouillon Netlify séparé et sa recette distante. G9 reste réservée à l’utilisateur.

## Paris et intégration des reçus suivants

Production `47a2fe11dea88600b8fd428c90f1260a877357c2`, CI de reconstruction 46167748553 réussie. Le Mac a regroupé les requêtes Electroverse sur Paris, démarré le calculateur pendant le chargement spatial et réutilisé les réponses exactes du même moteur pour la même prise, signature et session. La comparaison Firefox à 20 km mesure 23,711 s puis 19,007 s, avec les mêmes 3 746 stations et signatures pour les cinq tris, la carte, les évaluations et la page. Le nouveau paquet local a pour manifeste `bcf66be21850606181e56835af142029fe0d352a2f883a66029ccac3b60b290c` et conserve le bundle à 33 sources. Le test de charge Amsterdam à 100 km reste suspendu.

Qwello Saône-et-Loire 15270094627 et TotalEnergies France 15270882003 ont été reçus après validation GitHub, puis vérifiés sur le Mac. Le premier atteste uniquement le tarif initial publié à 22 kW. Le second distingue station-service, concessions et Charge+ et impose une preuve de portée locale. Les deux ZIP restent dans les preuves d’intégration, hors des offres calculables du snapshot. Les registres, collectes, cadences et diagnostics demeurent attribués à ChatGPT.

Les contrôles restants G3–G8 et les conditions d’admission de nouveaux artefacts sont dans la [procédure Mac](https://github.com/yass3705/tesla-charge-companion-production/blob/rebuild/v9-20261020/docs/v9-rebuild/MAC_PREVIEW_ACCEPTANCE.md). Conserver le brouillon existant comme référence et rollback de la prochaine recette distante.

## 28 novembre — Recette distante du paquet optimisé

Le [nouveau brouillon isolé](https://6b0b0a928b626934e4f9cacf--tcc-v9-preproduction-20261028.netlify.app) sert le snapshot `bcf66be21850606181e56835af142029fe0d352a2f883a66029ccac3b60b290c` et le bundle à 33 sources déjà validé. HTTPS, noindex, 3 243 fragments signés, ressources critiques, journal France et moteur Electroverse ont passé le contrôle. Onze recherches par largeur Firefox couvrent les neuf pays avec classement identique sur ordinateur, à 390 px et en local. Les 24 cas tarifaires et les tests Tesla autonome, des trois canaux, de la carte, de la simulation, des filtres et des fiches par incréments de 20 ont été rejoués sur le brouillon. À froid, Paris 20 km prend 19,341 s sur ordinateur et 18,736 s à 390 px, pour 3 746 stations classées. Le [brouillon de référence](https://6b0ad1b2d87666f9aec31b2a--tcc-v9-preproduction-20261028.netlify.app) est revérifié pour le rollback. Les deux ressources témoins du site public ont la même empreinte.

Production `e41d19b571542da521e080c92559b3ed51e2b091` contient les [preuves distantes, manifestes et mesures](https://github.com/yass3705/tesla-charge-companion-production/blob/e41d19b571542da521e080c92559b3ed51e2b091/docs/v9-rebuild/evidence/g9-paris-netlify-20261128.json). La correction des libellés de dix champs détectée pendant la recette est présente dans ce commit et validée localement sur ordinateur et à 390 px avec `--require-form-labels`. Son paquet distinct `nov28-followup/site-paris-form-labels-v2` porte le snapshot `aaddd881e51e618f7a4ad1ab5cc27f5c5f0d66b11c8ce5b69f9962a1abdec22a`. Les brouillons restent immuables.

La [CI de reconstruction Production 46169793892](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/46169793892) est réussie sur ce commit.

Prochaine opération Mac : conserver ces deux brouillons et intégrer la correction d’accessibilité au prochain paquet candidat. Admettre les prochains apports selon leurs reçus qualifiés sans attendre un nouveau tarif pour la recette visuelle du brouillon existant. Les preuves des renouvellements et des transferts GitHub restent suivies par ChatGPT. La recette utilisateur G9 et la publication publique restent à autoriser séparément.

## 28 novembre — Electric 55 Direct et accessibilité dans le nouveau brouillon

Le [brouillon isolé Electric 55](https://6b0b14279b8a6a39bc6e93b2--tcc-v9-preproduction-20261028.netlify.app) sert le snapshot `f07f4ebccfa4be951c34dc1976bbfc1c4ff5c0a8c2049133201011b0b2fc59ec`. L’artefact 15273375355 du run 46168460992 est lié au [reçu Data Lab](../docs/v9-rebuild/evidence/renewal-20261128/FR_electric55_chain.json). Le Mac a contrôlé ZIP, manifeste, SHA, contenu et ascendance. L’IRVE conserve ses octets et ses identifiants. Les 1 990 offres Direct retenues enrichissent 673 stations IRVE. Trente-sept tarifs structurés manquent de correspondance exacte et un présente deux identifiants source divergents. Les PDC nationaux sans tarif restent affichables. Le paquet reprend les 33 autres sources et la même génération Electroverse.

Le moteur empaqueté passe quinze cas pour les cinq profils TTC. Les parcours Electric 55, les dix libellés, les onze recherches sur neuf pays et les 24 contrôles tarifaires de référence passent en recette distante. Les 83 nouveaux fragments et le journal IRVE sont vérifiés. Les deux brouillons de retour arrière et les empreintes témoins publiques sont contrôlés. Production `870bcc86cfcd31a50e7d314eba6242e050ded864` porte l’intégration et la [CI 46172520314](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/46172520314) réussie. Les [preuves de recette](https://github.com/yass3705/tesla-charge-companion-production/blob/80b67ab9500ac100a4e4487c1895e7aa084f51f7/docs/v9-rebuild/evidence/g9-electric55-netlify-20261128.json) sont versionnées.

Prochaine opération Mac : utiliser ce paquet à 34 sources comme base des prochains ajouts qualifiés et conserver les brouillons immuables pour comparaison. La recette visuelle reste réservée à l’utilisateur. ChatGPT conserve les collectes, transferts, cadences et imports automatisés GitHub.

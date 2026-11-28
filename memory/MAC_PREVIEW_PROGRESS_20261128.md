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

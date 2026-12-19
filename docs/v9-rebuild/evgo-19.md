# EVGO Maroc • écart du 19 décembre 2026

[Audit hors ligne](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50461529659) et [preuve 17298732693](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50461529659/artifacts/17298732693). Le contrôle de Production 50461012084 utilise le run 50447749771, archive 17293660615. SHA-256 du ZIP ee700f8ede53542beefc8de51ce6d7d296e363cc917e9c454fd47ffa22ed74fa. Le rapport de stations du 19 décembre à 05 h 15 UTC a pour empreinte 5f480173de28df7da1a66b8178ba6762862e5ec7a9de91be42160f8e121a5ae9.

La base publique c08dc46 du 18 décembre (fichier EVGO e2d362cc6c5456f55a2e9615bc89e0f3f0002c995f73f1316efcfb5c8a5550f3) contient 17 stations et 43 EVSE. Les identifiants restent uniques dans la nouvelle archive et les 43 associations EVSE → station sont conservées. Cela ne garantit pas que tous les autres attributs soient inchangés.

Le seul ajout de station est Marjane Bouregreg, locationId 22, 34.0190337, -6.8166781, Africa/Casablanca. EVSE 66 (identifiant 48) et 67 (49), tous deux AC disponibles au relevé. Le tarif référencé est 2, isFree vaut false, priceMAD et maxPower sont nuls au sens JSON. Aucun prix ni puissance déduit. L’état n’est pas une mesure en temps réel.

Ne pas modifier le contrôle 17/43 pour masquer cet écart. Pour une future évolution Maroc, vérifier séparément la grille applicable, les caractéristiques des connecteurs et les régressions sur les 43 EVSE avant toute admission. Aucune intégration dans le candidat transfrontalier.

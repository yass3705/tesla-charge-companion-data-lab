# Collecte fournisseur avant l’IRVE, qualification du 5 décembre 2026

Sur le renouvellement Electroverse `47475575155`, 168 693 emplacements de la carte, dont 21 805 ont un détail conservé dans le cache correspondant, 146 888 sans détail dans ce cache. Un emplacement de carte sans détail n'est pas nécessairement une offre en itinérance. 1 013 emplacements du cache ne figurent pas dans le balayage du jour : aucun effacement automatique.

La collecte quotidienne legacy sélectionne les nouveaux identifiants déjà rapprochés, les trous du cache mappé et les reprises mappées ; le rafraîchissement « full » parcourt tous les emplacements du mapping, pas tous les emplacements de l'inventaire. La correction introduit un inventaire de points d'origine par tuile, avec latitude/longitude seulement lorsque la géométrie est exploitable et motif de géométrie ambiguë en compteur. Elle sépare un journal source de prises avec pagination et reprise, indépendant de l'IRVE. Le pilote reste limité à une lecture de détail par collecte quotidienne, sans augmenter la concurrence ; en cas de limitation, aucune nouvelle requête avant la fin donnée par le fournisseur. Les détails incomplets, erreurs et absences ne remplacent pas le dernier état valide. Le cache des tarifs, l’admission IRVE et le moteur ne lisent pas le nouveau journal. Le mode historique « full » est décrit comme rafraîchissement du périmètre mappé, sans promesse de couverture totale.

Vérification réelle [47556393509](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47556393509) : réponse tuile et une requête détail, deux prises Type 2 de 22 kW d'ALDI 2937266 trouvées et retenues avant jointure. Aucun tarif promu. Archive de preuve 15948047015 SHA-256 `b16c2c0ebe12cf0dcc8ded5121d4b427194c4af3f0546e2120bf6810e5069f5e`. À surveiller ensuite : taux de positions vérifiables, pages complètes, données incomplètes, file d’attente, limites, comparaison avec le dernier état valide. Augmenter la collecte et enrichir les identités indépendantes seulement après mesures.

## Autres chemins actifs examinés

| Route | Point de départ réel | Conclusion |
|---|---|---|
| Electroverse FR | Tuiles fournisseur, détails limités par la table de rapprochement | Le préfiltre prouvé perd des détails même quand l’inventaire contient le site. Corrigé par une voie fournisseur en amont. |
| Electra FR | Pagination de la liste de l'opérateur, puis rapprochement et archive source séparée | Pas le même filtre préalable. Contrôle du nombre de pages et de l’archive source distincte. |
| REVE ES | Pages des deux endpoints indépendants | Pas de filtre IRVE ; une collecte incomplète garde le curseur et ne vaut pas couverture. |
| Zephyre FR / Greenspot FR | Coordonnées de sites déjà déclarés dans l’IRVE, puis recherches fournisseur de proximité | Autre dépendance en amont : les prises nouvelles renvoyées autour d'un site connu peuvent être conservées sans jointure exacte ; un site hors zone des points de départ n'est pas garanti découvert. Ne pas déclarer un inventaire fournisseur exhaustif sans méthode indépendante validée. |
| Freshmile direct | Export IRVE déposé par l'opérateur, filtré par périmètre régional explicite | Inventaire publié IRVE, pas une extraction exhaustive de l'application ; distinguer la couverture déclarée de la couverture fournisseur. |
| Ze-Watt | Ressources statique, dynamique et entreprise publiées par l’opérateur | Pas le même préfiltre de rapprochement national. |

Cette revue du code planifié et des familles comparables n'établit pas l'exhaustivité de tous les opérateurs ni de leurs applications. Les différences de point de départ ne doivent pas être masquées par un succès GitHub. Garder les autres méthodes, permis, cadences et site public inchangés. Pour Zephyre/Greenspot, rechercher une liste fournisseur autorisée indépendante avant d’élargir le périmètre, pas un balayage aveugle.

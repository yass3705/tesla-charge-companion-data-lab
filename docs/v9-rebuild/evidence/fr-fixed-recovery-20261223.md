# Relance ciblée du 23 décembre — tarifs fixes France

Le run [51332321825](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51332321825) a échoué avant appel fournisseur pour les trois jobs fixes FR. La correction pérenne des pins (#459) est fusionnée. L'échéance hebdomadaire normale est le 30 décembre ; cette relance manuelle unique évite de perdre une semaine.

[Validation hors ligne #51350989448](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51350989448) : 27 tests, contrôle public, historique réel du run bloqué et absence d'un run planifié fixe plus récent, archives exactes des trois parents restaurées. Aucun appel fournisseur. Code épinglé `6fcd8f0e1f9cbb27838224c36864ad0841ba2c72`.

Le workflow `fr-fixed-recovery-20261223.yml` n'admet que le lancement manuel main, première tentative, avec le seul identifiant du run bloqué. Matrice de trois sources FR, séquentielle, même verrou que la planification hebdomadaire, aucune relance automatique, pas de changement de quota ni de méthode fournisseur. Avant chaque acquisition, vérifie les jobs échoués exacts, l'absence de collection réussie, de relance concurrente ou antérieure, et d'un run planifié fixe plus récent. La sortie et le reçu conservent le format de la source initiale, sans publication. Une intégration ou une reprise future doit vérifier ces nouveaux reçus; l'archive précédente est conservée si une collecte échoue.


# REVE : isoler le réveil de l'exécution
Le 9 décembre, le contrôleur a lancé une collecte utile puis n'a reçu
aucun nouveau réveil après l'ouverture du quota. Le cron et le réveil
par le démarrage d'un autre workflow partagent la dépendance au planning
GitHub. Désactiver/réactiver le workflow ne supprime pas cette dépendance.

## Qualification isolée
Une horloge externe peut avancer uniquement un marqueur sur une branche
de qualification. Ce push déclenche une observation en lecture seule,
sans cron, sans appel fournisseur, sans accès d'écriture Actions, sans
secret et sans changement de main. Le contrôleur vérifié est épinglé à
un commit précis. Le journal donne la décision d'éligibilité et le reçu
qui l'a motivée, jamais les données brutes.

## Activation à qualifier séparément
- Préférer un unique émetteur de pulsations. Utiliser le même verrou que
  le contrôleur actif et la vérification d'éligibilité du collecteur.
- À l'ouverture du quota, relire la génération, vérifier la file, puis
  effectuer au plus un dispatch REVE sur main. Ne pas retenter un envoi
  ambigu, ni démarrer pendant un Retry-After.
- Horodater éligibilité, réception du réveil, dispatch accepté et progrès
  validé. Viser vingt avancées en vingt-quatre heures, pas vingt runs.
- Qualifier séparément le redémarrage du cycle complet en préservant le
  dernier jeu complet. Aucune publication vers Production.
- Réversibilité : arrêter l'émetteur externe. Ne rien désactiver dans
  les collectes mutualisées ni supprimer leurs historiques.

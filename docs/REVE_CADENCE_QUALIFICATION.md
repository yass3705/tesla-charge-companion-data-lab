# Qualification de la cadence REVE

Le collecteur conserve l'identifiant de workflow 425938005. Ne pas supprimer son historique :
le lecteur actuel y recherche les générations et les vérifie par empreinte et provenance.

Cette qualification ne déclenche aucun appel à REVE, n'écrit aucune donnée collectée et ne publie rien.
Elle vérifie l'artefact du dernier run REVE, l'état du quota, le délai fournisseur et les exécutions déjà en cours.
Le push sur la branche de qualification prouve l'accès depuis un runner GitHub, pas la fiabilité du cron.
Sur la branche par défaut, le cron observateur permettrait de mesurer les créneaux reçus; le calendrier natif actuel reste inchangé pendant la mesure.

## Critères pour la bascule

1. Vérifier les créneaux effectivement reçus et enregistrer séparément les décisions actif, attente quota, échec et éligible.
2. Ajouter le lancement du collecteur existant, un seul à la fois, depuis le contrôleur dédié; vérifier l'identifiant de run accepté et la continuité de la génération. Conserver le déclenchement manuel comme secours.
3. Vérifier sur 24 heures au moins 20 avances réelles de pages plutôt que 20 états GitHub verts; démontrer le rejet des doublons et le respect du quota. En cas de pertes cron persistantes, déplacer l'horloge de secours hors de GitHub, sans changer le collecteur.
4. Le collecteur actuel renvoie déjà-complet sans renouveler. Avant de le qualifier de durable, démontrer un nouveau cycle propre, en conservant la dernière génération complète et sans écraser un résultat à partir de données partielles. Tester la reprise de ce nouveau cycle et le transfert aval.
5. Le retrait du cron REVE d'origine est une modification séparée et réversible; ne pas désactiver le workflow partagé.

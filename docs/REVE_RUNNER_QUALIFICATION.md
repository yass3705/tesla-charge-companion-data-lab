# REVE : raccordement du renouvellement

Le runner candidat conserve l'identifiant 425938005 et le canal de reprise existant tcc-v9-REVE-generation. Le raccordement n'est actif que dans les tests de cette branche. Il ne fait aucun appel au fournisseur et ne publie rien.

Le nouveau bundle tcc-v9-REVE-last-complete accompagne chaque exécution qui connaît déjà une génération complète. La preuve courante contient l'identifiant d'origine et l'empreinte de la dernière génération complète. Au passage suivant, les deux bundles sont contrôlés, y compris ZIP, CRC, provenance et empreintes des fichiers. Si la copie complète attendue est manquante, il faut s'arrêter plutôt que démarrer de zéro ou la remplacer. Le quota et le cooldown de l'ancien cycle sont respectés. Le résultat de la collecte n'est admissible que quand le runner apporte un nouveau candidat complet et vérifié.

Les tests du runner simulent trois environnements GitHub indépendants. D'abord le passage de la base complète à une collecte neuve, puis un réveil anticipé sans requête, puis la reprise jusqu'au nouveau complet. Un test sépare la disparition du dernier complet d'une simple absence de données. Le premier import aval du site doit encore être qualifié séparément.

Avant un raccordement réel : ajouter l'upload dédié du dernier complet à la fin du job REVE, conserver le nom actuel du bundle actif, tester la restauration au-delà des délais de rétention, régler la cadence de renouvellement cible et simuler le chemin complet préparer, dériver, importer, sans publication. Le workflow partagé et le rattrapage actuel restent inchangés.

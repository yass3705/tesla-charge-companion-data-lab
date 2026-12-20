# Contrat privé Electroverse France en recette

Seules les données fictives sont autorisées par ce prototype. Aucune URL distante ni écriture vers un dépôt hébergé. Les archives ZIP de test reproduisent les rôles des preuves et une structure réduite de cycle. Le lecteur opérationnel devra restaurer le ZIP complet avec le validateur natif de cycle, puis comparer le lot JSON reconstruit au lot archivé.

## Transaction

- Entrées vérifiées en amont par le producteur et son job de provenance. Comparer les empreintes de cycle.zip, phase.zip, admission.zip et issuer.zip aux métadonnées GitHub de confiance. Garder leurs octets exacts. Enregistrer aussi receipt.json et lot.json lisibles. Ne jamais écrire de jeton. Ne pas journaliser les données de prise.
- L’index ev-private/1 lie les six SHA-256, la clé du reçu et le parent. Créer un commit, relire tous les objets puis déplacer la référence privée dédiée uniquement si elle pointe toujours sur le parent attendu. Conserver l’historique complet, sans réécriture. Le commit et les empreintes de l’index et du reçu forment la référence à transmettre dans un journal de confiance distinct. Dans le test, ce journal est un fichier local isolé. Le nom de branche seul est insuffisant.
- Reprise par commit exact, même si un autre lot a avancé. Toute pièce manquante, empreinte erronée ou divergence de filiation bloque la reprise. Une réimportation du même reçu à la tête est neutre. En exploitation utiliser aussi le journal des clés déjà consommées pour les relectures anciennes.
- Vérifier le vrai dépôt et sa visibilité privée avant toute écriture future. Lecture indépendante sans Actions à partir du stockage déjà prévu, acteurs autorisés et historique protégé. N’accorder aucun droit supplémentaire par cette recette. Si le lecteur privé manque, arrêter avant écriture.
- Relire les horodatages originaux par prise à l’heure de la décision. Ne pas renouveler les prix en restaurant une sauvegarde. Aucun lot périmé ne modifie le dernier état servi.

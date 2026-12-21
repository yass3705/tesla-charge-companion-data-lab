# Electroverse France — sortie du collecteur historique

Ce brouillon Data Lab conserve le collecteur du run 49132387695 au commit b9a620d2510b77088d507e34518e44027da2397a. Aucun ancien inventaire, lot de détail ni filtre IRVE ne sert de point de départ. Le workflow principal, les appels historiques et les autres sources restent intacts.

## Reproduction isolée

Avec un checkout du commit historique, exécuter `HISTORY_DIR=/chemin/du/checkout node --test tests/ev_fr_after.test.mjs`. La CI lit seulement les scripts, sans client fournisseur actif. Elle appelle les fonctions originales sur 568 tuiles avec un transport synthétique, puis le lecteur dans un processus séparé. Aucun jeu de données n’est envoyé dans Git, les releases, les caches ou les artefacts.

## Contrat pour le raccordement

- Réserver une génération neuve et un seul producteur avant toute requête. Déduire la liste des tuiles de l’export tiles du code épinglé. Le lot zéro contient inventory-v2 et proof. Une tuile ne prouve pas le pays d’une station frontalière, conserver le statut candidat jusqu’à confirmation. Pas de couverture nationale déclarée.
- Conserver le JSON complet produit par collectMixed, sa demande paged/group et les instants UTC avant/après. Les coordonnées et conflits de tuile viennent de l’inventaire. Les pages et détails conservent les références physiques, identifiants, statuts, connecteurs, conditions et frais effectivement retournés. Le chemin paginé ne demande ni adresse ni opérateur. Ne pas interpréter observedAt comme la date de mesure du statut. Ne jamais archiver la configuration de transport, ses en-têtes ou ses identifiants.
- Utiliser append avec le reçu précédent épinglé, puis lire avec un processus indépendant (node scripts/ev_fr_after.mjs répertoire génération fichier-des-tuiles empreinte). Publier la nouvelle empreinte dans le journal de contrôle privé seulement après vérification. Aucune reprise automatique si l’écriture ou la requête précédente est indéterminée. Le verrou du répertoire sérialise les écritures locales. Le verrou du collecteur reste indispensable pour les appels.
- plan ne rajoute pas de pause après succès. Fournir les bornes absolues UTC quotaUntil et retryAfterUntil si prescrites. Les attentes historiques sont conservées et le maximum est appliqué, dont quinze minutes sur 429. Pas de relance après 401/403. Les demandes incomplètes restent en attente ou en quarantaine après deux reprises. Une page de connecteurs incomplète ne permet aucune attribution.
- pendingReviews liste les références des lots complets non consommés. Rejouer après incident en fournissant les reçus effectivement appliqués en aval. Il ne transmet aucun prix, ne modifie aucune offre et n’autorise pas de remplacement national. Les lots partiels restent disponibles pour revue et ne sont pas promus automatiquement. L’admission tarifaire par prise, les contrôles de contrat et la conservation des offres historiques restent indépendants.

## Avant exploitation

Le dépôt est public. Les releases le sont aussi et les artefacts Actions ne fournissent ni conservation permanente ni confidentialité vis-à-vis des lecteurs. Le test utilise un dossier privé temporaire, sans prouver la durabilité entre runners. Il faut une destination persistante non publique déjà autorisée pour Data Lab, permettant la création exclusive, la lecture indépendante et la conservation de l’empreinte de tête. Vérifier séparément l’autorisation de collecte historique. Ne pas activer un appel fournisseur ou un relais avant ces deux preuves et la validation de la reprise sur le stockage retenu.

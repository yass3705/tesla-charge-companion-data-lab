# TCC V9 — Passage de relais du 28 novembre 2026 à 15 h 04 UTC

## Responsabilités

| Responsable | Périmètre |
|---|---|
| ChatGPT via GitHub | Les 32 transferts G2 ouverts, les cadences Data Lab et leurs dépendances, les premiers renouvellements réels, les imports exécutables dans GitHub Actions, les PR et vérifications exclusivement GitHub. |
| Codex CLI sur le Mac | Performances, intégration et paquets locaux, Firefox desktop/mobile, preuves et données privées, déploiements Netlify isolés. |
| Utilisateur | Recette visuelle G9 et décision distincte de publication publique. |

Chaque responsable écrit uniquement dans son périmètre. Les interfaces de livraison sont les reçus GitHub avec leurs identifiants et SHA, les manifestes versionnés et la mémoire commune. Une modification qui traverse ces périmètres fait l’objet d’un passage de relais avant écriture. L’observateur local des cadences est arrêté et son état préservé. Le suivi des horaires est désormais du ressort de ChatGPT via GitHub.

## État au transfert

- Data Lab `main` `b6a4652130b68a2e1565aa4ac3bfdb0045d9b386`. Les PR 347, 348 et 349 ajoutent au total quatorze cadences historiques. Le workflow actif est 425938005. Les 1 207 anciens YAML sont archivés à octets identiques. Le pilote 408526766 est désactivé et son ancienne définition reste sur la branche de reconstruction pour les vérifications bornées.
- Data Lab `rebuild/v9-20261020` `69085f211` avant le commit qui publie cette note. Les 135 instances du registre se répartissent en 103 transferts vérifiés et 32 non vérifiés. Le [suivi des instances](../docs/v9-rebuild/evidence/renewal-20261128/instance-tracking.csv) recense les 43 cadences actives, les reçus GitHub et l’état de l’import. Le [suivi des portes](../docs/v9-rebuild/evidence/renewal-20261128/gate-tracking.md) distingue preuves et critères ouverts.
- À l’heure du relais, aucun run Data Lab en cours ou en attente. Le dernier pilote 46157399273 a réussi. Son ZIP AVIA Picoty 15268251271, son manifeste, son extrait et son index ont été téléchargés et vérifiés. Les premiers jobs des PR 347 à 349 restent attendus. GitHub a déjà retardé des démarrages par rapport à l’heure cron.
- Production `rebuild/v9-20261020` `ea48f5c297f049a34b35641d74b1b9d20b93652d`. Amsterdam 100 km mesuré localement à froid à 50,281 s après optimisation, mêmes signatures des 64 019 résultats, montants, carte et pages. Contrôles des cinq modes de classement réussis. Import FX isolé vérifié sur l’artefact 15262654180 avec rejet d’un SHA altéré. Le déclenchement automatique de cet import reste à raccorder.
- Référence de recette et rollback Netlify `6b0ad1b2d87666f9aec31b2a`, bundle `0402c18fb416e552ffa79d132852d7712eb8bd8758eb05d2c3cf1ccb55ef03ff`.

## Première reprise GitHub

1. Contrôler les branches distantes, les runs actifs et les SHA avant toute écriture. Exécuter `scripts/check_v9_neutralized_main.py` et `scripts/validate_v9_g2.py`. La définition du pilote temporaire et les 32 transferts ouverts empêchent G2 PASS.
2. Contrôler le premier job réel DRIVECO à 08 h 53 UTC le 29 novembre et les premiers jobs des [sept cadences de la PR 348](../docs/v9-rebuild/evidence/renewal-20261128/proposed-cadences.json) et des [six cadences de la PR 349](../docs/v9-rebuild/evidence/renewal-20261128/wave-2-cadences.json). Pour DRIVECO, le vérificateur accepte les SHA exacts des trois installations via `--head` et `--additional-head`. Pour les autres, contrôler le champ d’événement `schedule`, le job de la bonne matrice, son ZIP, son manifeste, les fichiers, puis l’import réel. Conserver une preuve séparée pour le premier résultat, même si un essai ultérieur réussit.
3. Traiter les 32 transferts ouverts par famille. Priorité aux entrées réutilisables et aux dépendances épinglées. Ubitricity UK dépend encore de l’accès fournisseur. Ubitricity NL conserve l’exception historique. Connected Kerb a une sortie incomplète malgré un job vert. REVE conserve ses quotas et checkpoints. Une génération partielle reste hors promotion. Les preuves Electroverse France validées restent acquises.
4. Raccorder les imports isolés au renouvellement. L’import IONITY est démontré sur le run 46143979010. FX dispose du reçu et de l’import local vérifiés, avec automatisation à compléter. Maintenir last-good et traces d’échec distinctes, puis transférer à Codex CLI les seuls manifestes et artefacts vérifiés nécessaires au prochain candidat.

## Première reprise Mac

Réaliser le prochain profil Firefox sur le paquet isolé, cibler la préparation ou l’évaluation des offres dont le coût est mesuré, puis comparer les signatures complètes. Intégrer localement les prochaines données avec reçus et SHA, vérifier les neuf pays et les trois canaux, puis préparer une nouvelle préproduction distincte quand les validations le permettent. Les fichiers privés et caches restent hors Git.

L’autorisation porte sur les modifications ciblées de main Data Lab nécessaires aux cadences V9 sûres. Elle exclut la fusion globale de la reconstruction et la publication publique. G9 reste réservée à l’utilisateur.

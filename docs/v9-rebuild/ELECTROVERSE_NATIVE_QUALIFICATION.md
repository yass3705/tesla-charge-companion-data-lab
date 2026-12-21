# Qualification hors ligne du journal natif Electroverse France

Ce chemin est une **recette en lecture seule**. Il ne fait aucun appel au fournisseur, n'utilise aucun secret, n'écrit aucun lot et ne publie aucune offre. Il ne remplace ni le relais d'acquisition ni le publicateur TCC.

## Entrées épinglées

1. Checkout Git propre du journal Data Lab, au commit exact du pilote et non sur une branche mobile. Utiliser uniquement les journaux natifs réels fermés.
2. Checkout Git propre de la branche des données TCC, au commit du pointeur courant. Les parents, manifeste public, lot IRVE accepté et empreintes exactes sont revalidés.
3. Verrou JSON contrôlé par l'opérateur, comprenant génération, commits, pin du journal, profondeur attendue, taille du pilote, révision et manifeste TCC, numéro de run IRVE, et empreinte de la liste de tuiles triée. La liste de tuiles doit venir de la version épinglée du plan fournisseur, pas du journal à qualifier.
4. Registre de propriété **facultatif** : fichier distinct et empreinte approuvée séparément, revue indépendante du CPO et lien exact du reçu, site/borne/prise et PDC IRVE. En son absence, aucun opérateur n'est déduit du nom ou de la proximité. L'adaptateur ne remplace pas un opérateur brut contradictoire. Références historiques de rapprochements et labels seuls n'ont pas valeur de preuve.

Exécution dans les checkouts préparés, sans nouvelle collecte :

    node --test tests/ev_fr_native_qualification.test.mjs
    node scripts/ev_fr_native_qualification.mjs JOURNAL PROD LOCK_JSON EXPECTED_TILES_JSON [REVIEWED_OWNERSHIP_JSON]

Schéma du verrou : generation, sourceCommit, journalCommit, journalPin, productionTip, productionRevision, productionManifest, irveRun, count (inventaire initial compris), pilotSize, expectedTilesSha256, ownershipLedgerSha256 (si fourni), testDuplicateReplay (option booléenne). Aucune empreinte n'est dérivée d'une entrée provenant du lot en cours d'admission.

## Politique et limite

Relecture du journal par l'implémentation native, contrôle chaîne/empreintes et état, rejet du synthétique ou d'un journal incomplet, et comparaison des octets Git au checkout. Correspondance exacte du type de prise d'après [OCPI](https://github.com/ocpi/ocpi/blob/2.3.0/release/core/mod_locations.asciidoc) et [CharIN](https://www.charin.global/faq-section/) ; le périmètre fixe n'est valable que pour le pilote intérieur français, pas la France intégrale. Pas d'extension vers les autres pays, suppression ou allocation de tarifs. L'absence d'une donnée ne crée pas une preuve par défaut.

Le rapport ne contient que des compteurs et empreintes. Une identité confirmée par G5 n'est pas encore un tarif admissible : il faut vérifier le prix et l'ensemble des conditions, les restrictions temporelles, l'abonnement, les frais, le statut et les conflits. Le programme force admittedTariffs=0 et imported/publication=false : aucun reçu de promotion n'est émis. Le prochain composant doit se brancher sur ce contrôle et n'émettre de proposition qu'à partir d'une grille complète, correctement rattachée et fraîche, sans perte d'offres existantes. L'absence actuelle de preuve d'opérateur est un blocage de l'admission, pas une absence de prix bruts.

## Pilote du 21 décembre 2026

Journal Data Lab : 313b109b2b68558766de941fa3c567b33e959670, pin 03b17526d3d6f5f51518d29717ded4f7cc302c84a12e522e65ac3cfad6fa340c, génération fr-live-20261221-01 (113 lots de détail). Source IRVE du run 50764863898, données publiques TCC 2ab279a555714d498f212b06ddc58b15c95f3dd8. Le lot complet n'a pas d'attestation explicite de propriété opérateur apte à produire une offre, même si les prix énergie sont présents.

Recette native locale : 6 tests ciblés réussis. Rejeu réel : 113 lots, 5 520 sites vérifiés, 174 différés, 33 272 connecteurs, 25 735 profils techniques reconnus, 32 774 composants tarifaires présents, 0 propriété prouvée et 0 import. Le rejeu d'un second exemplaire de chaque reçu donne les mêmes décisions. Empreinte de la liste de tuiles triée : aa47ddcf2eac7dfd5f935050f9df54e64801583bae696e23813d7c7c3cc36b06 (plan du commit source b9a620d2510b77088d507e34518e44027da2397a) ; commit pointeur TCC 5aafa7662f030679eb005a9d58b662ed0f0453c7 ; manifeste 20f48a7b787f4461a2c993ac69a66281fff6e97cb35f6b474dab830f354a5319. Aucune modification du site ni de ses données.

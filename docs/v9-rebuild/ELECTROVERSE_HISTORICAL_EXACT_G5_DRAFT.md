# Projet de preuve G5 historique exacte (simulation non publiable)

La voie actuelle de G5 avec équivalence numérique du CPO est **inchangée**. Ce brouillon ajoute un chemin distinct, `historical-exact-verified`, testé uniquement si le mode `draft_rehearsal` et le veto de publication sont explicitement demandés. Il ne crée ni identifiant fournisseur, ni registre de propriété, ni reçu publiable, ni écriture de tarifs ou déclenchement fournisseur. La voie ne peut pas être activée dans le candidat de production par ce changement.

L'entrée est limitée au pilote intérieur français, à des partitions réelles scellées (reçu et SHA du lot) et à l'IRVE effectivement servie (run et reçu approuvés, empreinte du fichier, révision TCC). Les observations IRVE et Electroverse doivent être horodatées et fraîches ; délai maximal conservateur de sept jours ici, sans rejeter une prise simplement parce qu'elle est occupée. La preuve alternative exige simultanément :

- Identifiant fournisseur complet `physicalReference`, normalisation limitée aux séparateurs connus, même code IRVE exact, unicité nationale et fournisseur, aucun alias, aucune affectation arbitraire.
- Station la plus proche réciproque à 15 m maximum, marges de 10 m sur les deux seconds candidats ; proximité des coordonnées fraîches de détail contrôlée séparément.
- Libellé opérateur concordant après normalisation prudente dans le reçu fournisseur et la source IRVE distincte ; tout libellé générique, conflit de code opérateur connu ou propriétaire ambigu arrête la branche. Aucune valeur numérique n'est inventée lorsque le champ manque.
- Type, courant et puissance concordants sur exactement un connecteur ; mêmes kW AC/DC ne prouvent jamais la correspondance. Aucun assemblage de grilles concurrentes ni mélange de canal ou d'abonnement.
- Grille du connecteur fraîche et complète, testée via le compilateur existant et le moteur déployé ; fenêtres, durées et frais échouent de manière fermée lorsque non modélisables. Les prises explicitement non opérationnelles ne sont pas proposées. Un statut inconnu demeure disponible pour revue, mais n'entre pas dans la simulation prioritaire des prises actives. Les données brutes et les offres déjà en ligne sont conservées.

Le navigateur de recette n'intercepte que le pointeur et les fichiers Electroverse dans une fenêtre isolée ; il ne publie pas. Tous les tarifs entrants sont marqués en aperçu, `admitted=false`, `publishable=false`, et retirés lors du contrôle de retour arrière.

Pour décider d'une mise en production, il faut faire approuver cette preuve alternative dans la politique officielle G5 et son périmètre, la faire relire sur les reçus de référence et sur des cas négatifs, puis implémenter et vérifier un publicateur explicitement autorisé qui ne prend que des reçus d'admission légitimes et contrôlés. Le brouillon ne crée pas ce chemin actif. Aucun fichier de production ni comportement de collecte n'est modifié.

    node --test tests/ev_fr_historical_exact_g5_draft.test.mjs
    TCC_HISTORICAL_G5_DRAFT=1 PRICE_QUAL=1 node scripts/ev_fr_pricing_rehearsal.mjs JOURNAL PROD HISTORIC_MAP HISTORIC_SOURCE

Rejeu local des 113 lots : 87 nouveaux PDC + 161 déjà présents sont prêts pour une revue après les contrôles ci-dessus ; 40 nouveaux + 5 déjà présents au statut inconnu demeurent en revue séparée. Le test préserve toutes les 89 991 offres originales et annule les six tuiles d'aperçu à l'octet près. Aucune admission officielle. Les sept contrôles unitaires ciblés ont réussi.

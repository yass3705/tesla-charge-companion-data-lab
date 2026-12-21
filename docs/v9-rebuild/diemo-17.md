# DIEMO — preuve nationale du 21 décembre 2026

DIEMO reste la référence. OFEN OCPI en observation seulement. [Rejeu](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50853034647), [observations](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50853034647/artifacts/17461200111) et [Zurich](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50853182762).

## Traçabilité

Job swiss-shared-projection du planning 02:17 UTC. Les commits du workflow 720dedf65bc8c248899634743c00a9799f024ae1 et 9037c9625b1ba5c78fed7c2a91c5414f2009a412 utilisent le même [collecteur](https://github.com/yass3705/tesla-charge-companion-data-lab/blob/df994ec2e6d31fd6c7b7d5c36ecd7384a31d5e10/scripts/swiss_national_input.py). HTTP 200 exigé, décompression si signature gzip, validation JSON puis écriture des octets décodés sans filtrage national. Projections en aval. L'ancien contrôle accepte la liste vide.

|Décembre UTC|Job|Artefact|Octets décodés|
|---|---|---|---|
|17 08:29|154158548887|17095146676|27699699|
|18 08:19|155001509343|17207827776|16|
|19 07:56|155704819379|17299766639|16|
|20 08:14|156134282739|17355128090|16|
|21 08:57|156652974484|17422231771|16|

Le 16 et le 17 sont identiques. ZIP du 17 vérifié par empreinte 7d4d91bdfa62bb3b8f518730cfe2dc8ae00b83610932ae9d369c395be87300ab, manifeste et run 50010460711. 40 groupes, 20 223 lignes et 19 676 clés.

Une lecture [officielle](https://data.geo.admin.ch/ch.bfe.ladestellen-elektromobilitaet/data/oicp/ch.bfe.ladestellen-elektromobilitaet.json) à 17:02 UTC le 21 donne 200 gzip 36 octets, Last-Modified 18/12 06:19:08 UTC, ETag c0535f11052d637fa59661f98c5f66b9-1, cache public max-age 2, Miss from cloudfront. Après décompression 16 octets, SHA-256 9f3855148fd48aeb30a8809b72a83bb8aae93e87bf91092bc7352358280381c6, identiques aux quatre réponses archivées. Les anciens en-têtes ne sont pas conservés. Impossible de déterminer pourquoi le producteur a exposé cet objet. Contrôle local des entrées vide, tronquée, mal formée et valide. Le garde-fou de cette branche devra être repris dans le collecteur épinglé avant activation. Sur vide, arrêter avant projection et conserver le dernier bon sans nouvelle date.

## Limites du lot

Base 5aafa7662f030679eb005a9d58b662ed0f0453c7, révision servie 2ab279a555714d498f212b06ddc58b15c95f3dd8. Parseur Production 155db22065f52eef36ac221125438dbd1069122a. Sur 13 314 observations uniques à emplacement stable, 11 258 retenues après vérification d'accès, puissance et type, 1 978 réservées pour accès, 47 puissance et 31 type. Aucune valeur de disponibilité confirmée. 1 780 clés uniquement TCC et 1 054 uniquement candidat selon la normalisation du compilateur, aucune reliaison implicite.

identity.json SHA-256 efdfc17752684b16243689f9c828596ff4c89dac09aa3a4265f78f77a9dfe334. Index de preuve uniquement, relu deux fois et retiré en mémoire pour vérifier le retour arrière. Aucune mutation du manifeste ou des tuiles. Ne pas installer le remplacement complet, qui écarterait 3 107 offres pour identité absente ou ambiguë et 482 pour changement technique ou de site. Conserver 17 111 offres Direct et 2 714 abonnements. Aucune date tarifaire réécrite. La recette Pages de Zurich à 5 km, 20–80 %, a rendu 160 stations et 20 cartes à chaque largeur sur la révision de référence. Routage extérieur désactivé. Le site ne consomme pas encore cet index.

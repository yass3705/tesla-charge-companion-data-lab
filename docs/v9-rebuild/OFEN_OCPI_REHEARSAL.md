# Suisse — recette OCPI du 21 décembre 2026

Source : [OFEN / je recharge mon auto](https://www.bfe.admin.ch/fr/je-recharge-mon-auto-api), [documentation](https://github.com/SFOE/ichtankestrom_Documentation/blob/main/How%20to%20query%20ich%20tanke%20strom.md). Citer l’OFEN. Accord préalable de l’OFEN nécessaire avant toute utilisation commerciale.

[Run 50826827932](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50826827932) à 14 h 51 UTC. Les 5 pages Locations et 4 pages Tariffs ont livré 4 639 et 3 608 objets distincts. Deux lectures unitaires supplémentaires. Tests hors réseau sur pages courtes, manquantes et répétées. Limite publiée de 2 000 requêtes sur cinq minutes par IP. Le workflow ne met rien en ligne et ne programme aucune collecte.

Filtre géographique sur le pays du lieu, et non la nationalité du CPO. 4 633 emplacements suisses dont 788 sans EVSE, 11 915 EVSE dont 371 sans evse_id et 12 386 connecteurs. Hors périmètre : 3 LIE, 2 AUT, 1 DEU. Une association est faite uniquement par country_code, party_id et tariff_id. 7 832 connecteurs à une référence résolue, 1 507 à plusieurs références, 2 502 à références non résolues, 545 sans référence. 968 tarifs distincts utilisés, 234 références introuvables. FR/073/f9585c32-6227-4bcb-be97-d105af99ca6c répond 200 et CH/360/182674 répond 404.

623 connecteurs ont une seule grille CHF explicitement AD_HOC_PAYMENT dont 104 avec restrictions. 423 sur les 623 ont uniquement la composante énergie. Ne pas présumer l’absence de restrictions. 4 716 CHF sans type explicite, 2 486 CHF REGULAR et 7 ad hoc dans d’autres devises restent séparés. Aucun tarif automatiquement classé ou remplacé.

## Fraîcheur et couverture par CPO

Âge de last_updated en jours entiers au contrôle. Un tarif ancien peut toujours être en vigueur. Dernière colonne sur le catalogue du CPO, sans limitation au nombre de connecteurs liés. Le rapport JSON contient les dates extrêmes et tranches par objet.

| CPO | Lieux CH | Prises | Une grille | Référence absente du catalogue | Lieux > 30 j | Tarifs > 30 j |
|---|---:|---:|---:|---:|---:|---:|
| CH/360 | 293 | 933 | 528 | 402 | 286 | 163 |
| CH/505 | 9 | 9 | 9 | 0 | 0 | 0 |
| CH/911 | 57 | 57 | 57 | 0 | 0 | 2 |
| CH/AGR | 6 | 25 | 19 | 1 | 0 | 0 |
| CH/AVI | 213 | 978 | 605 | 0 | 211 | 116 |
| CH/BCK | 1 | 5 | 5 | 0 | 0 | 1 |
| CH/BFE | 0 | 0 | 0 | 0 | 0 | 0 |
| CH/CPI | 18 | 36 | 36 | 0 | 0 | 9 |
| CH/EDH | 8 | 25 | 25 | 0 | 0 | 2 |
| CH/ELC | 32 | 158 | 0 | 0 | 0 | 0 |
| CH/EPO | 595 | 1007 | 0 | 1007 | 19 | 0 |
| CH/EVL | 79 | 176 | 172 | 0 | 1 | 0 |
| CH/EVT | 3 | 8 | 8 | 0 | 0 | 6 |
| CH/EWZ | 63 | 427 | 365 | 62 | 61 | 6 |
| CH/FAS | 19 | 120 | 120 | 0 | 0 | 1 |
| CH/GFS | 259 | 1174 | 827 | 346 | 178 | 102 |
| CH/IOY | 20 | 174 | 0 | 0 | 0 | 2 |
| CH/IWB | 231 | 519 | 519 | 0 | 221 | 66 |
| CH/LDL | 58 | 173 | 173 | 0 | 0 | 2 |
| CH/MIG | 248 | 1173 | 0 | 0 | 0 | 26 |
| CH/PAR | 60 | 221 | 221 | 0 | 0 | 22 |
| CH/PLN | 45 | 219 | 96 | 0 | 0 | 4 |
| CH/POW | 99 | 278 | 248 | 0 | 0 | 0 |
| CH/SHE | 446 | 1573 | 1573 | 0 | 0 | 1 |
| CH/SIN | 833 | 188 | 188 | 0 | 648 | 3 |
| CH/SUI | 857 | 2491 | 1799 | 684 | 827 | 2212 |
| FR/073 | 81 | 239 | 239 | 0 | 78 | 116 |

## Rapprochement

Clés EVSE normalisées uniques des deux côtés, distance de 20 m comme indice uniquement. Les correspondances ne valent pas preuve de portée d’un tarif. La catégorie « seulement » porte sur les clés et non des créations ou retraits certains.

| Base | Communes | Uniques des deux côtés | À 20 m ou moins | Seulement OCPI | Seulement base |
|---|---:|---:|---:|---:|---:|
| DIEMO, 17 décembre, artefact 17095146676 | 9 502 | 9 492 | 7 563 | 1 998 | 10 174 |
| TCC 5aafa7662f030679eb005a9d58b662ed0f0453c7 | 8 979 | 8 972 | 8 156 | 2 521 | 10 845 |

Utiliser OCPI comme référence nationale progressive. Conserver chaque observation antérieure avec sa date tant que la nouvelle identité n’est pas établie. Aucun changement des 17 111 offres directes et 2 714 abonnements du fichier suisse. Aucune offre eMSP dans ce fichier spécifique. Les autres catalogues n’ont pas été modifiés.

## EVGO Maroc, contrôle indépendant

Le [reçu](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/50755368702) du 21 décembre correspond aux 45 prises de 18 stations du fichier servi. Toutes sont AC Type 2 avec référence 2, isFree faux et prix MAD absent. Aucune puissance maximale explicite. 19 indications candidates de 22 kW et 26 sans estimation. Aucun cas DC permettant une comparaison. La capture fournie confirme uniquement Marjane Ain Sebaa n° 1, identifiant 15. Durée 0,50 MAD/min et inactivité 0,50 MAD/min. Aucune franchise visible ni preuve de cumul. La convention TCC d’inactivité immédiate après charge, véhicule encore branché, reste une hypothèse de simulation. L’observation du propriétaire sur plusieurs stations ne comporte pas le détail par prise. Aucun autre montant attribué. [Application Android](https://play.google.com/store/apps/details?id=ma.evgo.cp.app) et [application iOS](https://apps.apple.com/fr/app/evgo/id6742823296).

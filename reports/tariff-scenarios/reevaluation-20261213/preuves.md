# Prix témoins de la version déjà publiée

[Contrôle de GitHub Pages sur les neuf pays](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49049595585) · [Preuves navigateur](https://github.com/yass3705/tesla-charge-companion-production/actions/runs/49049595585/artifacts/16648703727)

Ces exemples proviennent du site avec le moteur de la PR 162 et les données df0f3c1c du 13 décembre 2026. Ils précèdent la publication du moteur de la PR 163. Le contrôle porte sur 45 kWh en Direct, en devise d’origine. Les dates indiquées sont celles des fichiers ou relevés disponibles en 2026.

|Pays|Source|Fournisseur|kW|Calcul|Total|Limite|
|---|---|---|---:|---|---:|---|
|FR|Bump du 01/09, IRVE du 12/12|Bump direct|7.4|QPark - Free - Base Tarif, gratuité explicite sur cette prise|0,00 EUR|Vérifier la validité actuelle de cette grille ancienne.|
|NL|DOT-NL du 12/12|Velian|11|45 × 0,3872|17,42 EUR|Les autres offres peuvent dépendre du créneau.|
|BE|NAP du 06/12|EVECHARGE|7.36|45 × 0,45 × 1,21|24,50 EUR|Distinguer le prix hors taxe.|
|DE|Tesla, mise à jour pays du 10/10|Tesla|250|45 × 0,26|11,70 EUR|Dernière date de la fiche du 22/07.|
|ES|REVE du 13/12|Telpark|22|45 × 0,390033|17,55 EUR|Extraction partielle de 16 246 offres disponibles.|
|IT|Grilles Italie compilées le 30/08|Enel X Way|2.3|45 × 0,58 au tarif de nuit fixé au départ|26,10 EUR|Le tarif de jour est de 0,67 €/kWh.|
|CH|Base du 12/12 et tarifs du 15/10|Saascharge|22|45 × 0,50 + 13,339921 de durée|35,84 CHF|Prix en CHF. La base a été renouvelée depuis la grille.|
|GB|Blink du 12/12|Blink Charging|7.36|45 × 0,60 × 1,20|32,40 GBP|Le tarif source date du 01/07.|
|MA|Tesla, mise à jour pays du 07/10|Tesla|150|13,404015 × 3,50 + 13,381793 × 2,30 + 3,506940 × 1,10|81,55 MAD|Durées estimées selon la courbe. Dernière date de la fiche du 22/07.|

## Identifiants relus sur Pages

|Pays|Station|Offre|
|---|---|---|
|FR|FR:national:FRBMPP649747P|bump-direct-frbmpebmp0640|
|NL|NL:national:NL:VLN:E662CA57-0685-4B8C-AFA6-72F9D8B4B8E6|netherlands-dotnl-national:NL:VLN:E662CA57-0685-4B8C-AFA6-72F9D8B4B8E6:dotnl-0-ac-11_0|
|BE|BE:national:EVECHARGE-91331061|belgium-nap-national:EVECHARGE-91331061:1234886193*1:364236334|
|DE|tesla-berlin-germany-alexanderplatz|tesla-direct:main|
|ES|ES:national:b58ec81b-ef46-4ea4-9098-5dcd4f3f27dc|es:reve:direct:05393a31-68f1-4f7c-bf01-0505019837ad|
|IT|IT:national:65e745d4c4b1cc5d63061c14|it:direct:IT*ENX*E18XP22T5LB4U000353*1|
|CH|CH:national:CH*SCH:P22233398|ch:saascharge:CH-SCH-EQ43Z511607SCH:direct|
|GB|GB:ocpi:BLK:a1b4e173-e798-4040-80fa-a347c29b09bc|uk-blink-pcpr-direct:BLK:a1b4e173-e798-4040-80fa-a347c29b09bc:GBBLKE2078010001:1:cae00c73-0d75-48e3-9a04-d1aead870242|
|MA|tesla-casablanca-morocco|tesla-direct:main|

## Registre de renouvellement associé aux données servies

Une date absente indique que le registre ne documente pas de reçu récent pour la source. Une référence peut néanmoins contenir des prix calculables. Les sources sans tarif peuvent alimenter la localisation ou le statut.

|Pays|Source|État|Horodatage source|Run Data Lab|
|---|---|---|---|---|
|*|tesla-global|Sans reçu récent|—|—|
|FR|france-national|Reçu accepté|2026-12-12T16:56:18.348004Z|[49000544717](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717)|
|FR|france-crosswalk|Sans reçu récent|—|—|
|FR|france-provider-crosswalk|Sans reçu récent|—|—|
|FR|france-irve-dynamic|Sans reçu récent|—|—|
|FR|france-canonical-direct-offers|Sans reçu récent|—|—|
|FR|france-belib-offers|Sans reçu récent|—|—|
|FR|france-e55c-offers|Sans reçu récent|—|—|
|FR|france-etotem-offers|Sans reçu récent|—|—|
|FR|france-qovoltis-offers|Sans reçu récent|—|—|
|FR|france-freshmile-offers|Sans reçu récent|—|—|
|FR|france-bump-offers|Sans reçu récent|—|—|
|FR|france-izivia-offers|Sans reçu récent|—|—|
|FR|france-loadmotion-offers|Sans reçu récent|—|—|
|FR|france-zewatt-offers|Sans reçu récent|—|—|
|FR|france-zephyre-offers|Sans reçu récent|—|—|
|FR|france-emsp-offers|disabled|—|—|
|FR|france-ionity-offers|Sans reçu récent|—|—|
|FR|ionity-direct-france|disabled|—|—|
|FR|atlante-direct-france|Sans reçu récent|—|—|
|FR|powerdot-direct-france|Sans reçu récent|—|—|
|FR|belib-direct-france|disabled|—|—|
|FR|e55c-direct-france|disabled|—|—|
|FR|etotem-direct-france|disabled|—|—|
|NL|netherlands-dotnl|disabled|—|—|
|NL|netherlands-direct-offers|disabled|—|—|
|ES|spain-reve|Sans reçu récent|—|—|
|ES|spain-reve-offers|Partiel|2026-12-13T00:21:32.089509Z|[49045134170](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49045134170)|
|IT|italy-pun|Sans reçu récent|—|—|
|IT|italy-verified-offers|Sans reçu récent|—|—|
|CH|switzerland-national|Reçu accepté|2026-12-12T16:56:09.789618+00:00|[49000544717](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49000544717)|
|CH|switzerland-verified-offers|Dernière version vérifiée|2026-10-15T01:34:02.407184+00:00|—|
|MA|morocco-evgo-native|Reçu accepté|2026-12-12T11:52:38.234925+00:00|[48970917215](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48970917215)|
|MA|morocco-fastvolt-public|Sans reçu récent|—|—|
|MA|morocco-kilowatt-public|Sans reçu récent|—|—|
|MA|morocco-totalenergies-hosts|Sans reçu récent|—|—|
|GB|allego-uk-pcpr-direct|Reçu accepté|2026-12-12T18:26:05.020126+00:00|[49009849453](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49009849453)|
|*|user-stations|Sans reçu récent|—|—|
|MA|morocco-shell-al-jazira|Sans reçu récent|—|—|
|DE|germany-production-snapshot|Sans reçu récent|—|—|
|DE|germany-ionity-isolated-r8|Sans reçu récent|—|—|
|GB|uk-production-open-feeds|Partiel|2026-12-12T17:18:47.508821+00:00|[49002896102](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49002896102)|
|GB|uk-gridserve-pcpr-direct|Reçu accepté|2026-12-12T18:28:29.502515+00:00|[49010092817](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49010092817)|
|GB|uk-ubitricity-pcpr-payg|disabled|—|—|
|GB|uk-connected-kerb-guest-direct|Sans reçu récent|—|—|
|GB|uk-connected-kerb-midhope-guest-verified|Sans reçu récent|—|—|
|GB|uk-eco-movement-pcpr-cpo-direct|disabled|—|—|
|GB|uk-blink-pcpr-direct|Reçu accepté|2026-12-12T18:28:35.076633+00:00|[49010092817](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49010092817)|
|GB|uk-source-ev-pcpr-direct|Reçu accepté|2026-12-12T18:57:45.198346+00:00|[49013093556](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49013093556)|
|FR|france-electra-platform|Sans reçu récent|—|—|
|FR|france-electroverse-r8|Sans reçu récent|—|—|
|FR|france-ionity-r8|Sans reçu récent|—|—|
|IT|italy-atlante-r8|Sans reçu récent|—|—|
|IT|italy-ionity-r8|Sans reçu récent|—|—|
|CH|switzerland-avia-r8|Sans reçu récent|—|—|
|FR|france-izivia-fast-connector-correction|disabled|—|—|
|FR|france-izivia-fast-direct-exact|Dernière version vérifiée|2026-12-05T17:36:00.186184+00:00|—|
|FR|france-electra-direct-exact|Sans reçu récent|—|—|
|FR|france-spie-metropolis-direct-exact|Reçu accepté|2026-12-13T00:43:37.304499Z|[49046793212](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49046793212)|
|NL|netherlands-dotnl-national|Reçu accepté|2026-12-12T18:28:56.799589+00:00|[49010092817](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49010092817)|
|BE|belgium-nap-national|Reçu accepté|2026-12-06T15:43:23.317579+00:00|[47668182461](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/47668182461)|
|FR|france-e55c-exact|Sans reçu récent|—|—|
|BE|energyvision-be-official|Reçu accepté|2026-12-12T21:06:54.806806+00:00|[49026259699](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49026259699)|
|FR|france-driveco-exact-direct|Partiel|2026-12-13T00:39:35.272629Z|[49046793212](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/49046793212)|
|FR|france-labornebleue-live|Reçu accepté|2026-12-12T03:26:35.145739Z|[48925046608](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/48925046608)|

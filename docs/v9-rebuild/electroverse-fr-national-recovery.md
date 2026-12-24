# Electroverse France national — reprise après arrêt transport

Ce contrat rend opérationnelle la reprise étudiée hors ligne dans la PR #476. Il s'applique à la génération
existante `fr-live-national-20261222-01` ; il ne crée ni cycle, ni profil, ni accès nouveau.

## Fait établi et limite

L'événement 666 s'est arrêté sur un statut 0 après 45 002 ms, sans cause conservée. Ce n'est **ni un refus
fournisseur, ni un timeout local démontré** : sa cause reste `undetermined`. Aucun 401, 403, 429, 503 ni
`Retry-After` n'y figure. L'événement 482 contient le même statut 0 isolé, sans suite.

## Diagnostic typé

`ev_fr_profiles/historical.mjs` garde la même requête, le même délai et la même identité. Il ajoute seulement :
`local_deadline` (uniquement si l'erreur est exactement la raison de notre propre signal) ou `network_unverified`,
la phase, et un code réseau issu d'une liste fermée. Aucun message d'erreur n'est conservé. Chaque statut 0 est écrit
dans le champ `transport` de l'événement vérifié, donc dans le journal Git.

## Reprise

1. L'arrêt `provider_transport_budget` reste posé et durable.
2. Après 15 min, puis 1 h, puis 4 h, un événement `recovery` append-only est réservé par CAS. Il est lié au SHA-256 de
   l'événement arrêté et refuse tout statut autre que 200 ou 0, toute pause fournisseur et toute preuve périmée.
3. La seule requête suivante est la sonde : au plus cinq sites, ceux de l'appel en échec.
4. Les lots normaux ne reprennent qu'après une réponse HTTP 200 sans arrêt. 401/403 arrêtent ; 429 et `Retry-After`
   conservent la sonde jusqu'au délai fournisseur.
5. Trois lots propres consécutifs ferment l'incident. Trois reprises sans cela donnent
   `transport_recovery_exhausted` : revue humaine obligatoire.

Un site vérifié n'est jamais remis en file. Une réservation interrompue reste bloquée (`unresolved_reservation`).
Le relais attend au moins deux minutes avant le lancement. Avec environ 143 s de démarrage, l'écart entre deux lots
retrouve la médiane observée avant l'arrêt 666 (266 s).

## Lots mixtes (`mixed-v1`)

Un lot réunit au plus cinq reprises paginées et jusqu'à 200 nouveaux sites, dans la limite inchangée de 60 appels
(cinq reprises : 175 nouveaux sites). Les appels restent en série. Le plan est écrit dans chaque réservation : les
événements antérieurs se rejouent avec leur découpage d'origine. La sonde de reprise garde la priorité.

## Admission et consommateur TCC

`scripts/ev_fr_national_readmission.mjs` rejoue le journal réel jusqu'à un événement vérifié, puis contrôle que
seuls le réducteur et l'adaptateur changent. Le périmètre, le plafond et l'expiration (21/01/2027) sont repris
tels quels. `config/ev-fr-national-tcc-admission-v2.json` conserve l'ancienne autorité dans `epochs` : les événements
0 à 666 restent liés à leur manifeste et à leur révision d'origine, les suivants à la nouvelle.

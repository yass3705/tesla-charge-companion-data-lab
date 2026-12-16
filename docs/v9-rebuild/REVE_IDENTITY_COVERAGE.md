# Audit de couverture REVE par identifiants

Cet audit en lecture seule compare les identifiants d'une génération REVE déjà vérifiée à une liste d'éligibilité datée. Il ne valide pas une publication et n'effectue aucun appel fournisseur. Les compteurs des en-têtes restent des signaux, même s'ils coïncident.

## Contrat de la référence

```json
{
  "schemaVersion": 1,
  "source": "REVE",
  "country": "ES",
  "scopeId": "es-reve-eligibility-v1",
  "capturedAt": "2026-12-16T08:00:00Z",
  "consistency": "point_in_time",
  "expectedIdentities": { "tariff": ["connector-1"], "status": ["id:evse-1"] }
}
```

Utiliser le même périmètre et les mêmes règles d'éligibilité pour chaque référence. Les identifiants de tarifs reproduisent les clés du magasin de tarifs (connector_id). Les statuts reproduisent les clés du magasin de statuts (id: si l'identifiant interne est disponible, sinon evse: avec l'identifiant public). Confirmer cette correspondance sur les sources, ne jamais faire de rapprochement à partir du suffixe ou de la casse. Ne pas prendre tous les connecteurs d'un inventaire statique pour des connecteurs ayant nécessairement un tarif : une éligibilité inconnue ne donne pas une absence prouvée. Un inventaire assemblé sur plusieurs réponses simultanément changeantes doit être étiqueté rolling, et pas point_in_time.

```sh
python3 scripts/reve_identity_coverage.py --reference reference.json \
  --verified-generation chemin-vers-generation-verifiee \
  --comparison reference-plus-recente.json
```

Vérifier préalablement le reçu, le SHA et les quatre fichiers de la sauvegarde. Utiliser une arborescence privée : le programme n'affiche que des agrégats, jamais les identifiants. La seconde référence est facultative. Les différences entre listes signalent des entrées observées dans une seule référence ; elles ne prouvent pas qu'un point a physiquement ouvert ou fermé. Pour déclarer une couverture complète, il faut une référence dont l'éligibilité et la cohérence sont démontrées ainsi qu'une validation indépendante. Pour le renouvellement, envisager les mises à jour date_from avec chevauchement après validation de cette base et contrôler périodiquement la dérive. La production et les planificateurs ne sont pas modifiés par cet audit.

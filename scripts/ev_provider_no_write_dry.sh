#!/usr/bin/env bash
# Read-only qualification against the last sealed worker checkpoint.
set -euo pipefail
umask 077
export GH_REPO=yass3705/tesla-charge-companion-data-lab
head=e667ce1166854c0ac364ee9ee0039a5fcb8eb232
branch=qualify/v9-ev-provider-first-20261206
run=48902412080
archive=16584933158
sha=ed829a0343f26bdd3da352d13a2d7d78567a026aa12d5fb8166a7d1cc569d1c4
seed=15982589327
seedsha=bb40c7cb2638f23467d2f01fd0390a309602a1aa8b3438f2305b7e79d298a121
d="$(mktemp -d)"
trap 'rm -rf -- "$d"' EXIT
test "$(gh api "repos/$GH_REPO/git/ref/heads/$branch" --jq .object.sha)" = "$head"
gh api "repos/$GH_REPO/actions/runs/$run" | jq -e --arg head "$head" --arg branch "$branch" '
  .head_sha==$head and .head_branch==$branch and .workflow_id==442921998 and
  .status=="completed" and .conclusion=="success" and .run_attempt==1' >/dev/null
gh api "repos/$GH_REPO/actions/artifacts/$archive" | jq -e --arg h "$head" --arg b "$branch" --arg s "$sha" --argjson r "$run" '
  .expired == false and .name == "ev-provider-sealed-checkpoint" and .digest == ("sha256:" + $s) and
  .workflow_run.id == $r and .workflow_run.head_sha == $h and .workflow_run.head_branch == $b' >/dev/null
gh api "repos/$GH_REPO/actions/artifacts/$seed" | jq -e --arg s "$seedsha" '
  .expired == false and .workflow_run.id == 47637784518 and .digest == ("sha256:" + $s)' >/dev/null
gh api "repos/$GH_REPO/actions/artifacts/$archive/zip" > "$d/parent.zip"
gh api "repos/$GH_REPO/actions/artifacts/$seed/zip" > "$d/inventory.zip"
curl -fsSL --max-time 25 'https://gisco-services.ec.europa.eu/distribution/v2/countries/distribution/FR-region-01m-4326-2024.geojson' > "$d/france.geojson"
git fetch origin "$head" --depth=1
git archive "$head" config scripts | tar -xf - -C "$d"
args=(--inventory "$d/inventory.zip" --geo "$d/france.geojson" --config "$d/config" --receipt "$d/parent.zip" --artifact-id "$archive" --run-id "$run" --head "$head")
env -u GH_TOKEN python scripts/ev_provider_next_plan.py "${args[@]}" --sha "$sha" --output "$d/164.json"
unzip -p "$d/inventory.zip" inventory-v2.json > "$d/inventory.json"
jq -e '.segmentId=="164" and .paged==[] and .resumeIds==[] and
  ([.chunks[].siteIds[]] | length==200 and (unique|length)==200)' "$d/164.json" >/dev/null
if env -u GH_TOKEN python scripts/ev_provider_next_plan.py "${args[@]}" --sha "$seedsha" --output "$d/rejected.json" > "$d/rejected.log" 2>&1; then
  exit 1
fi
grep -q archive_hash "$d/rejected.log"
test ! -e "$d/rejected.json"
digest="$(sha256sum "$d/164.json" | cut -d' ' -f1)"
mv -- "$d/164.json" "$d/config/ev-provider-plans/164.json"
env -u GH_TOKEN -u ELECTROVERSE_API_KEY EV_PLAN_VALIDATE_ONLY=1 node "$d/scripts/ev_provider_mixed_segment.mjs" "$d/inventory.json" "$d/config/ev-provider-plans/164.json" "$d/config" "$d/no-output.json"
test ! -e "$d/no-output.json"
if [[ -n "${EXPECTED_DIGEST:-}" ]]; then
  [[ "$EXPECTED_DIGEST" =~ ^[0-9a-f]{64}$ && "$digest" == "$EXPECTED_DIGEST" ]]
  printf '%s\n' 'independent_plan_handoff_verified=true'
fi
printf 'digest=%s\n' "$digest" >> "$GITHUB_OUTPUT"

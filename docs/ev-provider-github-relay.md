# Electroverse provider-first GitHub relay

## Candidate, disabled by default

The targeted France provider-first collector keeps its existing concurrency
group, plan validation, pacing, encryption and supplier halt handling. The
alternative explicit dispatch checks the exact new head and plan bytes and
rejects multiple worker runs for that commit before entering the collector.
Rows and quotes remain sealed, and this work does not publish to Production.

The main-branch relay accepts only a successful first attempt at the exact
frontier, with one digest-verified ZIP from that run. It refuses to act on an
incomplete queue read, a simultaneous collector/shared workflow, an ambiguous
receipt, non-200 supplier responses or unchanged progress. The start must be
at least 15 minutes after the parent completed. It appends one plan with at
most 200 previously unattempted interior sites (40 calls max) and updates
the branch without force. A scheduled check backs up the workflow completion
event. An uncertain dispatch is **not retried by the controller** and needs
reconciliation of the exact head and queue. Failures do not reset the last good
archive or resume historical quarantine, and this route does not discharge
paginated cases or prove coverage.

## Activation gate

- First preserve the exact ZIPs for the seed and historical proofs as verifiable
  archives accessible to GitHub Actions after the original Actions expiration.
  A private Library backup is recovery evidence, not an unattended runner input.
  Do not remove historical SHA/lineage checks, publish supplier details, or
  print/add credentials. Both the planner and worker must independently prove
  the new restore route after the original artifact is unavailable.
- The collector workflow filename must be registered on the default branch
  for explicit dispatch. Stage the worker change on the provider lane with
  the next authorized plan, not an unrelated write that would move the
  frontier away from the latest receipt. Verify the default registration and
  exact branch behavior before enabling.
- Keep V9_ELECTROVERSE_RELAY_ENABLED unset until the archive restore and a
  zero-supplier-call qualification of the native relay pass. Validate rollback
  (disable the variable, verify no new plan is admitted), then show two useful
  automatic successors with exact child and parent receipts. REVE and all
  other data workflows remain unchanged.

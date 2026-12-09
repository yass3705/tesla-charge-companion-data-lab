# REVE: rearm on a verified collection, using GitHub's wait timer

The existing cron is a backstop, not the clock for each lot. The handoff explicitly dispatches its next 62-minute environment wait timer
only after observing a verified REVE completion. The final job
then uses the existing REVE collector and dispatch guard. No external scheduler,
PAT, browser session, computer, or person is needed between successful lots.

A successful process exit does not suffice: the exact preceding run must still
be current, have a valid generation artifact, and have made successful provider
requests. The existing dispatch guard rechecks its actual provider quota and
cooldown and refuses ambiguous or concurrent runs. The wait job has no
write permissions and does not occupy a runner during the timer. The final job
uses the existing controller concurrency group, not the wait job.
A short bounded observation window waits for the child receipt. If GitHub cannot establish a clear queue, the same dispatch job rechecks read-only before acting. A non-clear queue never permits a supplier launch. A successor
must link to the exact parent generation and advance page counts; a competing
validated collection can be accepted instead of issuing a duplicate. Missing
proof, supplier delays and transport ambiguity fail closed. Native cron and
manual fallback remain available; they are not counted as evidence of this
handoff. A gap without any Actions execution still cannot be corrected during a
platform outage. Cycle renewal and transient error recovery are separate work.

## Qualification and rollout

1. On the isolated qualification branch, run the push tests and observe the
   actual provider checkpoint without any write permission or supplier calls.
2. On the existing public Data Lab repository, configure a new environment
   `reve-cadence-delay` with exactly a 62-minute wait timer, no reviewers or
   secrets. No Data Lab data is made public by the change; no repository changes
   visibility. Verify the wait timer via the official environment API.
3. Merge only the REVE handoff, leaving repository variable
   `REVE_DURABLE_ENABLED` unset for an inert rollout. Enable it after validation
   of the timer configuration and trigger one safe REVE run by having the owner seed one verified canonical REVE run ID. Confirm the parent → timer → bot dispatch →
   advancing child → next timer chain. Note the real wake/dispatch/pagination
   times and stop if a second run is accepted for the same parent.
4. Only count real advancements, distinguish the source, and keep the previous
   complete generation. Target: at least 20 real advancements in a rolling 24 h
   plus one fresh complete renewal. Do not remove the other controller until
   the durable route is proven. Disable the variable and cancel any pending
   handoff (not the collector) when rolling back.

References:
- https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments
- https://docs.github.com/en/actions/concepts/security/github_token

## Concurrent scheduled quota-check receipt (qualification)
Runs 48408320615 and 48408545788 establish the collision: the native run
made no provider requests, did not change collection state apart from updatedAt,
and briefly caused the arm job to stop. The candidate rechecks an active
queue a bounded number of times. It accepts exactly one completed successful
scheduled child only when the verified reports bind the same generation,
the child made no requests, its plan is empty and its state (including quota,
cooldown, cursors and completeness) is unchanged. The dispatch still checks
all queues and uses the latest eligible checkpoint without shortening any
wait. No new permissions or supplier quota; no-op does not count as progress.
Rollback: keep the current main version; qualification never collects.

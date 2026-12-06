# Provider-first French tariff segment 001 — 6 December 2026

The geography is a diagnostic on supplier observations, not the IRVE-matched
subset. Only 39,669 candidate IDs are interior to the diagnostic France
polygon; 3,825 boundary or conflicting candidates remain in a separate queue.
Sites outside this France diagnostic are not deleted.

Run 47643586095 and artifact 15985461302 confirmed 99 of 100 sites before IRVE,
410 connectors with explicit pricing and one EVSE pagination case. The follow-up
47644086645 and artifact 15984828312 independently confirmed both pages,
15 EVSEs and 15 priced connectors, with no reread of the other 99. Both ZIPs and
encrypted checkpoints were independently verified. Prior successes are
excluded from this segment. The sample's 37.8 sites/min is not evidence that
an all-country refresh can finish in 12 hours.

Segment 001 selects 300 distinct French interior sites from 10 verified
inventory tiles. It uses the same one-worker, up-to-five-site request and 800
ms pause; it preserves pending records, including unattempted work, requires
complete connector and EVSE pagination to accept a record, observes Retry-After,
and caps the run at 60 requests and a 12-minute acquisition window. Only
encrypted details and non-sensitive counters are stored as artifacts. The
workflow remains isolated from schedule, Production, private repository,
and public site changes. Collecting this segment does not qualify the full
France generation, other countries, durability, IRVE match, or G9.

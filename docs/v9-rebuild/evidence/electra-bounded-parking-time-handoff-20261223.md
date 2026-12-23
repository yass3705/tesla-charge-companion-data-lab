# Electra eMSP — bounded PARKING_TIME scope, engineering handoff (2026-12-23)

**Hold** non-pure grids in the scoped source group writer. Do not fetch the provider again or approximate the rate. The native source archive is the existing 2026-12-23 partial checkpoint (Data Lab run 51341324432, artifact 17670985073, gzip SHA-256 b92e3ebf606623bd2d0655ba9354811fe856c92ce1edd81369c5502b449a084b). The checkpoint is deliberately not a replacement dataset.

## Actual example

Exact location 4df6508d-fd82-4352-977d-b63901b9d01e, Allego – Buffalo Grill Chambray-lès-Tours, four CCS 200 kW, tariff 7b4e2ad8-841d-410c-9b56-d7aab7a30187, EUR. Raw grid has:
- ENERGY 0.59 EUR/kWh, no restrictions.
- PARKING_TIME 0 EUR/h with minDuration=0, maxDuration=2700 seconds.
- PARKING_TIME 15 EUR/h with minDuration=2700, maxDuration=20700 seconds.
- PARKING_TIME 0 EUR/h with minDuration=20700, maxDuration absent.

App owner observation matches 0.59 EUR/kWh and 15 EUR/h parking, no timing details displayed. User rule: when *no further details provided* parking starts after charging ends. Here the raw grid does provide duration restrictions, which must not be discarded. Source status for three members OUTOFORDER and one CHARGING at extraction; no status transfer through group inference. Exact source statuses must not be extended to current availability.

## Existing limitation

Data Lab scripts/electra_france_platform_snapshot.mjs compileTariff() converts parking hourly rate to /60, then collapses minDuration to a single threshold; a bounded maxDuration yields afterMinutesComponent=null and loses the upper bound. Production runtime-overrides/assets/v9/pricing-engine.js durationBandRate() selects one rate by whole-session duration and applies it to all parking minutes; it is not incremental. Do not merely serialize the raw field into ocpiDurationBands unless its semantics are proven equivalent.

Official OCPI core tariff spec https://github.com/ocpi/ocpi/blob/2.3.0/release/core/mod_tariffs.asciidoc illustrates duration-dependent tariff elements switching as a session progresses. PARKING_TIME is time connected but not charging. Electra GraphQL field contract itself has not independently established whether these min/max bounds are elapsed session (OCPI-like) or elapsed parking. Establish source basis without guessing or contacting provider without owner authorization. Represent raw bands unmodified in a review receipt; select a runtime interpretation only when documented or verified.

## Scoped Codex acceptance tests

If the verified basis is elapsed SESSION time from connection, for charging duration C and post-charge parking P in minutes, parking cost = 0.25 × intersection length of [C,C+P) and [45,345). For 20 kWh energy, base 11.80 EUR independent of parking.
- C=20,P=10: parking 0.00 (total 11.80).
- C=30,P=30: 15 billable minutes ×0.25=3.75 (15.55); current final-band selection incorrectly 7.50.
- C=50,P=10: 10 billable minutes=2.50 (14.30).
- C=340,P=10: 5 billable minutes=1.25 (13.05); current final-band selection incorrectly zero.
- C=350,P=10: zero (11.80).
- C=0,P=400: at most 300 billable minutes=75.00; zero energy scenario where applicable.
- P=0 always no parking, irrespective of total charging duration.

If independently confirmed PARKING elapsed basis instead, parking cost = 0.25 × intersection length of [0,P) and [45,345), irrespective of C. For C=30,P=30 this is zero; C=50,P=60 yields 3.75; C=340,P=10 zero; P=400 75.00. These are separate basis-specific fixtures, never blend or infer between them.

Verify min inclusive/max exclusive, unit EUR/hour→EUR/min, absence of invented grace/rounding, parking disabled scenario, sessions crossing midnight, charging and departure timeline, zero-duration, boundaries and cap. Preserve the existing generic engine's other OCPI band behavior; narrow new scoped representation or fail closed. Verify browser on PC/mobile, exact station/connector and complete tariff. Existing 104 pure-energy qualified rates remain unchanged. No provider re-fetch, source-wide overwrite, or publication before exact semantics and regression tests pass.

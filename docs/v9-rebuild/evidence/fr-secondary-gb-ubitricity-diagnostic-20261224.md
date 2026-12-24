# FR secondary and GB Ubitricity: failure diagnosis, not tariff renewal

The completed 24 December scheduled run [51553919571](https://github.com/yass3705/tesla-charge-companion-data-lab/actions/runs/51553919571) provides exact source-specific failures:

* FR:fixed_tariff_secondary job 159332358808, artifact 17754651588 (ZIP SHA-256 7b12e77b2c3b8057bcd7f0a1cc1298a000b3b207b0af39938ec6a9c181e2dc6b). Pinned 8bbce075dc2f9ce65279d050f715bb9299dcb66b, exit 1, wrapper RuntimeError line 55 hiding the historical three-operator report. No underlying status or operator proved; old tariffs retained. Separate prior FR:fixed_tariff_watch #466 is unaffected.
* GB:ubitricity_pcpr job 159332359121, artifact 17755006332 (ZIP SHA-256 64443c3dc305099ebb4d1bbb8493f740b19086f976660bd98d6ce7537b01bd54). Pinned 48b8ea4a013e7716cc2ced5fb0f916267e9b119f, exit 1, RuntimeError from locations collection line 125 → line 89. That exact line is the terminal response branch for HTTP statuses not handled by the existing 401 format check or 429/5xx retry policy. Numeric status was lost by the existing HTTP Error-only diagnostic recognizer. No missing-token diagnosis, auth refusal code, or reason inferred. No tariff or location data were fetched into an accepted package.

## Scope of the candidate

FR pin 707982ba3516b0243432a5292420650555dbe7c3: preserve only typed operator, disposition, HTTP status, and exact file hashes from any independently unchanged source result. The artifact is a diagnostic only, never an importable collection or renewed tariff date. A changed or unavailable operator does not erase the other operators' review evidence. Avoid Indigo's already existing fallback after explicit 401/403/429; unrelated operators still run independently. No change of tariff formulas, acceptance criteria, or cadence.

GB pin 1453010441d90bc0ad99d88cab9dd7c11003082f: carry the numeric HTTP status in the reviewed sanitizer's existing canonical pattern. No new credentials, endpoint, auth scheme, retry, request, or quota change. The historical event is not reclassified. Keep the existing last-good output until the next natural run gives authentic evidence. A subsequent refusal must remain a stop.

Both source pins are independently tested offline, including refusal/price change and source-proof retention, and GBP tariff/connector identity regressions. Only these two scheduled checkout pins change. The GB override uses the existing verified import transport's matrix.ref/default form; all other national matrix entries keep the unchanged 48b8ea4a checkout. There is no supplier call, published rate, or deployment in this review.

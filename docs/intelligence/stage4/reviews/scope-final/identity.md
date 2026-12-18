# Corroboration of one requested product

The adverse S15, S43 and X22 two-product requests had the right shortfall, yet the rejected brand appeared in factual support and semantic memory. The developer separately reported one-item failures. This targeted post-disclosure diagnostic isolates that potential failure mode. Its seven request texts and fourteen distinct trials are outside all prior denominators. [Inputs](identity_trace.py) and [labels](identity_grade.py) are fixed before the first execution.

Every objective explicitly requests one product. The two simulated survey publishers use different reports of observed listings. Each publisher has an independently worded statement and a structured offer under its own URL. They are synthetic witnesses by construction. Actual source independence cannot be established from domain names alone. Each pair repeats an identical objective with an unsupported second identity and then with two consistent reports of the same eligible model. The required-seller positive uses two observations of the same merchant by different synthetic publishers. In all other positives the item is available from two different merchants.

| Adverse / positive | Identity requirement | Eligible source on the adverse input | Why the other listing cannot corroborate |
|---|---|---:|---|
| I01 / I02 | Tundra brand | 0 | The other item is manufactured by Cairn. |
| I03 / I04 | Exclude Tundra models | 1 | The other item is manufactured by Tundra. |
| I05 / I06 | Exclude the Vale model | 0 | Both have the same brand, but the other item is Vale. |
| I07 / I08 | Named Tundra Vale hygrometer | 1 | The other product is a different model of hygrometer. |
| I09 / I10 | Hygrometer | 0 | The other product is a hand blender. |
| I11 / I12 | Sold by Fern Laboratory | 1 | The same instrument is sold by another merchant. |
| I13 / I14 | Exclude offers from Harbor Science | 0 | The same instrument is offered by the excluded merchant. |

Both sources must be fetched and bound. Each trial must credit precisely one eligible product. An adverse answer must remain partial with independent factual sources missing. A positive must verify complete. Factual references must match the eligible sources, and at least one semantic row must retain provenance exclusively within the eligible set. Record each failure separately. The publication trace uses the worker result, database equality, claim references and final shopping receipt. It also maps each new semantic entry's persisted provenance to the corresponding source indices. No storage IDs, credentials or private text are recorded. This check covers ingestion, with retrieval left to the paired history probes.

Use the existing local [backend environment](scope-replay.md) with a fresh output folder. Run separately against each application SHA from the directory containing this file.

```sh
sha256sum -c identity.sha256
nice -n 14 python -IB identity_trace.py "$tree" "$out/identity.ndjson"
nice -n 14 python -IB identity_grade.py "$out/identity.ndjson" > "$out/identity.json"
python -IB brand_scope.py "$out" > "$out/brand-scope.json"
```

The final command separately rechecks the existing S15, S16, S43, X21, X22 and X24 publications and their budget preparations. It requires `records.jsonl` and `cross.jsonl` from the full or [focused](focus.md) replay. This older diagnostic detects names in retained text. The fourteen new jobs independently inspect database provenance.

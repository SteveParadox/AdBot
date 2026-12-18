# Restoration correction recheck

**Resolved at `fba31abb2923ed4814579798e5d83ead1840af30`.** The omission in [the initial v8 review](../README.md) no longer occurs. The only runtime change since `bbfb300b3630bf43d1ffb3d67440761922a274d0` is in `backend/app/agent/directory.py`. The backend tree for the correction is `5974df298326645f65c5c8df81b8837c18440b30`.

The constructor records the current review policy after checking the restored state. When the old policy marker is missing or different, previously unknown observed rows get a fresh deterministic assessment. Rows with a conflict or no observation ID stay unresolved. The record size is recalculated after reclassification. A later identical observation agrees with the updated judgment. Future changes to deterministic judgment behavior need a corresponding review policy revision.

| Source checkpoint | Recovery | Prior result | Corrected result |
| --- | --- | ---: | ---: |
| v6 | [Local inference disabled](upgrade.json) | 2/3 | 3/3 |
| v6 | [Installed with the identical page read again](reobserve.json) | 2/3 | 3/3 |
| v8 before correction | [Same review policy, page read again](conflicts.json) | 3/3 | 3/3 |

The same three cases recur across the rows. Case 12 now retains Pico and Vale and receives a complete, publishable directory answer. Cases 03 and 11 withhold Pico, preserve Vale and remain partial. The older v6 false success fails the current publication check. Prior generation charges stay at two in both collection paths. No additional calls or model pairs were consumed. The pre-fix v8 checkpoint has the same `membership-v8` and `paired-v19` keys, so previously valid structured partials remain reusable. Each of the two fresh conflict controls correctly preserved only Vale. A real conflict recorded before upgrade survived restoration, and changing the same row from case 12 to case 11 after upgrade produced a conflict.

The unchanged v6-to-v8 [driver](../upgrade.py) reads the original serialized fixtures. The [additional control](conflicts.py) uses that driver's restoration function with equal policy versions after checking the stored versions. The two v8 builds have different backend trees, so full tree equality would incorrectly imply a policy change. This is a test-driver distinction. No production code was modified by the review.

## Reproduction

The raw inputs came from the prior review's `--prepare` invocations. Their SHA-256 values were `f17227d695150c102e764657eebaea6f1aca844de7e89c2dc9e145413d9f1cc7` for v6 and `f8149fc045e8c6712322a4a88a84a542024177be6cb79a0a845360a706c39b2e` for v8. Regeneration introduces new observation timestamps. No browser or live site was run for this recheck. Use the [parent review environment and fixture preparation](../README.md). Set `D` to the parent review directory, `OUT` to the generated fixtures directory, `BEFORE` to the backend of `bbfb300`, and `FIX` to the backend of `fba31ab`.

```sh
set -o pipefail
R="$D/restoration"
nice -n 9 python -IB "$D/upgrade.py" "$FIX" < "$OUT/old-state.json" > "$OUT/fixed.json"
nice -n 9 python -IB "$D/upgrade.py" "$FIX" --installed --repeat-page < "$OUT/old-state.json" > "$OUT/fixed-reobserve.json"
nice -n 9 python -IB "$R/conflicts.py" "$BEFORE" --prepare-conflict < "$OUT/new-state.json" |
  nice -n 9 python -IB "$R/conflicts.py" "$FIX" > "$OUT/conflicts.json"
cd "$FIX"
nice -n 9 python -B -m pytest -p no:cacheprovider -q --tb=short --disable-warnings \
  tests/test_directory_strategy.py::test_legacy_or_wrong_scope_checkpoint_cannot_reuse_coverage_or_refund_calls \
  tests/test_directory_strategy.py::test_semantic_checkpoint_requires_review_bound_to_record_and_source \
  tests/test_directory_strategy.py::test_restored_abstention_rechecks_unchanged_observation_after_policy_upgrade \
  tests/test_directory_strategy.py::test_changed_review_contract_invalidates_votes_without_losing_work_or_refunding_calls \
  tests/test_directory_accounting.py::test_conflict_and_replacement_remeasure_each_value_without_refunding_its_key
```

All five focused regressions passed with three warnings in 1.30 seconds. All three replay commands returned zero. No material remaining issue was found in this specific fix. The wider engineering gates and unseen-category measurements were outside this recheck.

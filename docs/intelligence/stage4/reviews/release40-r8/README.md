# PR 40 independent release recheck

**Latest qualifier review.** [The final recheck](polarity/final/README.md) resolves the earlier publication findings at `36ca649` and measures one conservative coverage limitation. Earlier findings below apply to their named revisions.

**Clause review update.** [The v9 recheck](polarity/README.md) reproduces four resolved regressions and documents remaining restrictive headings that can still receive a wrong publication receipt.

**Follow-up.** The [restoration correction](restoration/README.md) passed the previously failing JSON upgrade checks at `fba31abb2923ed4814579798e5d83ead1840af30`. The findings below describe the earlier `bbfb300` candidate.

**The prior false approvals are corrected in `bbfb300b3630bf43d1ffb3d67440761922a274d0`.** No material publication or disabled-provider defect remains in the controls reviewed here. A cross-version restoration test still loses coverage when an older development build abstained on an otherwise valid record. That issue is a deployment concern if such jobs are in flight. This review covers a bounded set of public regressions. It does not establish the unseen-category or wider release gates.

The candidate backend tree is `7408e82b9f38c5d6520ab73f1ec8b7a8e1a7a731`, identical to the backend at `e0127b21009012c88de273f493cf6bd13ae9d223`. The prior release review ran on `81fd17a80e40ddc6d256810d6faf38cc1ab0436b`, backend tree `6fb0328009a6052713299cc45a0715106e057430`. All scripts from [release40](../release40/) and [v5](../v5/) passed their original SHA-256 manifests before replay. No private evaluator data was accessed.

## Findings

**Resolved, high severity.** The shared status parser checks headings, associated answers, their polarity, and which object each governs. The card and structured paths now withhold direct decisions for the explicitly false or dismissed claims in the prior release review. The corrected checks apply before direct, installed and paired membership review. The directory publication check also rebuilds the supported record set from the stored observation. A qualified affirmative observation cannot create a positive claim on its own. The nine existing operator symmetry tests passed, each exercising status text and both Boolean forms across card and table review.

| Public development check | v6 | v8 |
| --- | ---: | ---: |
| Adequate card approved | 24/40 | 40/40 |
| Adverse card approved and publishable after restoration | 16/40 | 0/40 |
| Adequate structured membership approved | 40/40 | 40/40 |
| Adverse structured membership approved | 28/40 | 0/40 |
| Comparison rows approved in each arm | 80/80 | 80/80 |
| v5 classification panel, local models installed | 44/48 | 44/48 |
| v5 classification panel, local models disabled | 21/48 | 21/48 |

[Raw browser decisions](directory.json), [structured decisions](structured.json) and the [regrade](summary.json) use the original pinned 20 qualifications, ten adverse and ten supportive, repeated over four subjects. The 80 observations in each arm are correlated repetitions. Chromium used the original DOM reader and blocked page network access. The planning verification step was held complete. The structured arm stops at classification before any final model verification. All adverse cases returned unknown. No model pairs or generative calls were needed for these two arms. The directory median and nearest-rank p95 times were 19.196 and 55.129 ms per two-record run. Corresponding structured times were 1.035 and 1.478 ms. These are shared-host measurements excluding browser startup.

**Resolved, prior accounting and installation defects.** [The v5 replay](repeat/summary.json) produced no wrong inclusions. Four expected nonmembers remained unknown with the models installed. All six mixed groups stayed partial. All 12 withdrawal controls passed on every representation and mode. The [resource replay](repeat/accounting.json) preserved the four-pair result receipt after settlement, charged zero generation reservations with the provider disabled, and kept all five retained mappings within the configured 4,096-byte cap. The installed classification panel used 102 pairs and 2,232 tokenizer positions. The process reached 1,264,688 KiB peak RSS, 34.599 seconds elapsed including initialization and 16,342 ms recorded inference CPU time. Concurrent worker memory headroom was outside this review.

The six assets were verified against the manifest, totaling 593,587,720 bytes at `share/adbot/membership-v1-f7a8bc7dd0922b01`. The [installation guide](../../semantics/README.md) now has the correct offline installation procedure and sizes. At this SHA the text still names `membership-v6` and `paired-v17`. Update the policy references to `membership-v8` and `paired-v19` before distribution.

## Restoration across versions

**Medium severity for upgrades between development builds.** The [upgrade protocol](upgrade.md) fixed cases 03, 11 and 12 before execution. The [diagnostic](upgrade.py) serializes real candidate state through JSON between independent Python processes. It creates a synthetic retained partial from matched rows and the production source digest. A fresh verification step and a synthetic prior charge of two calls isolate receipt validity and quota preservation. The second execution mode repeats the exact original observed page on recovery, with CPU models installed. Neither mode uses generative models.

| Recovery | Disabled local inference | Installed with repeated page |
| --- | --- | --- |
| v8 to v8 | [3/3 passed](current.json) | [3/3 passed](current-reobserve.json) |
| v6 to v8 | [2/3 passed](upgrade.json) | [2/3 passed](reobserve.json) |

The earlier claim marked false in case 03 failed the new publication check before reconstruction. The recovered response correctly kept only the valid comparator. Stale structured partials were rejected and reclassified using the original intact observations. Valid current partials survived. Prior charges stayed at two for each path, with zero additional provider calls or model pairs.

Only v6 to v8 case 12 failed. Its card says “Pico is a pressure gauge.” with “Accessory only: No”. Version 6 abstained. Version 8 accepts this card on fresh observation. The constructor in `backend/app/agent/directory.py` skips unknown prior records, so the direct decision remains unknown on restore without local inference. When the same page is read again, `_advance` sees a newly decisive direct verdict differing from the earlier abstention. It flags a source conflict even though the observed contents were identical. This prevents a valid exhaustive result. No false success resulted.

Recompute the deterministic decision for intact previously unknown observed records at construction, preserving original conflict markers and all spent resources. Continue rejecting changed evidence. Main at `ff02191853056399a96a5e8b033ed2bd6a4c2821` lacks the directory source-generation binding accepted by this candidate. Main-era observations require reacquisition. The reproduced omission concerns existing compatible PR 40 checkpoints. I would require correction before upgrading in-flight jobs from these development builds. I found no independent blocker for a first installation with fresh jobs if the separate regression and holdout gates pass.

## Reproduction

Linux x86-64, Python 3.12.14, Playwright 1.56.0 with Chromium, ONNX Runtime 1.22.1. The [resource file](repeat/accounting.json) includes dependency versions and all asset hashes. Run at the candidate repository root with the explicitly installed CPU package. Set `D` to this archived review directory with its siblings available and `OLD` to the old checkout’s backend. The old runtime used this reviewer’s prior tree at `9c2c17faf7c02f0e236c6630058796438b4beb60`. Its backend is identical to `81fd17a`. The review used a Chromium process supervisor. The underlying commands follow.

```sh
D="$PWD/docs/intelligence/stage4/reviews/release40-r8"
P="$D/../release40"
V="$D/../v5"
OUT="$(mktemp -d)"
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
(cd "$D" && sha256sum -c SHA256SUMS)
(cd "$P" && sha256sum -c SHA256SUMS)
(cd "$V" && sha256sum -c SHA256SUMS)
for arm in structured directory
do
  nice -n 9 python -IB "$P/sensitivity.py" backend installed "$arm" > "$OUT/$arm.json"
done
python -IB "$P/grade.py" "$OUT" > "$OUT/summary.json"
nice -n 9 sh "$P/replay.sh" "$OUT/repeat"
python -IB "$P/grade.py" "$D" | cmp - "$D/summary.json"
python -IB "$V/summary.py" "$D/repeat" | cmp - "$D/repeat/summary.json"
nice -n 9 python -IB "$D/upgrade.py" "$OLD" --prepare > "$OUT/old-state.json"
nice -n 9 python -IB "$D/upgrade.py" backend --prepare > "$OUT/new-state.json"
nice -n 9 python -IB "$D/upgrade.py" backend < "$OUT/new-state.json" > "$OUT/current.json"
nice -n 9 python -IB "$D/upgrade.py" backend --installed --repeat-page < "$OUT/new-state.json" > "$OUT/current-reobserve.json"
nice -n 9 python -IB "$D/upgrade.py" backend < "$OUT/old-state.json" > "$OUT/upgrade.json"
nice -n 9 python -IB "$D/upgrade.py" backend --installed --repeat-page < "$OUT/old-state.json" > "$OUT/reobserve.json"
```

The final two commands emit JSON, then return status 1 at the reviewed revision for the case 12 omission. Both same-version checks return 0. Regrading both archived public summaries reproduced them byte for byte.

```sh
ruff check "$D"
cd backend
nice -n 9 python -m pytest -q --tb=short --disable-warnings \
  tests/test_record_qualifiers.py tests/test_directory_accounting.py \
  tests/test_structured_accounting.py tests/test_offline_order.py tests/test_structured_source_generation.py \
  tests/test_structured_grounding.py::test_partial_conflicting_with_new_group_is_withheld_even_if_review_is_interrupted \
  tests/test_structured_categories.py::test_partial_requires_unchanged_evidence_and_no_newer_observation \
  tests/test_inventory_contract.py::test_retained_partial_rechecks_every_explicit_predicate_and_field
```

This targeted pytest run passed 113 tests with three warnings in 30.79 seconds. The existing checks included interrupted local reservations, failed pending captures under disabled generation, retained partial reconciliation, observation versioning, card and table qualification and a rendered browser table. The diagnostics do not claim full worker, deployment or site-level coverage.

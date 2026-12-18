# Catalog classification regression release v1

**All panels are now public regression data. Every future run on these examples is non-blind and ineligible to establish unseen performance.** The original directory and JSON name `blind` is retained solely to preserve the historical checksums and scores.

## Release decision

The installed classifier at `e708812abf6cf1393eac58b0d316d991ead17bce` **failed** the preregistered generalization threshold of 0.90. Its objective-balanced macro F1 was 0.7010 on the historical primary panel, with a 95% catalog bootstrap interval of 0.6466–0.7476. It scored 0.9425 during development calibration. Only one of 26 unseen semantic objectives reached 0.90, and five fell below 0.60.

The recovery of a particular browser workflow cannot override this result. Keep the original PR open until its own compatibility, generalization and review conditions have been met on fresh evidence.

| Panel | Main | Original PR 40 | Candidate disabled | Candidate installed |
| --- | ---: | ---: | ---: | ---: |
| Development calibration | 0.0375 | 0.0375 | 0.3547 | 0.9425 |
| Known-category companion | 0.0000 | 0.0000 | 0.1582 | 0.6708 |
| Historical primary | 0.0055 | 0.0055 | 0.1652 | 0.7010 |

All values are objective-balanced semantic macro F1. The primary panel covers 390 semantic assessments and 29 separate exact operations. It uses 307 distinct fictional records, 28 objectives and 21 domains. The original main router did not recognize the supplied short query on any of these semantic rows. Its legacy adapter used the registered generic fallback. The original PR recognized all semantic requests. Interpret the legacy scores in light of these interface limitations.

## Why the candidate failed

The installed model bundle increased primary-panel F1 by 0.5358 over the same classifier with the assets disabled. The paired catalog interval for that difference was 0.4902–0.5774. It corrected 158 semantic decisions and introduced 17 regressions. Ten more changed from one wrong answer to another.

- Only 198 of 325 decidable assessments received the correct definite verdict. The candidate abstained on 114, incorrectly accepted seven and incorrectly excluded six.
- Of 65 insufficient or conflicting records, it appropriately abstained on 45. It asserted eight unsupported positives and 12 unsupported negatives.
- The installed classifier matched 30 of 64 paraphrases. It gave correct verdicts under every semantic counter-objective for 16 of 41 records requiring a change between match and nonmatch.
- Every definite decision quoted an exact source field. Fifteen semantic positives were still wrong or unsupported, all returned through the entailment path. A copied fragment does not establish the requested relationship.
- Exact-label and exact-tag accuracy was 29/29. The three primary designated negatives produced no false match, but one was left undecided. In the separate known-category companion the candidate rejected six designated negatives, abstained on three and returned one false match.

Investigation should focus on whether the offering itself meets all conditions in the full request. The current errors include accessories and integrations mistaken for the target product, role and eligibility conditions lost outside the short subject span, broad promotional descriptions treated as affirmative evidence and contradictions resolved without support. An exact category label also overrode a description of a different product in the companion. Two unsupported companion exclusions concern the same internally inconsistent product under alternate objectives. Those two decisions are sensitive to the locked policy for contradictory evidence.

## Reproduce the historical analysis

Read [the comparison tables](COMPARISON.md), [evaluation notes](EVALUATION_NOTES.md), [the locked protocol](PROTOCOL.md), [the known-category companion policy](CONTROL_POLICY.md) and [the original reproduction instructions](REPRODUCTION.md). The trial ledger, raw decisions, observed excerpts, resource measurements and independent grading checks are in [the trial directory](runs/e708812a-v1/). Check `SHA256SUMS` against the published digest before using these files.

```sh
sha256sum --check --quiet SHA256SUMS
python3 -B -m unittest -v test_grade test_runner test_crosscheck test_regression
```

The commands in `EVALUATION_NOTES.md` let a reviewer recompute every historical score from stored answers without running any model. The original batch and continuation scripts preserve the exact events and workspace paths as audit records. They are not entry points for new experiments. The release includes pinned dependencies and asset hashes. It excludes model binaries, downloaded wheels, workspace credentials, deployment files and all unreleased evaluation inputs.

## Run a new non-blind comparison

Build the image and install the optional model assets as described in the reproduction guide. Use the wrapper below, a full revision SHA and a fresh output path outside this release. Select `primary`, `companion` or `calibration`. Choose `installed`, `disabled` or `legacy`. Omit the asset directory for the latter two.

```sh
python3 -B run_regression.py primary "$revision" installed \
  --repo "$repo" --image "$image_id" --asset-dir "$asset_dir" --out "$new_output"
```

The wrapper creates a non-blind status record before invoking the frozen worker. It labels failures as well as successes and marks every reported score ineligible for the unseen gate. Low-level historical scripts retain their original filenames and metadata to preserve the independent protocol lock. A new run on these records remains a regression even if a historical script is called directly.

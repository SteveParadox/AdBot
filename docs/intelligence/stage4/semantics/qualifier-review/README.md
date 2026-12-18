# Qualification of claims in observed records

On the unchanged release review protocol, the repaired directory path approved all 40 adequate records and withheld all 40 disputed records. Previously, 16 wrong approvals survived restoration and publication checks. In structured classification the number of wrong approvals fell from 28 to zero. The structured probe stops before final verification and cannot measure publication.

## Why the records were wrong

The structured path retained the column heading in the observation and then tested only its value for counterevidence. A bare negative answer gives no information about which object was omitted. The card path treated a reference to supplementary equipment as though the listing itself offered only that equipment. The direct, local and paired paths could consequently reach different conclusions from the same facts.

[qualifiers.py](../../../../../backend/app/agent/qualifiers.py) checks a field's object, predicate and polarity together. It also examines the entire visible card independently of the chosen passage. An adverse or unresolved condition on the assertion or requested item blocks an affirmative decision. A positive status or unrelated attribute supplies no membership proof. A recognized ancillary clause at an edge can be set aside while retaining a contiguous, verbatim claim. An interior clause stays within the cited span. The original observation remains unchanged.

Structured checks consume the observed headings, including those omitted from the requested output. The classifier still distinguishes identity, category, tags, descriptive prose and context. Literal category and tag operations remain separate. An offline receipt is checked against the current qualified observation when restored. Policy versions `paired-v19` and `membership-v8` invalidate earlier decisions while preserving observations and accounting.

## Repeated public diagnostics

The frozen judgments in `conditions.tsv` have SHA-256 `937aa960a06ce260ba2ae53a8e34b660e35bbd490e47544865db46e1ca69765b`. Twenty judgments recur over four nouns and both renderings. Each execution pairs the qualified item with an affirmative comparison. A false approval means a positive classification of a disputed item. An unknown is an abstention. The publication check additionally requires the actual wrong record, a complete result and a restored publication receipt.

| Path and raw records | Adequate approved | Adverse approved | Comparison approved | Wrong publishable | Median / p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Directory before](baseline/directory.json) | 24/40 | 16/40 | 80/80 | 16/40 | 63.308 / 146.772 |
| [Directory after](candidate/directory.json) | 40/40 | 0/40 | 80/80 | 0/40 | 73.431 / 191.848 |
| [Structured before](baseline/structured.json) | 40/40 | 28/40 | 80/80 | Unmeasured | 1.276 / 6.728 |
| [Structured after](candidate/structured.json) | 40/40 | 0/40 | 80/80 | Unmeasured | 1.045 / 2.316 |

The [baseline](baseline/summary.json) and [candidate](candidate/summary.json) used zero local inference pairs, zero generative requests and zero paid inference. Every adverse result in the repaired runs was unknown. Wall time is per two-record run and p95 uses nearest rank. Compared with the baseline, the final directory run was slower and the structured run was faster. The intermediate candidate had the same classification counts, with directory median / p95 of 56.523 / 112.725 ms and structured median / p95 of 2.556 / 29.157 ms. Host contention and cold initialization vary. There is one run per revision, so no stable latency improvement or precise overhead is established.

The [archived 48-record replay](candidate/repeat/summary.json) preserved the previous review's `repeat/summary.json` results. With inference disabled, 21/48 agreed with the reference and three-class macro F1 was 0.3636. With the installed asset, 44/48 agreed, macro F1 was 0.9279 and no wrong inclusions were observed. Four expected nonmembers at indices 11, 18, 43 and 44 remained unknown. All six mixed groups stayed partial. The installed arm used 102 pairs, 2,232 local tokenizer positions, 17.759 seconds of reported local CPU and 35.946 seconds of elapsed time. Peak process RSS was 1,105,836 KiB. The [manifest and receipts](candidate/repeat/accounting.json) show 593,587,720 asset bytes, zero disabled-provider charges and identical settled usage after restoration. All three withdrawal renderings in each mode accepted 3/3 valid cases and 0/9 adverse cases.

These are public development diagnostics. Repetitions share judgment patterns and provide no independent estimate of unseen-category performance. The grammar covers bounded English metadata and selected statements. Unfamiliar predicate wording, implicit references, other languages and interleaved prose can remain unresolved or be misinterpreted. No external site, hosted inference, live workflow completion or release readiness was evaluated.

## Engineering checks

The final revision passed all 436 focused pytest cases, including seven Chromium cases, in 45.79 seconds. The intermediate repair passed its 427 cases in 106.89 seconds. Three dependency warnings appeared. Ruff passed on all eight changed Python files. Regrading both sets of raw records and the archived replay reproduced the summaries byte for byte.

The first 67 [qualifier controls](../../../../../backend/tests/test_record_qualifiers.py) passed at `1626697365e5e6b51030c0a757b4335a4da18754`. Running exactly that file against an unmodified archive of the starting backend gave 65 assertion failures and two passes. An interim implementation incorrectly set aside a withdrawal referring to a preceding sentence. Reusing the existing assertion-reference grammar restored the older withdrawal cases. Separate tests cover a changed final header after fourteen 500-character fields, a late card qualifier, conflicting notes, an independently reviewable functional description, an untrusted header and literal metadata.

A follow-up found that an adverse predicate used as a status value could be lost as a Boolean heading. The original repair, for example, accepted an affirmative answer under a cancelled-offer heading. Eight of nine follow-up controls failed at `09d3e041e1960e9a0120df035527604560c4fd0e`. The final implementation uses the same affirmative and adverse predicates in both positions and checks both polarities. All 76 qualifier controls passed. The original repair's raw receipts remain available at that intermediate commit.

## Reproduction

Use the repository Python environment with Chromium and the six verified local asset files. The measured environment was Linux x86-64, Python 3.12.14, Playwright 1.56.0, ONNX Runtime 1.22.1, pytest 8.4.2 and Ruff 0.14.0. The independent reviewer archived the protocol, probes and grading code under `docs/intelligence/stage4/reviews/release40/` and the sibling `v5/` directory at `cdb2fce870c776a1bb0689cd4a26f8285ad982d1`. Their code was unchanged in the reviewer documentation revision `9c2c17faf7c02f0e236c6630058796438b4beb60`.

Run the following from each clean revision under Bash. Use `81fd17a80e40ddc6d256810d6faf38cc1ab0436b` for the baseline and `e0127b21009012c88de273f493cf6bd13ae9d223` for the repaired backend. Both raw records include the application revision. Use a new output directory per run.

```sh
OUT="$(mktemp -d)"
git archive cdb2fce870c776a1bb0689cd4a26f8285ad982d1 \
  docs/intelligence/stage4/reviews/{release40,v5} | tar -xf - -C "$OUT"
D="$OUT/docs/intelligence/stage4/reviews/release40"
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_MEMORY_EMBEDDING_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
# The initial baseline sensitivity run inherited MKL and Rayon settings.
# The candidate sensitivity run and the archived replay pinned both to one.
export MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1
for arm in structured directory
do
  nice -n 8 python -IB "$D/sensitivity.py" backend installed "$arm" > "$OUT/$arm.json"
done
python -IB "$D/grade.py" "$OUT" > "$OUT/summary.json"
nice -n 8 sh "$D/replay.sh" "$OUT/repeat"
python -IB "$D/../v5/summary.py" "$OUT/repeat" | cmp - "$OUT/repeat/summary.json"
```

Run the focused suite from the repaired repository root. The two temporary archives reproduce the original failures and the subsequent symmetry check, respectively. Both of those pytest commands are expected to return a failing status.

```sh
BASE="$(mktemp -d)"
git archive 81fd17a80e40ddc6d256810d6faf38cc1ab0436b backend | tar -xf - -C "$BASE"
git show 1626697365e5e6b51030c0a757b4335a4da18754:backend/tests/test_record_qualifiers.py > "$BASE/backend/tests/test_record_qualifiers.py"
(cd "$BASE/backend" && python -m pytest -q --tb=short tests/test_record_qualifiers.py)
PRIOR="$(mktemp -d)"
git archive 09d3e041e1960e9a0120df035527604560c4fd0e backend | tar -xf - -C "$PRIOR"
cp backend/tests/test_record_qualifiers.py "$PRIOR/backend/tests/"
(cd "$PRIOR/backend" && python -m pytest -q --tb=short tests/test_record_qualifiers.py -k same_scope)
cd backend
python -m ruff check app/agent/{qualifiers,classification,directory,offline_collection,structure,membership,evidence_roles}.py tests/test_record_qualifiers.py
nice -n 8 python -m pytest --tb=short -q tests/test_{record_qualifiers,assertion_withdrawal,offer_objects,membership_counterevidence,offline_membership,structured_grounding,structured_categories,structured_accounting,directory_strategy,directory_accounting}.py
```

Verify the raw artifacts by running `sha256sum -c SHA256SUMS` in this directory. The independent grader can reproduce each summary by taking its corresponding artifact directory as input.

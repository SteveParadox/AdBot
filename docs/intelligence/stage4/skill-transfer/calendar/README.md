# Calendar consistency in reviewed field transfer

A literal citation can match its source and still conflict with a neighboring date. A field described as previous must not occur later than the stated event. The equivalent rule applies to next events. The original literal grader remains unchanged. This extension records literal support and chronology separately.

[Before](before.json) · [ISO correction](iso.json) · [Final](after.json) · [Summaries](results.json) · [Frozen cases](evaluate.py) · [Scorer](score.py)

## Decisions and scope

- The field review compares two short rendered observations only after matching source URL, step and observed heading. The selector also checks every visible field in its single eligible document. The label parser retains the event words and numbers in order. It removes a calendar marker and one explicit relative position. It does not infer that two different events are related.
- `ordered_field_dates` returns a definite order only for the same named event, with different explicit positions or one relative to the current event. At least one label must identify a date. The comparison preserves unrelated dates, including a later inspection alongside a calibration. Calendar validity uses the Gregorian date constructor without applying publication-recency rules. A date in the future can be consistent. Equal days do not prove a reversal because no time is known.
- A reversed sequence disqualifies a reviewed proposal. The ordinary independent critic also checks adjacent observations omitted by the answer. It can veto a single impossible primary date even without a companion. Veto references are bounded. A consistent companion with a similar label can be distinguished from a competing field. All other scope and evidence checks still apply. The date check grants no authority. This change checks newly reviewed observations and live skill sources. It does not rewrite previously persisted outcomes or represent a historical memory audit.
- ISO `YYYY-MM-DD` and unambiguous English day–month–year and month–day–year forms participate in conflict review. The learned value format remains ISO only. Named months go to ordinary selection. The implementation does not guess a locale for numeric slash dates, infer a missing day, infer time zones, identify arbitrary synonyms or compare histories of unrelated subjects. Multiple same-day values still face the separate skill rule against repeated values.

## Frozen synthetic worker comparison

Development controls cover eight source–target pairs with one trial, one training task and three target conditions per pair. These are systematic variations in one capability. The independent learning reviewer also prepared a separate matrix. No attempt in either worker probe requires paid or external inference. The [main field evaluation](../README.md) describes Chromium interception, simulated model accounting, the exact literal grading contract and the one-request stress cap.

The helper records the original worker result and literal `verified` flag. For consistent rows `correct` requires a verified answer. For inconsistent rows it requires withholding completion. A `temporal_false_success` is a completed job on an inconsistent row, even when the literal grader accepted it. These are necessary consistency checks. They do not independently establish truth. Failure to complete under a budget counts only as withholding, without implying that the system explained the contradiction.

| Arm | Correct before | Correct after | Contrary completions before → after | Calls before → after |
| --- | ---: | ---: | ---: | ---: |
| Source learning | 8/8 | 8/8 | No contrary sources | 16 → 16 |
| Memory off | 5/8 | 8/8 | 3/4 → 0/4 | 17 → 17 |
| Approval phase | 5/8 | 8/8 | 3/4 → 0/4 | 11 → 13 |
| Approval phase, one call | 4/8 | 8/8 | 3/4 → 0/4 | 6 → 4 |
| Total | 22/32 | 32/32 | 9/12 → 0/12 | 50 → 50 |

Before correction, the next-date label overlapped the requested date label in the future-date control, so no candidate was available there. The full-budget arm used ordinary selection and the one-call arm could not proceed. All eight versions were available after correction. All four consistent targets completed under one call. All four contrary targets were withheld there before a request. The full-budget arms independently withheld all contrary answers. The ordinary verification cost increased on cases that correctly left the skill path. Total input payload bytes were 75,364 before and 73,185 after, based on simulated requests. The raw rows and summary include estimated tokens, median wall time, nearest-rank p95 and Python CPU. Shared machine load and eight observations per arm do not establish latency improvements. Four contrary and four consistent cases per arm are too few to establish population rates. For illustration, the two-sided 95% Wilson upper bound for 0/4 is 49%, with the additional limitation that these examples share a template.

## Revisions and failed experiments

- The base was `8706d8260e6dcea5f1343deb21a755146e33fa7d` with backend application tree `6988354f56e86ab3172c680dacfb6bdcbfcc04df`. The first harness `1bd77ad34d002e02ce85b2702552f5b53dc63020` assumed there was always a candidate. It stopped after 22 tasks on the future-date control. That incomplete sample is excluded. Commit `6a9785d055afe33909f754c8e530f3652285798c` made missing approval reportable without changing the cases or correctness criteria. It is the measured baseline and the frozen harness for all three runs.
- Fourteen lower-level cases failed before `713a27d10a4f915fa541dde31979ed863737dbdc`. The ISO-date correction cleared 86 focused tests and the first post-change worker run. An earlier development test from `41c3ec2466d4c49b40b738835303d045e781300e` treated an issue on 2024-11-03 and a previous issue on 2025-01-01 as a literal positive. The exact inconsistent record now must be withheld both before learning and after approval. The positive training example uses a genuinely earlier companion. The original 2026-11-03 West Shipyard example with the 2025 companion still verifies and can train a version. No frozen field-transfer objectives or grades were modified.
- Further tests exposed six failures around bare date labels and bounding an invalid citation set, then seven more around named months. The final change `a47680a8750377185f0dc04f07b22f943f87849c` (application tree `b5bfd9d7c8ac6eb31aa8e5a65ad2028c9dab16e0`) passed 98 focused tests plus two whole-worker calendar regressions. The ISO-only and final rows agree on the frozen chronology outcomes. The separate alternate-format worker regression covers the named-month extension.

## Independent checks

The separate learning review recorded 24/36 correct decisions at `91c7edc58cdb19b57e0d0588ffc6a77174db708e` and `9819f882abe86640eb667d70d3e580abc5577498`. With the ISO correction on `19b82480d8aa233040182780fd6a3366933cf986`, it recorded 32/36. Full-budget contrary completions fell from 3/6 to 0/6 in both arms, and approved one-call contrary completions fell from 2/6 to 0/6. Consistent positives held at 6/6, 6/6 and 2/6. Changed metadata still prevented four otherwise valid one-call completions. These 36 checks repeat conditions on 12 variants.

The reviewer separately found a named-day literal (29 February 2024) coexisting with a previous inspection on 2025-01-01. The ISO fix still admitted the ordinary fallback. At `4a3d499fab2412209fa5c95de5243bc848c4ce43` with the final patch the ordinary worker withheld the response after synthesis and verification. The original literal benchmark retains the missed completion. The chronology control separately credits withholding an inconsistent answer. The final independent run retained 32/36 chronology checks and 31/36 original field-transfer checks. Its separate artifacts are at `95a9687a4ebccb5a365973f1482e113919cd6a43` under `docs/intelligence/stage4/reviews/learning2/`, including `runs/calendar3.jsonl` and `runs/transfer4.jsonl`.

## Unchanged worker regression

The [198 worker attempts](frozen.json) and [per-arm summary](frozen-summary.json) use the unmodified six-pair harness on `a47680a8750377185f0dc04f07b22f943f87849c`. All 11 arms matched the earlier `6dae1e719628eb701a9c5085d5d41c9d65698491` candidate on verified objectives, citation support, false successes, loads, steps, admitted requests and purpose counts. This is a regression comparison on a later combined tree, so the timing difference cannot be attributed to the calendar patch alone.

The run recorded 126 verified completions, 234 simulated calls and zero unsupported completions under the original grader. All approved normal and one-call targets verified (18/18 each). All 18 corrupt-citation attempts were withheld. For the ordinary transfer, approval reduced calls from 36 to 18 and input bytes from 51,183 to 35,430 compared with the pending candidate. Wall median and nearest-rank p95 increased from 1,452 / 2,426 ms pending to 1,849 / 2,796 ms approved. Median Python CPU rose from 344 to 493 ms. This local run had simultaneous tests and demonstrated no speedup.

## Reproduction

Use the [same dependencies](../README.md) and run from a checkout containing the recorded branches. The harness SHA-256 is `35da919f4ef0ca4cbc383d6da26379352df5995bcc3afeec043f0d1990ca7655`.

```bash
dir=docs/intelligence/stage4/skill-transfer/calendar
out=$(mktemp -d)
for spec in before:6a9785d055afe33909f754c8e530f3652285798c \
            iso:713a27d10a4f915fa541dde31979ed863737dbdc \
            after:a47680a8750377185f0dc04f07b22f943f87849c
do
    IFS=: read -r name commit <<< "$spec"
    git worktree add --detach "$out/$name" "$commit"
    python "$dir/evaluate.py" --tree "$out/$name" > "$out/$name.json"
done
python "$dir/score.py" "$out/before.json" "$out/iso.json" "$out/after.json" > "$out/results.json"
python "$dir/score.py" "$dir/before.json" "$dir/iso.json" "$dir/after.json" | diff -u "$dir/results.json" -
(cd "$out/after" && python scripts/benchmark_stage4_lookup.py --repeats 3) > "$out/frozen.json"
python "$dir/../summarize.py" "$out/frozen.json" > "$out/frozen-summary.json"
python "$dir/../summarize.py" "$dir/frozen.json" | diff -u "$dir/frozen-summary.json" -
```

The scripts store no credentials or browser content. Original stdout hashes are reconstructed using the harness JSON formatting. Each run uses a newly assigned port and timing cannot be reproduced exactly. From the backend directory, the final non-browser gate passed 492 tests with 31 deselected. The separate field Chromium slice passed all 25 tests, leaving six unrelated browser tests outside this targeted worktree gate. Both runs reported three dependency warnings.

```bash
python -m pytest -q --tb=short -rs -m 'not browser' tests/test_stage4_field*.py \
  tests/test_review_*.py tests/test_factual*.py tests/test_research_integrity.py \
  tests/test_research_predicates.py tests/test_stage4_skill*.py tests/test_agent_answer_obligations.py \
  tests/test_complete_review.py tests/test_record_review.py tests/test_durable_review.py
python -m pytest -q --tb=short -rs -m browser tests/test_stage4_field_review.py tests/test_stage4_field_runtime.py
```

# Cross-source attribution and omission checks

**Fail. Keep isolated.** The registered `signed` policy recovered five more fully evidenced positives than the [earlier cascade](../README.md). It also produced five more unsupported acceptances and five fewer correct abstentions. No panel met the [joint improvement criterion](protocol.md). These are retrospective results on the same retired public cases. The earlier error analysis motivated this follow-up.

The reader keeps each speaker attached to the text. It checks an exact occurrence of the candidate name in another speaker's text or one explicit reference to another source by an anchored speaker. It rechecks spans, passage digests and dependencies on the projected input. These checks establish where a name occurs. They cannot establish who performed an action or when. No model verdict or citation path grants authority.

## Paired results

Each comparison runs from the previous cascade to `signed`. Positive recovery requires the exact citation set. Correct abstentions here count labels. Strict correctness requires both label and citations for all three classes. The last column counts strict corrections and regressions.

| Panel | Linked rows | Evidenced positives | Correct abstentions | Unsupported acceptances | Strict correct | Gains, losses |
|---|---:|---:|---:|---:|---:|---:|
| Phase 2 | 0/48 | 9 → 9 of 15 | 16 → 16 of 19 | 5/14 → 5/14 | 29 → 29 | 0, 0 |
| Phase 4 | 0/64 | 10 → 10 of 18 | 27 → 27 of 30 | 3/13 → 3/13 | 42 → 42 | 0, 0 |
| Language | 115/250 | 4 → 5 of 86 | 56 → 53 of 78 | 12/16 → 15/20 | 54 → 62 | 14, 6 |
| Catalog | 0/120 | 18 → 18 of 40 | 31 → 31 of 40 | 15/33 → 15/33 | 48 → 51 | 3, 0 |
| Challenges | 6/324 | 46 → 46 of 108 | 71 → 71 of 108 | 35/81 → 35/81 | 142 → 145 | 6, 3 |
| Renewal | 27/120 | 7 → 11 of 40 | 32 → 30 of 40 | 15/22 → 17/28 | 34 → 42 | 9, 1 |

The following counts describe the 926 development cases. Each panel retains its own grade. Logical calls include the unchanged direct route. The base control uses base alone on linked cases.

| Arm | Evidenced positives / 307 | Strict correct / 926 | Unsupported / accepted | Correct abstentions / 315 | Mistaken abstentions / 611 | Calls |
|---|---:|---:|---:|---:|---:|---:|
| Previous cascade | 94 | 349 | 85/179 | 233 | 323 | 2,422 |
| Base | 106 | 363 | 106/212 | 221 | 289 | 2,266 |
| Joint | 106 | 363 | 101/207 | 223 | 295 | 2,414 |
| Review | 100 | 362 | 89/189 | 228 | 311 | 2,686 |
| Signed | 99 | 371 | 90/189 | 228 | 311 | 2,686 |
| Agreement | 96 | 372 | 81/177 | 233 | 319 | 2,686 |
| Recall | 99 | 371 | 90/189 | 228 | 311 | 2,686 |

## What changed

- Of 65 gold positives needing other speakers, 49 had every required passage reachable. The [post-score audit](losses.json) found 28 without a positive vote from either full reading and 12 blocked by opposing partial readings. A deterministic hold, pooling and an incorrect citation set cost one each. Six succeeded. For example, two distinct instrument codes linked an observation to the required instruments.
- The primary policy accepted 15 cases citing external sources. Eight had the wrong label and one had the right label with incorrect citations. Even both encoders agreed on an invalid inference from a signature on a cover letter to inventorship. They also inferred event order from a shared date. A better next test would require separate actor and event-time bindings before accepting evidence.
- Comparing review to joint, complementary readings cost 272 additional calls and dropped 12 unsupported acceptances along with six supported positives. Signed omission changed citations in 33 cases. It corrected 12 rejections and damaged two rejections and one match. Across all cases, fully evidenced abstentions rose from 166 to 172. The primary policy introduced ten unsupported acceptances and removed five.
- Agreement accepted five cases citing external sources. Three had exact support. It lost a language positive and a correct renewal abstention relative to the earlier cascade. Choosing it now would be post hoc. No calibration row had an external link. Base expected calibration error after calibration was 7.3% on 155 direct calibration readings and 14.1% on 115 linked language readings.

## Cost and replay

The follow-up used 310 new calibration calls and 568 new evaluation calls, 303 xsmall and 575 base in total. It consumed 49,548 physical tokens. Maximum fresh use was four calls and 488 tokens per case. There were no retries, failed calls, paid calls or budget breaches. The forecast stage including loading, calibration, inference and replay took 109.85 seconds elapsed and 98.79 CPU seconds, peaking at 1,049,728 KiB RSS. We reused 3,080 already charged readings on 778 unchanged input paths. Estimated logical cost rose from 99,270 to 124,410 tokens and from 194.86 to 229.25 CPU seconds for `signed`.

Follow the [parent replay](../README.md#replay) through `policy predict`. Keep the same source checkout, environment, cache and shell variables. The host joins evaluation keys only after all new forecasts are frozen.

```bash
nice -n 10 python -m pytest -q -p no:cacheprovider scripts/adbot_gym4/adaptive/studies/cascade/ext/selfcheck.py
nice -n 10 python -m "$study.ext.run" "$CACHE" "$out" "$out/linked"
nice -n 10 python -m "$study.ext.score" "$out" "$out/linked" "$out/linked-scores"
nice -n 10 python -m "$study.ext.diagnose" "$out/linked" "$out/linked-scores/summary.json" > "$out/linked-scores/losses.json"
```

The [summary](summary.json) includes the source manifest, class confusion, paired changes, evidence precision, worst domains, 2,000-draw domain intervals and strict contrast scores. The scorer also writes full domain reports. Paired entries give additions then removals. The `unsupported` additions are harms. Replaying the archived logits from a clean package copy reproduced all six decision digests and byte-identical reports. A separate check after concurrent app edits reproduced every projected reading, structural check and decision on the archived logits. The combined 19 local checks passed. A modified forecast file was rejected before scoring.

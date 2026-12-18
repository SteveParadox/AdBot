# Surrounding copy changes the classifier's decisions

**Release concern.** The same 1,393 public semantic assessments fell from 1,283 to 1,031 correct when neutral catalog copy was added. Predictions changed for 308 rows. Of these, 269 previously correct decisions became incorrect, 17 incorrect decisions recovered and 22 moved between incorrect states. There were 15 new unsupported matches, 21 in total compared with 10. The intervention lost 138 correct positive decisions.

This is a paired robustness check. There are **zero additional independent cases**. The fixed [plan](PLAN.md) and generator were committed as `ba6522aa44cc6db5719857a311d5aedf5c7183f1`. The application was `45b28065f701af4d9eb592a4153b4f12e2a0caa3`, with the same backend as the [original measurements](../reproduced/r11-native/). The evaluator measures controlled input changes within one inventory. The projections omit annotation keys. The input panels were already available to engineers.

| Panel | N | Original correct | Extended correct | Extended balanced F1 | Extended unsupported matches |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 96 | 89 | 66 | .711 | 2 |
| First retired transfer | 390 | 369 | 315 | .840 | 3 |
| Retired reserve | 284 | 264 | 205 | .759 | 6 |
| Retired Newdev | 391 | 355 | 272 | .727 | 4 |
| Controls | 72 | 72 | 59 | .770 | 1 |
| Multi-sentence | 64 | 59 | 44 | .693 | 3 |
| Constraint stress | 96 | 75 | 70 | .730 | 2 |
| All | 1,393 | 1,283 | 1,031 | .753 | 21 |

The largest decline concerned a future plan to expand a profile. That variant went from 192/207 correct to 57/207. The preparation path can interpret a separate pending activity as a pending offering. The other five styles all declined too. Discarding the last sentence indiscriminately would also hide genuine exclusions.

The [extended observations](observations.jsonl) used 5,752 pairs, six cache hits, 279,636 tokens, 694.779 process CPU seconds and 1,233.035 seconds measured in per-record intervals. Median/p95 latency was 786/2,540 ms. No assessment was unavailable. The [paired summary](summary.json) contains the complete confusion tables, per-objective metrics, intervals and cost breakdown by panel. Interpret timing on the shared CPU as descriptive. The batch limits differ (32 and 64 records), so cache reuse can also differ.

## Reproduce

Run the [installation](../README.md) in a clean checkout of the application. Use that environment's Python from this directory in the separate evidence tree.

```bash
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_OFFLINE_SEMANTICS=installed OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -IB observe.py /path/to/runtime/backend /tmp/layout-observations.jsonl
python -B grade.py ../reproduced/r11-native observations.jsonl | cmp - summary.json
python -B grade.py ../reproduced/r11-native /tmp/layout-observations.jsonl > /tmp/layout-rerun.json
```

Compare rerun labels and task grades separately from measured timings. The original direct labels and exact tags are unaffected by this diagnostic's input generator. The 129 literal decisions are in the separate original replay.

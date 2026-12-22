# Generalization on complete directory descriptions

**No alternative qualifies.** The strongest diagnostic reaches .689 balanced F1 on already retired material. It makes substantially more unsupported positive claims. The original independent trial gave .495. Its locked objectives and labels are unchanged. The variants here are counterfactual studies on those same rows, all before normal uncertainty gates. None is wired into authorization or completion.

[Protocol](PROTOCOL.md) · [Evidence scores](probes.jsonl) · [Grouped diagnostics and all predictions](summary.json) · [Sole independent trial](../released-longcatalog/RESULTS.md) · [Next experiment](PASSAGES.md)

## Findings

| Arm | Balanced F1 | Correct / 390 | False matches | Precision | Paraphrases / 50 | Determinate AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Actual with full safeguards | .495 | 196 | 19 | .655 | 6 | Unavailable |
| Frozen six probes without preparation and vetoes | .689 | 256 | 48 | .676 | 13 | .835 |
| Lexical overlap alone | .586 | 222 | 67 | .544 | 4 | .650 |
| Six probes, grouped refit | .680 | 256 | 51 | .664 | 17 | .825 |
| Grouped refit and subject relevance | .689 | 257 | 49 | .671 | 17 | .832 |
| Grouped refit and objective relevance | .676 | 253 | 54 | .654 | 17 | .823 |
| Both relevance readings | .686 | 256 | 49 | .673 | 17 | .834 |
| Both and lexical overlap | .682 | 257 | 53 | .654 | 19 | .826 |

Every refit uses 13 folds grouped by complete catalog. All paired assessments of the same card stay together. The six probes are two membership estimates and four three-way relation measurements, supplemented by the previous structural features. A relevance estimate asks either the subject alone or the user's complete question against the entire description. Lexical overlap uses the fraction of distinct character trigrams found in the listing. Each diagnostic takes the most probable class. No runtime protection may be weakened to obtain these results.

The determinate AUC compares the continuous match versus nonmatch margin over all positive-negative pairs excluding unknown truth, with half credit for ties. The actual application has rule-based and learned decisions without a common margin. Calibration and abstention must be assessed separately. Neither the strongest margin nor the best paraphrase count supports treating these signals as a reliable judge of multi-condition offers.

## Reproduction

The [collection code](collect.py) was frozen at `51a6b5efe5dae0833ff9eab15155da39c9e9033c`. The evaluator used installed models against `45b28065f701af4d9eb592a4153b4f12e2a0caa3`, with the same backend tree as study `36ca649ea54fe175e8b8c36fbed31fa9fb7c8954`. Scoring used `0776f69ae8ecca66a27f735918bb6563b958e9da`. Use [the three-model installation](../README.md) and the evidence checkout at `0f59a14be443143c12430734c7a2c3a1863943c1` for scoring. From its `objective-transfer` directory run the following.

```bash
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_OFFLINE_SEMANTICS=installed OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export STUDY_BACKEND=/path/to/runtime/backend
python -IB collect.py /path/to/runtime/backend /tmp/long-probes.jsonl
python -B compare.py probes.jsonl | cmp - summary.json
python -B compare.py /tmp/long-probes.jsonl > /tmp/long-grades.json
```

At one thread, batches of 16, 128 pairs and 180 seconds per batch, all 390 × 8 pairs completed without unavailability or cache hits. This used 198,273 token positions and 387.270 process CPU seconds. Per-record elapsed seconds total 666.238, median 1.442 and p95 3.436, on a shared host. Peak observed process RSS was 1,064,716 KiB. These are many separate component batches. They do not fit a single default directory job. The instrumentation reports all costs independently from simulated and generative tokens.

# Localizing a capability within a complete listing

The eight-pair full-text diagnostics above did not meet the locked criterion. Balanced F1 ranged from .586 to .689 on previously released material, with the hybrid request-and-topic estimator recognizing 19/50 paraphrases. The strongest full-text scores separated determinate cases with AUC .835, while the actual earlier implementation asserted 19 false matches and correctly recognized 6/50 paraphrases.

## Follow-up, fixed before observing any new model responses

On the same retired material, ask whether the position and polarity of individual statements supply additional signal. Segment into at most four spans along sentence boundaries. Keep the entire tail together, including exclusions. Compare these options independently with the frozen full-text evidence.

1. Use a relevance score per passage to direct the two additional membership and denial readings. Separate high relevance to a topic from actual membership.
2. Use a local entailment estimate per passage to direct the additional readings, including the minimum and maximum denial signals.
3. Evaluate both on full text plus the ranked passage. Compare each diagnostic to its alternative omitting passage localization. For each option also include a no-extra-model lexical choice of passage. Do not truncate or add product knowledge.
4. Keep the original six signals as a comparator. Measure a production-sized alternative using four full-document observations plus at most four short-document observations. Do not pool multiple diagnostic arms as if they fit in one budget. Compare fixed measurement, restricted baseline and grouped generalization.

Use the previous grouped multinomial fit, same 13 validation folds for all methods. Scores do not grant permission to bypass any protective check. Do not propose the new passage method for runtime integration unless it reduces unsupported positives and increases balanced F1 over the prespecified comparable full-text refit. Measure optional signals and resource use separately. A successful development study still requires independent transfer.

## Measured outcome on the retired catalogs

All three runs produced 390 decisions each for the same 195 listings, 26 objectives and 13 catalogs. The independent catalog score gives equal weight to both determinate classes and then to each objective. Wrong assertions against ambiguous labels count against precision. See [all predictions, confusion matrices and catalog intervals](passages/summary.json). This is a development comparison. Its folds reuse the other catalogs for fitting. The deployed-rule comparator used none of these folds.

| Decision | Balanced F1 | Exact decisions /390 | Unsupported matches | Match precision | Paraphrases /50 |
|---|---:|---:|---:|---:|---:|
| Unmodified v11 | .495 | 196 | 19 | 36/55 | 6 |
| Four whole-card observations, grouped fit | .735 | 270 | 45 | 108/153 | 20 |
| Plus lexical span statistics | .750 | 279 | 41 | 110/151 | 22 |
| Plus role span statistics | .713 | 262 | 45 | 104/149 | 22 |
| Plus topic span statistics | .731 | 268 | 43 | 107/150 | 19 |
| Two full and two span assertions, lexical choice | .720 | 271 | 50 | 109/159 | 21 |
| Two full and two span assertions, role choice | .698 | 258 | 44 | 104/148 | 23 |
| Two full and two span assertions, topic choice | .718 | 266 | 51 | 113/164 | 22 |

The incremental gain came from including lexical span position and similarity features. The paired measurements of positive and negative local meaning lost accuracy. Even the best row has 41 unsupported positives versus 19 in the unmodified system, and precision .728 falls well short of .95. Do not activate this policy. No catalog identifiers, category-specific terms or expected classifications were used as features.

| Data collection | CPU seconds | Wall seconds | Max RSS KiB | Pairs | Tokens | Median / p95 ms |
|---|---:|---:|---:|---:|---:|---:|
| [Lexical](passages/lexical.jsonl) | 407.352 | 777.867 | 584780 | 1560 | 73298 | 1799 / 3657 |
| [Role](passages/role.jsonl) | 428.392 | 898.546 | 803060 | 2820 | 109999 | 1881 / 4745 |
| [Topic](passages/topic.jsonl) | 412.666 | 1112.855 | 790724 | 2820 | 104094 | 2152 / 6646 |

Times describe the complete collection arms, including measurements some estimators omit. Whole-card comparator observations already available in `probes.jsonl` are reused at grading. Collector wall times were subject to other concurrent work. Local CPU only, zero generative calls. The shared application revision was `45b28065f701af4d9eb592a4153b4f12e2a0caa3`. Collector worktree heads in order were `0f59a14be443143c12430734c7a2c3a1863943c1`, `458c3dc5fcaca1c8ca80bf4fe223582f5e19daea` and `d4b93514b23036a2571bbc1ddaa8929b04a72132`. Install the optional offline runtime as described in the parent evaluation. From this directory with an absolute path to that backend and a fresh output directory, run

```sh
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled ADBOT_OFFLINE_SEMANTICS=installed
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for mode in lexical role topic
do
    python -B passages.py "$STUDY_BACKEND" "$OUT/$mode.jsonl" "$mode"
done
python -B grade_passages.py "$OUT" > "$OUT/summary.json"
```

Run `python -B grade_passages.py` to reproduce decisions directly from the recorded observations. Absolute timing is expected to vary.

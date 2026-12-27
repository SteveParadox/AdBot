# Selective local entailment, public Phase 4 diagnostic

**Fail. Keep isolated.** The primary cascade correctly abstained more often than base on all six retired panels. It tied the base model's exact-evidence positive recall on two and lost recall on four. It never improved both measures over the strongest checked single model from calibration. It missed every panel's macro F1 and unsupported-acceptance targets.

We registered the [physical call budget](protocol.md), explored choices on 160 dedicated public calibration rows and [froze 17 policies](decision.md) before replaying 926 public diagnostics. The ONNX models had no access to keys. We froze outputs before the host joined labels. Exact normalized objective, entity and passage overlap with calibration was zero on every panel. These synthetic diagnostics share development history and do not establish blind transfer.

## Decisions

Each model cell gives two counts in order, matches with the exact required citations and appropriate abstentions by label. The gold column gives the two denominators. Checked base applies the same structural and qualification tests with a single base reading. The two right columns measure the cascade.

| Panel | Gold | xsmall | Base | Checked base | Cascade | Mistaken abstentions | Unsupported acceptances |
|---|---:|---:|---:|---:|---:|---:|---:|
| Phase 2 | 15, 19 | 9, 10 | 10, 9 | 10, 13 | 9, 16 | 6/29 | 5/14 |
| Phase 4 | 18, 30 | 10, 18 | 10, 14 | 10, 20 | 10, 27 | 9/34 | 3/13 |
| Language | 86, 78 | 2, 61 | 7, 42 | 7, 52 | 4, 56 | 127/172 | 12/16 |
| Catalog | 40, 40 | 13, 26 | 23, 21 | 20, 26 | 18, 31 | 38/80 | 15/33 |
| Challenges | 108, 108 | 43, 54 | 56, 46 | 52, 60 | 46, 71 | 95/216 | 35/81 |
| Renewal | 40, 40 | 4, 21 | 7, 27 | 7, 29 | 7, 32 | 48/80 | 15/22 |

Strict correctness requires the right verdict and exact citation set, including for abstentions. Paired corrections and losses compare checked base with the cascade. Macro F1 uses labels with 2,000 whole-domain bootstrap draws. The first two panels have only four domains each.

| Panel | Macro F1 [95%] | Strict correct | Corrections, losses | Cascade calls | Deep calls |
|---|---:|---:|---:|---:|---:|
| Phase 2 | .795 [.708, .838] | 29/48 | 3, 1 | 137 | 192 |
| Phase 4 | .746 [.663, .830] | 42/64 | 9, 2 | 143 | 244 |
| Language | .280 [.230, .332] | 54/250 | 6, 11 | 601 | 872 |
| Catalog | .536 [.441, .607] | 48/120 | 7, 4 | 343 | 480 |
| Challenges | .537 [.478, .589] | 142/324 | 15, 19 | 849 | 1,288 |
| Renewal | .434 [.382, .477] | 34/120 | 2, 2 | 349 | 448 |

## What limited the cascade

- Calibration had 10/160 cases with multiple direct passages. Replay had 407/926. The third or fourth reading ran on 488 logical paths. Against stopping after both initial readings on those rows it corrected 20 strict decisions and broke 12. It caught conflicting error measurements on the same chart. It also accepted a frame exactly one metre high when the request required less than one metre. All four available raw readings proposed that erroneous match.
- On Phase 4 the cascade avoided three unsupported acceptances by checked base and introduced one. The weighted polarity rule accepted a claim despite an explicit denial. An alternative veto withheld it, but reduced evidenced matches from 10 to 9.
- The scope ablation recovered 8/86 language positives and abstained correctly on 54/78, with 22/30 unsupported acceptances. Narrower witness citations recovered 8/40 renewal positives with 32/40 appropriate abstentions and 14/22 unsupported acceptances. Neither result justifies choosing a policy after scoring.
- Both models' calibration error fell on every panel. Base still had 30.8% expected calibration error over 218 language rows with a direct reading. The two raw controls returned the same wrong label on 96/250 language cases, including any shared failures to retrieve direct evidence.

The [post-score loss breakdown](losses.json) assigns the first applicable obstacle to each missed positive. Across 307 positive examples, 65 needed a source outside the direct subject filter, 37 had extra direct sources and 71 had the exact source set but no matching full-context vote or literal support. Only four were strict successes under fixed deep review lost to an early exit. Test explicit, independently validated links between subjects and individual claims before spending more calls on the same context. Keep other-party statements out of affirmative evidence until that link is established.

## Cost and limits

The actual CPU runs executed 620 calibration and 3,524 evaluation pairs, 158,629 tokens in total (1,655 xsmall and 2,489 base forwards), with no retries, warm-ups, errors or budget breaches. Maximum observed use was four forwards and 380 tokens per case. Measured inference stages took 40.23 and 300.98 seconds including loading and asset validation, using 323.43 CPU seconds in total and peaking at 1,051,716 KiB RSS. There was no paid inference.

All policies share those traces. The selected prefixes required 2,422 logical pairs and 99,270 tokens versus 3,524 and 142,802 for fixed deep and 881 and 38,191 for base. Estimated prefix CPU was 194.86 seconds versus 275.60 for deep. The cascade and deep agreed in strict correctness on every row of four panels. The cascade gained two and lost one on language, gained one and lost three on challenges. These are replay costs. No physical savings or release efficiency claim follows.

## Replay

Use the repository root, a Linux CPU supporting AVX2 and an isolated Python environment with the optional NLI study dependencies. The recorded run used Python 3.12.14, NumPy 2.2.6, ONNX Runtime 1.22.1 and tokenizers 0.22.2. The app compiler also needs the backend dependencies. Set `CACHE` to an existing directory containing the pinned xsmall and base [bundles](../context/assets.py). The commands verify local assets and make no downloads.

```bash
export PYTHONPATH="$PWD:$PWD/backend" PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1
study=scripts.adbot_gym4.adaptive.studies.cascade
out="$(mktemp -d)"
nice -n 10 python -m pytest -p no:cacheprovider -q scripts/adbot_gym4/adaptive/studies/cascade/selfcheck.py
nice -n 10 python -m "$study.infer" "$CACHE" "$out" --calibration
nice -n 10 python -m "$study.policy" fit "$out"
nice -n 10 python -m "$study.infer" "$CACHE" "$out"
nice -n 10 python -m "$study.policy" predict "$out"
nice -n 10 python -m "$study.assess" "$out" "$out/scores"
nice -n 10 python -m "$study.diagnose" "$out" "$out/scores/summary.json" > "$out/scores/losses.json"
```

The [summary](summary.json) includes both source manifests, asset revisions, costs, all ablations and paired changes. Confusion rows and columns use match, nonmatch and unknown, with an additional error column. Count pairs use numerator then denominator. A paired code `01` means a correction by the cascade and `10` means a regression. The run also writes full by-domain reports and calibration curves to `$out/scores`. Compare `results[panel].decisions` for a digest independent of timings. Replays require a fresh output directory.

Replaying the frozen logits from the target package reproduced the calibration parameters, every decision digest, all non-timing grades and the loss breakdown. A subsequent working-tree check also reproduced the projected text digest and all decisions after edits to the English compiler, noun parsing and field assessor. This verified replay used the original model outputs. The [calibration record](decision.md) describes the earlier source change and its limits.

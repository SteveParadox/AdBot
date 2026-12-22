# Readouts from frozen representations

**Do not deploy any of these readouts.** The strongest observed score after fitting all public training data was 0.7153 on the previously released 390-judgment longer catalog. It made 56 unsupported matches. Pooling internal embeddings added no reliable advantage over using the raw scores across the original three models. The catalog-held-out analysis internal to the longer panel improved the score to 0.7291, still with 46 unsupported matches. This motivates testing adaptation of the encoder itself.

## What changed

[Protocol](PROTOCOL.md) compares readouts from the three local models already installed for `45b28065f701af4d9eb592a4153b4f12e2a0caa3`. The evaluated inputs contain only description and normalized subject. Full request clauses outside the subject can therefore be lost. All data are released development or diagnostic inputs, including the [training supplement](../relations-training/). Evaluation code fits the linear readout. No fitted weights, publication rules or application settings are changed.

The table gives the **highest observed** objective-balanced macro F1 in each comparison. Choosing the maximum after inspecting results makes these optimistic development scores. Catalog bootstrap ranges apply to the indicated fixed readout and exclude model selection uncertainty. Unknowns remain a separate verdict. Correct includes appropriate abstentions. Unsupported counts proposed matches where the key requires rejection or abstention.

| Training → test | Best representation | Penalty | Macro F1 (95% interval) | Correct | Match precision | Unsupported |
|---|---|---:|---:|---:|---:|---:|
| 1,161 short → long, two models | Role pool | .01 | .6530 (.615–.690) | 245/390 | .6667 | 47 |
| 1,161 short → long, three models | All logits | .01 | .7001 (.653–.746) | 258/390 | .6832 | 51 |
| Short → adverse controls | All pools and logits | .0001 | .8428 (.775–.905) | 197/232 | .8161 | 16 |
| Short → supplement | All pools | .0001 | .6682 (.625–.710) | 606/909 | .7000 | 108 |
| Supplement → long | All pools | .001 | .6993 (.645–.752) | 263/390 | .6181 | 76 |
| Short and supplement → long | All logits | .01 | .7153 (.671–.762) | 262/390 | .6818 | 56 |
| Long, leave one catalog out | All pools | .001 | .7291 (.683–.775) | 277/390 | .7160 | 46 |

With short and supplemental training, the all-logit readout correctly recovered 26 of 50 paraphrased positives and 6 of 52 unknowns. The best single-model readouts on this split reached .6579 for role, .5770 for topical relevance and .6859 for offering type. [Two-model archive](raw/first.json), [three-model archive](raw/three.json) and [supplemental archive](raw/extended.json) contain ordered IDs, predictions, confusion tables, uncertainty estimates, and per-run utility and coverage for every penalty and readout. Repeated comparisons reuse inputs. They are not new trials.

## Resources

The six inference receipts contain 8,076 single-example readings of 2,692 judgments, 339,023 input positions, no overlength inputs, no generated tokens and no billed inference. Timings include tokenization and instrumented activations on a contended CPU host. Median and p95 use the 1,783-row general capture only. Tokens and CPU sum both partitions. Maximum RSS is the larger process maximum. [Process measurements](raw/processes.json) separate inference from fitting and record actual script revisions.

| Mode | Input positions | CPU seconds | Median / p95 wall ms | Max RSS KiB |
|---|---:|---:|---:|---:|
| Role | 117,653 | 108.750 | 49.648 / 299.865 | 674,352 |
| Topic | 104,448 | 100.767 | 50.817 / 434.942 | 629,740 |
| Offering | 116,922 | 513.318 | 278.054 / 1,492.847 | 1,661,784 |

## Replay

Use CPython 3.12, the backend and optional semantic requirements at the pinned worker revision, plus `onnx==1.19.1` for graph inspection only. The observed versions were NumPy 2.2.6, ONNX Runtime 1.22.1 and tokenizers 0.22.2. Install and integrity-check [the local assets](../README.md) in a detached checkout of the pinned worker. Set `BACKEND` to the absolute path of that checkout's `backend` directory. Keep this study code in the current evidence checkout. From this directory run the following.

```sh
export ADBOT_AI_PROVIDER=disabled ADBOT_AI_FALLBACK_PROVIDER=disabled
export ADBOT_OFFLINE_SEMANTICS=installed TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -B receipts.py
out=$(mktemp -d)
for part in general supplement
do
  for mode in role topic offering
  do
    python -B capture.py "$BACKEND" "$mode" "$part" "$out/frozen-$part-$mode.npz"
  done
done
python -B study.py "$out" --modes role topic > "$out/first.json"
python -B study.py "$out" > "$out/three.json"
python -B study.py "$out" --extra > "$out/extended.json"
python -B receipts.py --extract "$out" --directory "$out"
```

The first command after configuration checks costs and regrades all 588 archived projections from their saved decisions without a model. The remaining commands independently regenerate the representations and refit the readouts. Raw receipts include per-input logits, usage, array types and hashes of intermediate activations. Large activation matrices and model files are excluded. Wall clocks, CPU scheduling and floating point details may vary. The full run requires no provider connection after asset installation.

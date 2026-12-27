# Can a larger local entailment model recover the required evidence?

This public Phase 2 study probes a three-class cross-encoder on the exact Phase 1 compiler from `9ca4a939db0e52b5004cf7460bd0c9fd066024b1`. It has no runtime import, install hook or activation setting. No model or training data are distributed here. Keep this control outside production and outside the independent acceptance population. The study context inherited a sample of the parent's public Phase 2 diagnostics including some labels. These experiments cannot support a blind or field-performance claim. No final, calibration or prior protected inputs entered the study.

## Source and license review

* [Tasksource's English NLI model](https://huggingface.co/tasksource/ModernBERT-base-nli/tree/de4ab7e77845098b7fab7f6ab9d370ddff27b19c) declares Apache 2.0 for the weights. Its model card describes 200,000 training steps across a mix of inference and classification tasks. The [base encoder](https://huggingface.co/answerdotai/ModernBERT-base/tree/8949b909ec900327062f0ebf497f51aef5e6f0c8) also declares Apache 2.0. [Warner et al.](https://arxiv.org/abs/2412.13663) describe its architecture. Long context alone does not validate the speaker or the obligations.
* [Sileo 2024](https://aclanthology.org/2024.lrec-main.1361/) describes the preprocessing framework. I checked the [source](https://github.com/sileod/tasksource/tree/7b39bc7fdd7dbe13afbc47f6f09a5f751a9bed51) under BSD-3-Clause. `src/tasksource/tasks.py` maps ANLI splits to premise, hypothesis and label. `preprocess.py` defines the paired schema. `scripts/build_label_nli.py` and `tests/test_label_nli.py` illustrate recasting and balancing. `licenses.py` surfaces mixed upstream terms. One declared dataset, [ANLI](https://huggingface.co/datasets/facebook/anli/tree/8e4813d81f46d313dac7892e1c28076917cfcdf9), carries CC BY-NC 4.0. This study used no ANLI rows. A commercial release would need a provenance and terms review beyond checking the weight tag.
* The [automatic export](https://huggingface.co/onnx-community/ModernBERT-base-nli-ONNX/tree/257f45d1807508f060b054de8bd22ce03640ddd3) names the tasksource model, with no separate license tag or precise input commit. The exact evaluated export, configuration, tokenizer and SHA-256 values are in `assets.py`. [The converter](https://huggingface.co/spaces/onnx-community/convert-to-onnx/tree/cf11c4db186d67e0da4bd01665c783cba5dd5af7) now has an Apache 2.0 declaration. Its `converter.py` uses dynamic INT8 for suitable text models and a separate MatMulNBits weight path. These source revisions document the mechanisms. They do not prove a byte-identical rebuild of this older export.
* The configuration names Transformers 4.49.0. In the [corresponding source](https://github.com/huggingface/transformers/tree/a22a4378d97d06b7a1d9abad6e0086d30fdea199), `src/transformers/models/modernbert/modeling_modernbert.py` alternates local and global attention. `ModernBertForSequenceClassification.forward` masks the padding during mean pooling when configured. `tests/models/modernbert/test_modeling_modernbert.py` covers tiny classifier logits and export separately. The study uses native paired tokenization, no model code from the network, no truncation and explicit attention masks. A generic binary zero-shot classifier cannot supply this three-way label contract.
* This probe evaluates literal entailment against request spans. The model is not trained here to follow the user's imperative or adjudicate competing sources. Exact subject filtering excludes legitimate third-party testimony as well as distractors. Sequential neutrality checks cannot establish supersession, conditional scope or independence. Read-set citations are deliberately scored strictly and can include redundant sources.

## Design

The [preregistered interventions](protocol.md) use the same inputs in order, score the whole instruction with and without source constraints, add attributable evidence under equal limits, and compare the Phase 1 mandatory span against a logical composition of its individual predicates. The sources variant applies the logic after per-passage checks and preserves opposing polarity. Agreement charges both constituent paths but reuses their saved predictions. There is no rule learned from test answers, confidence tuning or additional training.

There are 48 public Phase 2 judgments on 16 objectives and 250 supplemental language judgments on 100 objectives. The two populations stay separate. On the first, 28 judgments can add attributable evidence after the first read. On the second, 56 can. The Phase 1 compiler gives 14 language errors and 96 clarification requests, and another 22 compiled examples lack a matching heading. Scope and finer-grained inference therefore reach only 118 of those 250 examples. Every denominator retains blocked cases. The observations reached at most 135 encoded tokens per pair and six pairs per call. The longest mapped model input stays far below the context window.

Each full model pass physically evaluates 1,390 forward calls across 2,292 premise and hypothesis pairs, 96,765 actual input tokens and 100,886 padded tokens across the six physical arms. No output tokens, retries, generators, live browser access or paid inference. Measured costs cover local model loading, execution time and process memory. The separate [commissioning log](commissioning.json) adds six preliminary loads, 21 synthetic forward calls, 51 pairs, 2,097 input tokens, 36.0 seconds wall and 27.0 seconds CPU across the three graph formats. Costs exclude the shared machine’s unmetered electricity and asset installation.

## Reproduction

Use Linux x86-64 and Python 3.12.14 with the locked isolated NLI environment. The measured packages were ONNX Runtime 1.22.1, Tokenizers 0.22.2, NumPy 2.2.6 and Pydantic 2.12.3. The CPU presented as Intel Xeon Platinum 8573C on a shared host. The process sets nice 19, single-thread sequential CPU execution, graph optimizations enabled, no memory arena, no persistent memory pattern and an address-space cap of 2,000,000,000 bytes. Linux memory events are checked at inference boundaries. Stop on any cgroup OOM signal. Dynamic graph batching stays within a single item and a single intervention. Wall times include contention. Input-token counts include pair separators, exclude padding unless stated and remain distinct from generative model accounting.

Run these commands from the study directory. Point `ROOT` to the Phase 1 source checkout and `PY` to the isolated interpreter. The asset installation is explicit and requires network access once. Verify the recorded digests before offline evaluation. Use a new output directory for each attempt.

```sh
nice -n 19 "$PY" -IB selfcheck.py --root "$ROOT"
for model in fp32 int8 q4
do
    nice -n 19 "$PY" -IB assets.py "$model" weights
done
nice -n 19 "$PY" -IB design.py weights --root "$ROOT"
for model in fp32 int8 q4
do
    nice -n 19 "$PY" -IB predict.py "$model" weights repeat/"$model" --root "$ROOT"
done
nice -n 19 "$PY" -IB seal.py repeat
nice -n 19 "$PY" -IB score.py repeat --root "$ROOT" --out repeat/scores.json
nice -n 19 "$PY" -IB report.py repeat repeat/scores.json --out repeat/summary.json
```

The source compiler, input and script digests are verified before loading the model and again before sealing. Prediction files retain passage indices, span offsets, raw logits, evaluator digests, inference states and timings. Only the external scorer reads public reference files after checking the digest commitment. This is a local integrity check, with no trusted timestamp or administrative isolation. There is no private reasoning trace. The scorer reports all attempts, full confusion, exact evidence sets, Wilson intervals, 2,000 paired domain or family resamples seeded at 700419, worst groups, reliability on single-pair decisions and measured resource costs. A breakdown distinguishes missing context, model label errors once the required references were present, and incorrect citations despite a correct label. These diagnostics cannot isolate every interpretation error from an NLI error.

## Findings

**No decision authority.** Selecting an instruction span improved FP32 label accuracy on the short challenge from 22/48 to 34/48, yet decreased it from 90/250 to 77/250 on the language challenge. The [full tables](tables.md), [aggregate measurements](summary.json), [diagnostic audit](pairs.json) and [prediction commitment](sealed.json) retain adverse results. No extra fit, calibration or threshold search followed scoring.

| FP32 view | Phase 2 labels | Phase 2 exact labels and passages | Phase 2 macro F1 | Language labels | Language exact labels and passages | Language macro F1 |
|---|---:|---:|---:|---:|---:|---:|
| First attributable passage | 21/48 | 12/48 | 0.351 | 89/250 | 31/250 | 0.275 |
| Full attributable context | 22/48 | 12/48 | 0.436 | 90/250 | 42/250 | 0.293 |
| Mandatory span | 34/48 | 21/48 | 0.693 | 77/250 | 20/250 | 0.271 |
| Mandatory atoms | 30/48 | 23/48 | 0.622 | 84/250 | 26/250 | 0.293 |
| Atoms by passage | 24/48 | 16/48 | 0.457 | 80/250 | 23/250 | 0.279 |
| Span and atoms agree | 32/48 | 21/48 | 0.661 | 79/250 | 18/250 | 0.243 |

* Of 28 short cases able to add attributable context, expansion corrected five labels and broke four. Exact support gained four and lost four. Of 56 language cases able to expand, it corrected five labels and broke four, and exact support gained 11 and lost none. The corresponding paired 95% intervals on exact support were −11.5 to +11.5 and +11.1 to +30.2 percentage points. Coverage of the missing observations helps citation completeness.
* On the short challenge the mandatory span fixed 14 labels and broke two compared with full context. Across four domains the grouped 95% macro F1 interval was 0.642 to 0.747. Positive recall reached 15/15 but precision was only 15/23. Eight wrong matches and five additional reference failures produced 13/23 unsupported accepts. Citation precision was 47/78 and contradiction F1 0.593. Top-label calibration error was 0.199. Agreement still accepted 7/15 without exact support.
* Across 27 language domains, switching from the full instruction to its mandatory span fixed 17 labels and broke 30. Macro F1 fell to 0.271 with interval 0.214 to 0.332. Positive precision was 9/31, positive recall 9/86, 24/31 accepts lacked support and 116/172 determinate requests got an unknown. The top-label calibration error was 0.369 on the 118 single-pair calls. The lowest domain had zero exact support. The first panel has only four independent domain clusters, and both panels share a synthetic author lineage. Intervals describe the panel uncertainty and do not establish population performance.
* Decomposing each observation independently hurt short-case recall. A neutral result can indicate the need for a second passage. Combining weak answers from related model contexts did not provide an independent check. A row describing supply while explicitly denying installation still received an erroneous match. A record offering a feature conditionally on stock was promoted despite uncertainty. The two observations about guaranteed versus sample-only turn numbering received the same positive label.

### Fixed-prediction diagnosis

The [additional audit](paired_audit.py) ran after primary scoring, on the sealed outputs only. Reproduce it with `nice -n 19 "$PY" -IB paired_audit.py repeat --root "$ROOT" --out repeat/pairs.json`.

* Requiring matching headings before reading discarded at least one reference on five short judgments and 114 language judgments. The latter include 44/86 positive judgments. For example, a named batch in a mixing notebook and a finishing log under different headings jointly established a ratio. Discarding those observations prevented an accurate calculation. Blindly mixing passages also failed. Preserve explicit entity mentions as candidates for role-level verification, check their actual relation and compare all current opposing evidence.
* Among the same 118 language judgments that reached a scoped call, FP32 scope gained 15 labels and lost 17, with macro F1 0.311 versus 0.276 for the unmodified instruction. Exact support gained ten and lost eleven. Parser rejection alone cannot explain the failure.
* Of 50 language paraphrase pairs, FP32 scope agreed on 27, including 26 double abstentions. Only two pairs had both labels and passage sets right. None of 50 directional pairs had complete support on both sides. The full instruction managed seven and two respectively. These are diagnostic paired examples originally written by another model context without human adjudication.

### Inference costs and quantization

| CPU graph | Graph bytes | Cold wall s | Peak RSS MiB | Total trial CPU s | Total trial wall s | Phase 2 scope median / p95 ms | Phase 2 scope F1 | Language scope F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| FP32 | 598,810,121 | 12.942 | 959.0 | 426.114 | 743.486 | 227 / 801 | 0.693 | 0.271 |
| INT8 | 150,873,420 | 3.122 | 284.7 | 180.595 | 252.775 | 85 / 127 | 0.725 | 0.329 |
| Q4 | 224,579,984 | 4.508 | 443.3 | 360.537 | 372.938 | 130 / 283 | 0.665 | 0.281 |

Cold time includes the model asset checks and runtime import. Trial time sums all physical intervention times after load and includes parsing. The supplement’s median scoped time is dominated by admission blocks, so the table uses Phase 2 for the latency comparison. Do not attribute wall-time differences entirely to quantization. Shared CPU load was heavier during FP32. INT8 disagreed with FP32 on nine of 48 short scope predictions. It issued 12/22 unsupported positives on the short scope control and 24/33 on language scope. No candidate meets the semantic gates. The evidence favors retaining context and verifying each claim against the correct entity. It gives no support for deploying this classifier or using its confidence to skip verification.

# Should the offline classifier add a dependency parser?

**No change to the deployed policy.** The parser helps identify an offered noun and its most immediate function, but it can discard information about an accessory, beneficiary, or qualifying condition. None of ten candidate replacements passed the transfer controls. A dependency parser and its weights therefore remain evaluation-only. Nothing here installs a generative provider or changes a task permission.

## Protocol and scope

The [design note](PLAN.md) was recorded in the local ledger before scoring. It references the initial projection worktree, `2c6e6a006c61b790ea740c370f13621e2e322a43`. This study was committed after inspecting the released development panels. It cannot demonstrate unseen performance. A fresh fit of the temporal candidate at `0c62150d5c6670c9fd919e4d2a59ce7dc5f21c98` supplies the common comparison. The wording of the tested hypotheses and the installed classifier assets match the projection worktree. The control digest reproduces all three sets of predictions in the [preceding experiment](../calibration-v4/temporal/README.md).

The parser received only names and descriptions. The scorer received the subject, a projected noun phrase or its containing sentence, and a fixed hypothesis. The opaque ID joins outputs for the later, separate scoring step. Assertions with unresolved alternatives or multiple referents were excluded from the estimator. The full-text evidence restrictions and existing calibrated decision rule stay in force. Refit the same estimator, replacing either the focus question alone or focus and reverse checks with one or two new probes. All other inputs, including the primary-offer heuristic, remain available. Zero represents a missing projected logit and a separate presence indicator distinguishes it. This is a comparison of hypothetical replacements at fixed maximum pair count. The exploratory run measured all probes and therefore costs more.

The four released panels supplied 1,161 semantic records. The additional stress, challenge and control sets supplied 232 records. The parser found a candidate for 805 of 1,393, of which 695 had one non-compound referent. Only 476 cases also reached the learned evaluator. The original decision guards resolved or withheld the other cases. No fresh evaluation inputs were requested.

## Results

The held-panel comparisons below fit on the other released panels, holding out all inventories of the named panel. Companion controls remain outside fitting. A refit changes the control predictions too, so use the first row when comparing this table. The [full scores](results/refit.json) also include the all-panel fit, held-catalog refits, category scores and intervals. [Individual votes](results/predictions.jsonl) follow the order of the prediction keys in the scoring program.

| Replacement | Reserve macro F1 | Newdev macro F1 | Correct decidable | Paraphrases | Companion controls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Unchanged features | .9155 | .8964 | 294/337 | 33/44 | 71/72 |
| Noun phrase, identity and role | .8906 | .8902 | 293/337 | 35/44 | 71/72 |
| Noun phrase, role only | .9071 | .8893 | 294/337 | 36/44 | 69/72 |
| Noun phrase, identity and use | .8947 | .8924 | 294/337 | 36/44 | 71/72 |
| Sentence, identity and role | .8872 | .8925 | 294/337 | 36/44 | 71/72 |

The best paraphrase rate here was 81.8% with a 95% Wilson interval from 68.0% to 90.5%. The control was 75.0% with an interval from 60.6% to 85.4%. The model variants share tasks, and multiple selections were examined. This difference is exploratory. The best new variant on Newdev still missed 90% macro F1 and 90% utility. The held-panel F1 on the earlier reserve also fell for every new variant.

## Resources

The local parser used spaCy 3.8.21 and the MIT-licensed [English core model 3.8.0](https://github.com/explosion/spacy-models/releases/tag/en_core_web_sm-3.8.0), with named-entity recognition excluded. Model wheel SHA-256 is pinned in [parser.lock](parser.lock). The archived runs use Python 3.12 on Linux x86-64. All language inference here ran locally on CPU with the existing [pinned semantic models](../README.md). The 1,161-record parse took 3.37 CPU seconds and peaked at 147,352 KiB. The independent 232-record parse took 1.97 CPU seconds and peaked at 157,888 KiB. The two passes opened separate interpreters. Process peaks cannot be added.

Local NLI scoring including the supplemental block consumed 6,329 pairs, 142,312 tokens, 730 CPU seconds and a peak process high-water mark of 902,904 KiB. Six rows had missing scores when the first pass hit the elapsed guard under contention. The original missing cells are preserved. A separately accounted 48-pair block rescored those six rows before any evaluation. The scorer checks that the set of supplemented rows is exactly the missing set. The per-pass resource counters and projections are archived under [results](results/). Neither those costs nor the measured raw scores are a production throughput claim.

## Reproduce

Run from the repository root in an environment with the [optional semantic dependencies](../README.md) and NumPy installed. The default command uses only the archived CPU scores and the verified historical application tree. It checks the file hashes, the control predictions and the exact output files. Preserve the referenced git revisions.

```bash
d=docs/intelligence/stage4/semantics/syntax-study
bash "$d/reproduce.sh" verify
```

The optional raw recomputation requires the installed dual entailment assets. Install the parser separately before disconnecting. The wheel hash pins the parser model. For disconnected installation, supply a local copy of that wheel after verifying the same digest and pre-stage all pinned packages. The raw scorer uses smaller blocks for elapsed-time headroom and rejects any incomplete projection. Timings will vary.

```bash
python3.12 -m venv /tmp/adbot-parser
export PARSER_PYTHON=/tmp/adbot-parser/bin/python
"$PARSER_PYTHON" -m pip install --only-binary=:all: -r "$d/parser-dependencies.txt"
"$PARSER_PYTHON" -m pip install --require-hashes --no-deps -r "$d/parser.lock"
"$PARSER_PYTHON" -m pip check
bash "$d/reproduce.sh" infer
```


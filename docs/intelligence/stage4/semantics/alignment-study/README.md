# Does lexical alignment recover missing functional equivalents?

**Rejected.** Four extra offline encoders missed the paraphrase gate on the newly retired development panel. This experiment did not use the sealed acceptance population. No alignment model, coefficient or dependence on these assets was added to the worker.

The [plan](PLAN.md) was frozen at `3bdbff702bd19e506b5c28a7f6b085656acfe614`. The four sets of encoder outputs were recorded before grading in `92e84ac37057b97f5d8c1bf79870f3b3d13a977b`. Reference `11015f2ed3d9f0a63a1f1e7f185f7372a018a094` ran with the generative provider disabled. See the [reference measurements](../attachment/README.md). All catalogs and objective IDs are retained by the [original split](../calibration-v4/PROTOCOL.md).

## Results

There were 1,393 semantic decisions over 960 distinct record signatures, 82 catalogs and 122 objectives, plus 129 unchanged literal decisions. We encoded the 1,041 exposed descriptions before joining outcomes. The base estimator produced feature vectors for 1,008 of them. Direct guards and decisions outside the estimator remain in every denominator. The panel labeled `blind` here has already been used in development.

| Encoder | CPU s | Wall s | Peak RSS KiB | Median / p95 ms | Best Newdev paraphrases of 44 in full / panel / catalog |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference, no extra encoder | — | — | — | — | 33 / 33 / 33 |
| all-MiniLM-L6-v2 | 12.66 | 18.45 | 133,184 | 9.21 / 43.61 | 33 / 33 / 33 |
| paraphrase-MiniLM-L6-v2 | 13.00 | 20.49 | 129,172 | 10.37 / 52.64 | 34 / 33 / 33 |
| all-mpnet-base-v2 | 79.93 | 133.93 | 380,104 | 72.34 / 323.19 | 33 / 33 / 33 |
| bge-small-en-v1.5 | 64.04 | 137.32 | 444,504 | 82.12 / 370.87 | 33 / 33 / 33 |

Each row is one separately timed encoder process pinned to a CPU, using 2,685 encoded texts, 39,068 tokens and 2,520 cached inputs. Peak process memory includes interpreter and initialization. Latency describes a single record after initialization on a shared machine. These figures exclude the two NLI classifiers. The highest recall per column is an exploratory upper bound among nine alternatives, with no candidate selection across columns. All 36 variants fell short of 36/44 even before checking the remaining gates. The full paraphrase-MiniLM cosine refit recovered one extra example and reached .9345 macro F1 here. It also lost precision and paraphrase recall across the four development panels and reduced challenge F1.

There were no cloud calls. Fits used a complete history, then excluded a whole panel or a whole catalog per refit. The first scoring invocation stopped on an inconsistent prior-label mask before producing grades. The corrected mask uses exactly the observations with reference features. The full fit must reproduce the historical coefficients and observed decisions before any variant is graded.

## Reproduction

Use Linux, Python 3.12, Git with the study history and the pinned backend and semantic requirements. Run from the root. For a quick offline regrade, the release files and numerical records suffice.

```bash
study=docs/intelligence/stage4/semantics/alignment-study
bash "$study/reproduce.sh" verify
```

The optional first command below is the only network step. It stages the versions pinned in [assets.json](assets.json) under an operator-controlled directory and verifies all eight files. Each published revision declares Apache 2.0 or MIT as recorded there. The second command uses only local inputs and creates fresh outputs in an empty directory.

```bash
python -IB "$study/alignment.py" install --root /opt/adbot-alignment
bash "$study/reproduce.sh" replay "$(mktemp -d)" /opt/adbot-alignment
```

[manifest.json](results/manifest.json) records the reference decisions, labels and order. [transfer.json](results/transfer.json) stores every alternative as changes to those reference decisions plus all failed checks and panel scores. The other files in [results](results/) preserve individual measurements and resource totals. One cached-use record is one call avoided, independent of its role. The runner compares the decision reports byte for byte. Native execution times and platform-specific floating point scores can vary.

# Do high-confidence decisions transfer?

**Keep the abstention policy experimental.** With the complete request, the long panel had 36 fewer unsupported matches and three fewer unsupported nonmatches. The policy also withheld 90 correct decisions. Only 167 of 338 determinate examples still received the right definite answer. A high winning softmax score did not establish a correspondingly high probability of correctness.

[Protocol](PROTOCOL.md) frozen at `42d0a68552a56a362ce8bd05af60ccd55d0ea81a`. [Executable](selective.py) frozen at `3f7e4c9975cabb1dea76dd8cc6e32ac7edd5d0f7` before this comparison. [Machine-readable report](role-objective.json) includes paired predictions in original receipt order, per-objective F1, confusion matrices, catalog bootstrap and Wilson intervals, selection folds, and input receipt digests. No model weights were updated. All panels are previously released development material.

## Cutoffs

All 24 validation catalogs contributed to each cutoff. Each arm uses its previously selected epoch 4. Role thresholds were 0.95 for matches and 0.80 for nonmatches. Full-request thresholds were 0.95 and 0.75. Omitting a single catalog yielded the same pair in 18 of 24 role fits and 12 of 24 full-request fits. The 567-example validation score in the JSON uses these leave-one-out fits. The 390 long judgments and 232 controls use the full validation fit. No diagnostic labels select the cutoffs.

## Transfer

Each cell gives the original decision rule followed by the selective rule on the same checkpoint. Coverage counts any definite decision on known cases. Utility counts only correct definite decisions on known cases. Unsupported assertions include definite answers to ambiguous cases. Match precision counts correct matches divided by all asserted matches.

| Panel and input | Balanced macro F1 | Match precision | Known coverage | Known utility | Unsupported match / nonmatch | Correct unknown |
|---|---:|---:|---:|---:|---:|---:|
| Long, role | .7257 → .6147 | 114/168 → 73/87 | 311 → 204 of 338 | 243 → 175 of 338 | 54 / 30 → 14 / 20 | 36 → 47 of 52 |
| Long, full request | .7688 → .6007 | 130/178 → 75/87 | 313 → 189 of 338 | 257 → 167 of 338 | 48 / 18 → 12 / 15 | 42 → 47 of 52 |
| Controls, role | .7645 → .6914 | 66/89 → 49/53 | 192 → 144 of 205 | 164 → 137 of 205 | 23 / 8 → 4 / 4 | 24 → 26 of 27 |
| Controls, full request | .8258 → .7289 | 75/104 → 56/64 | 200 → 153 of 205 | 171 → 144 of 205 | 29 / 4 → 8 / 2 | 23 → 26 of 27 |

For the full request on the long panel, precision rose from 73.0% to 86.2% (selective 95% Wilson interval 77.4–91.9%). Paraphrase recall fell from 42/50 to 24/50. The 95% catalog bootstrap interval for balanced macro F1 shifted from .7087–.8200 to .5504–.6486. The prior grader weights each objective equally and averages match and nonmatch F1 within objectives. These intervals describe the observed panel. They omit model-training and cutoff-selection variation. Decisions on the same catalog can be correlated.

## Replay

Use the parent offline study's grading environment with NumPy, backend dependencies and pytest. Run from this folder with the parent raw receipts in place. The grader reads local files only. It verifies parent input digests, item ordering, selected epochs and exact baseline grades. No inference assets, generative providers or network are needed. Use a fresh output file for comparison.

```sh
python -B -m pytest -q -p no:cacheprovider test_selective.py
python -IB selective.py ../raw/role.json ../raw/objective.json > replay.json
cmp role-objective.json replay.json
```

For subsequent saved arms use `python -IB selective.py ../raw/augmented.json ../raw/joint.json` with the same frozen scorer. The policy can only withhold decisions, so it cannot recover missing evidence, correct a mistaken classification to its opposite or improve recall of a definite class. There is no deployment or promotion recommendation.

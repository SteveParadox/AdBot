# Blind evidence review

I reviewed all 900 rows of `training.jsonl` in the supplied order from 13:47:52 to 13:50:25 UTC on 2026-12-27, using the session clock. I was the sole AI annotator. I read each objective, entity, and attributed passage in batches of 50, entered judgments in groups of ten, then reread borderline cases and checked the entries grouped by verdict. Scripts displayed the rows, recorded my decisions, and checked their alignment and file format. I used no upstream labels, assignment, model outputs, generated decision rules, or outside sources.

Each line of `verdicts.txt` corresponds to the same one-based input row. I used `m` for current support of all requirements along at least one allowed path, `n` for evidence ruling out each path, and `u` for unresolved cases, including omissions and unreconciled contradictions. I accepted clear paraphrases, named third-party evidence, and straightforward unit and price calculations. The file contains 300 matches, 303 nonmatches, and 297 unknowns.

These are first-pass judgments and have no independent adjudication. Borderline decisions include row 30, where permission alone leaves actual conversion unknown, and row 661, where the station is described as empty, excluding a current library. In row 525 I read removal of most caffeine as leaving some caffeine. In row 785 I included the mandatory supplies charge in the daily total, since the listed family price only addressed meals separately.

## SHA-256

```
e41bf5c72fe63c84aaed6f37d3cf85e8418c64f8a4558715158b4e5f94c96250  training.jsonl
b25c797dd9ba70842cd33508c192fb123571f8d3b0af8347241ef2752d97f4e5  verdicts.txt
```

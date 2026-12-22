# Scope of claims in offline classification

**Keep #40 open.** This experimental branch preserves the original directory cases but has insufficient semantic coverage. The revised guard reduces unsupported matches by withholding many correct decisions. None of the results here are a fresh acceptance pass.

## Revisions and decision rule

The base is #40 at `ef2bbc8d83de8e76cb912657e1586ba64bee4df0`. The base's [transfer study](../transfer-v12/README.md) supplies the original v12 comparison. There are no site selectors, product synonyms, answer lookups or changes to the original directory objective. Exact label and tag operations remain distinct. Optional installed NLI is separate from generation and from deterministic classification.

* [v16](v16/scores.json), `5a49f02be1841cef673221f3458b83e3a97dab22`, reconciled the full objective with checks of the speaker and scope of an adverse clause. Review a shorter assertion only alongside the full record. An auxiliary sentence cannot independently prove a match.
* [v17](v17-directory.json), `ca585ccd6ef244353cedc9c84099168d2d93a27a`, tightened attribution of the role to the current offering. All six original cases passed with installed classifiers.
* [v18](v18/scores.json), `320d3e344b3476dc29a0e1ce1e86c2a446f77d35`, distinguished offers under development and repeated unrelated descriptions. Independent reviewers found that a different noun in an account of a dispute could mask a conflict about a qualifying property.
* Rejected v19, `b8d48e1516d7a4bbec684a099bd7b86f5d71ae28`, tried to accept an isolated identity alongside a future project with no shared terms. It passed 771 focused tests but produced eight unsupported matches on 12 additional controls. A prototype or paraphrased product can still refer to the same object. The evaluation history retains this experiment. Its project exception is absent from v20.
* [v20](v20/scores.json), `ca02c500663fb46e6fa5f1d0ddfb7a916ce8ff87`, starts from v18. Keep unresolved contrasts, references and disputed properties of an identified object as counterevidence. Reassess every affected clause, including when separate status sentences intervene. Invalidate old decision versions while retaining observations and previous resource charges. The matcher still cannot reliably establish whether two differently worded activities refer to the same thing.

## Observations

| Released panel | v12 correct | v16 | v18 | v20 | v20 three-class F1 | v20 false matches |
|---|---:|---:|---:|---:|---:|---:|
| First 120 | 76 | 73 | 77 | 77 | 0.6100 | 3 |
| Challenge 96 | 67 | 67 | 67 | 67 | 0.6675 | 0 |
| Replica 72 | 41 | 41 | 41 | 41 | 0.4727 | 2 |
| Long 390 | 246 | 247 | 249 | 249 | 0.5820 | 13 |

The long panel's original balanced F1 went from 0.6068 to 0.6143. There were 55 false exclusions in both versions. Literal judgments remained 120/120. V20 used 1,683 local sequence pairs, 105,441 tokens and 223,622 CPU ms over 362.86 elapsed seconds for the long run including literal checks. These are local encoder units. They are separate from provider tokens. Raw receipts include the full per-panel usage and scoring details. Timing on the shared host is descriptive.

The [independent scope review](../scope-review/README.md) contains sequentially exposed diagnostics. Read the panels separately. In installed mode the initial 32 cases went from 18 to 23 to 19 correct across v18, v19 and v20. The next 16 went from 6 to 12 to 10. The final 12 went from 8 to 4 to 10. Across all 60, v20 correctly withheld all 36 unknowns but recovered just 3/23 expected matches and missed 21 determinate decisions. V18 made 14 unsupported inclusions, v19 made eight and v20 made zero. With assets disabled, v20 recovered only 2/23 matches. [Regraded counts](scope.json) include both settings. Zero observed errors of one kind does not establish a zero population rate.

[Original workflow observations](v20-directory.json) were gathered with the unchanged tests, testsupport and fixture from `ff02191853056399a96a5e8b033ed2bd6a4c2821`. Normal traversal, interruption, rankings and reload each verified exactly 23 matches among 119 records. The cycle ended incomplete at 105 records and the short run at 30. All six assertions passed. Generative calls and tokens were zero. The installed semantic assets are required for this result.

## Reproduction

Use a full Git checkout with the commits above, a second clean checkout of #42 at `1fecd61f5df69a8c1fd76c034fffd0c7de750781`, and the installed semantic environment from the [base instructions](../transfer-v12/README.md). Use CPython 3.12, repository backend and test dependencies, the pinned optional assets and Playwright Chromium. Keep ports 8765 and 8766 free. Run from a new output folder with REPO and ARCHIVE set to absolute paths.

```sh
study="$REPO/docs/intelligence/stage4/semantics/transfer-v20"
bash "$study/replay.sh" "$REPO" "$ARCHIVE"
python -B "$study/scope_grade.py" | diff - "$study/scope.json"
python -B "$study/compare.py" "$study/v20" --long-root "$ARCHIVE/docs/intelligence/stage4/semantics/released-longcatalog" | diff - "$study/v20/scores.json"
```

For the scope classifications use the [review replay procedure](../scope-review/README.md) at the exact application revisions, adding `supplement` as the third input. Preserve the supplied records and ordering. To rerun the 773 focused tests use the following from the v20 backend in Bash.

```sh
python -m pytest -q tests/test_{discourse*,disputed*,membership*,offline*,record_qualifiers,unseen_category_transfer,classification*}.py -m 'not browser' --tb=short
```

The original fixtures are a compatibility check. Generalization, independent review of a future integrated runtime, broader engineering gates and a fresh unseen evaluation remain required.

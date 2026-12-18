# Focused identity regression replay

Run this after the full `da8943922551d434c62a77efc3579a8b11777217` comparison. This separate revision checks merchant scope, product identity, conflicting restrictions and memory. It deliberately excludes most unrelated price, stock, shipping and measurement questions. No primary estimate for the full benchmark can be drawn from this selected subset.

The [30 final requests](focus.txt) include 26 distinct identifiers and four prose repeats. S01–S08 isolate product models and seller identity. S15, S16, S41–S43, T19, T20, X05 and X07 inspect brand and manufacturer restrictions, including the case of two models from a single brand. X16–X18 check the same-model relation and seller uniqueness. X21, X22 and X24 check inherited exclusions against an exact and prefix-sharing brand. S20, S21 and S40 check unrelated goods, including a budget-only revision. The four prose repeats cover the original memory controls. All test labels and proposal strategies remain fixed. [Scoring](focus_grade.py) selects the corresponding existing label rows after execution and uses the original grader. A dry check on the published `b898c59` archive reproduced its labels before the new application trial.

The [diagnostics](focus_probes.py) rerun the earlier eight merchant cases, the eight conjunction cases, the same-model crossover, both capped-answer probes, all 18 paired memory questions at the two context limits and the same-owner probes for both proposal formats. Each name or credit decision is reviewed separately from complete versus partial status. The source and submitted-query projections are compared with the full reference archive for the merchant and same-model diagnostics. A protected abstention missing eligible items does not establish complete evidence coverage.

There are 108 worker jobs. Thirty final requests need five preparation jobs. The same-owner controls add 18 jobs, both history groups add 36, the two merchant sets add 16, the crossover adds one and the capped controls add two. The history probes and diagnostic replays overlap the original requests. Do not pool them as independent samples.

Use the existing [test environment](scope-replay.md), an absolute path to the target checkout in `tree` and a clean output folder. Run from this directory.

```sh
out=$(mktemp -d)
bash focus.sh "$tree" "$out"
```

The optional third argument is an absolute path to a local process monitor invoked as `python monitor slug command ...`. Its sole purpose in the archived run is to record command return codes, timestamps, CPU, child peak RSS, elapsed time and application revision. The script always runs serially at nice 14. Each writer refuses to replace raw worker rows. The offline regrade uses the two final Python commands below.

```sh
python -IB focus_grade.py retest-da89439 "$out"
python -IB focus_probes.py retest-da89439 "$out"
```

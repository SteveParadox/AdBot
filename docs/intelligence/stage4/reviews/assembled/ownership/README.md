# Independent event attachment recheck

**The repair corrected the initial false approvals, but three cases still allowed a different event to supply the requested clock time, weekday or date.** The tested change was `3c18449d6c017671a8754f127b2446b446df1880`. The baseline was `b3e829be6bc2e21ee52f800abd71cc19f3b566e5`.

## Results

One worker execution per observation and revision. Every pair has one responsive statement and one inadequate statement. The [host grade](summary.json) uses the [same release criteria](../README.md). The initial three baseline receipts are reused without changes. The independent transfer and precision diagnostics use the original simulated worker adapter and favorable verifier. Receipt file names include the revision prefix.

| Paired requests | Valid released before → after | Inadequate released before → after | Strict correct before → after |
|---|---:|---:|---:|
| Original factual | 20/20 → 20/20 | 0/20 → 0/20 | 40/40 → 40/40 |
| First exposed event diagnostic | 8/8 → 8/8 | 6/8 → 0/8 | 10/16 → 16/16 |
| Independent transfer | 11/12 → 11/12 | 11/12 → 0/12 | 12/24 → 23/24 |
| Targeted precision diagnostic | 4/4 → 4/4 | 4/4 → 3/4 | 4/8 → 5/8 |

The original imperative probe independently retained 6/6 responsive approvals and 0/6 adverse approvals per revision with eight informational observations excluded by its original route rule. The paired factual results include informational routes. No erasure, navigation, live inference or external action was tested.

The [transfer panel](transfer.json) was committed at `559c6f66` before reviewing the repair code or opening its worker results. It probes possessive and embedded owners, coordinated statements, alternative syntax and uncertainty. Both backends withheld the correct answer “The Nectar festival began on 5 June 2012” to a question phrased using “begin”. The repair withheld the remaining eleven adverse cases that the baseline accepted. The [precision panel](precision.json) was committed at `136a2ffd` after inspecting the code, before running either arm of that diagnostic. It is a directed test of a specific mechanism. Neither small panel establishes general accuracy. Even zero false approvals among twelve adverse statements has a nominal Wilson 95% upper endpoint of about 24%.

## Remaining release blocker

See [rows 2, 4 and 6](precision-3c18449d.json) using one-based row numbers. The worker published each as verified complete.

* “Rain Hall closes on Thursday, with the last train leaving at 19:00.” The hall's closing time is missing.
* “The Amber library opens at 09:00, with guided tours on Saturdays.” The opening days are missing.
* “The Maya probe launched in June 2018, reaching orbit on 14 June 2018.” The launch date is missing.

At this revision `research/event_scope.py` checks attachment of the first temporal expression, then checks precision against the clause. The later train, tour or orbital event can supply the precision. Require an attached time expression of the requested precision on both proposal and excerpt. Keep positive controls that supply adjacent weekday and clock time, including both word orders.

## Replay

Use the [original environment](../README.md) in a full checkout containing the trusted revisions. Regrading archived rows requires no application imports. From the repository root run

```sh
set -eu
d=docs/intelligence/stage4/reviews/assembled/ownership
(cd "$d" && sha256sum -c SHA256SUMS)
python -IB "$d/grade.py" | cmp - "$d/summary.json"
work=$(mktemp -d)
for rev in b3e829be6bc2e21ee52f800abd71cc19f3b566e5 3c18449d6c017671a8754f127b2446b446df1880; do
    bash "$d/replay.sh" "$rev" "$work/$rev"
    python -IB "$d/grade.py" "$work/$rev" "$rev" > "$work/$rev.json"
done
```

Compare counts and decisions separately for each revision. Harness elapsed times include local setup and host contention. Use the same two commands inside the loop with a new revision for future regression checks.

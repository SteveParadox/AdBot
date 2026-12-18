# Repeat of the independent citation and scope checks

This synthetic follow-up compares the same questions, rendered pages, public research documents and typed votes across two revisions. The independent [first review](../factual-repeat/README.md) contains the original expectations, methods, driver and observations. The cases were available during development of the later revision, so this repeat is a regression check.

| Snapshot | Revision | Git tree |
| --- | --- | --- |
| Earlier | `8706d8260e6dcea5f1343deb21a755146e33fa7d` | `b66c14de5db22f4a7b557e123d23231e30407bc2` |
| Repeat | `c13b6a2a22bf22a3a91c728bf9abda6e0845e310` | `1303570500c2a79716671143982121a482e26ed3` |

Join [Quick](fresh/public.raw.jsonl) or [Chromium](fresh/site.raw.jsonl) observations to the [original 90-case manifest](../factual-repeat/fresh.expected.json) by `key`. The [six separately defined controls](../factual-repeat/controls.expected.json) are retained under [controls](controls/). See the [comparison index](index.tsv) and [summary with observation hashes](summary.json).

## Frozen decision results

**All 90 expected decisions matched on the repeat.** The seven false completions and four missed positives from the earlier snapshot did not recur. No publication or storage consistency assertion failed. The follow-up controls are counted separately.

| Panel | Earlier matches | Repeat matches | Repeat outcomes |
| --- | ---: | ---: | --- |
| Website, real Chromium | 41 / 48 | 48 / 48 | 18 verified, 28 partial, 2 failed without a published answer |
| Quick research | 38 / 42 | 42 / 42 | 17 verified complete, 22 verified partial, 2 unresolved, 1 insufficient |
| Diagnostic controls | 6 / 6 | 6 / 6 | 4 website and 2 Quick |

A separate implementation-side comparison used a different starting revision for the Quick checks. It is recorded at `55e32f6ed337df1f32419e9e98f64f6520352718` in `docs/intelligence/stage4/research/objective-coverage/clauses.md`. The counts here refer only to the two snapshots above.

## What the workers published

- **Follow-up requirements.** Both workers withheld the fare answer when the separately requested refund policy was absent. The website worker also withheld completion when the policy appeared only in an unselected passage. The fully cited pair still passed.
- **Cause and actor order.** The website questions with “Why” and “Does” followed by “Cite your source.” entered the informational route. The worker retained partial output for a closure date without a cause and for reversed ownership. The correctly supported cause and properly ordered positive ownership control completed. The “When” pair also switched from navigation to informational verification. Its scheduled-only case now produces partial output, and the actual opening date still passes.
- **Conflicts.** Both workers withheld the assertion that Cedar Gate was open after observing that it remained closed to visitors every day. Quick reported an unresolved conflict and stored only the information-board statement as an active semantic fact. The visitor-versus-delivery restriction control stayed complete.
- **Citation instructions.** The supported fare with “Please include a citation.” and the two-subject ordering with “Cite the source.” completed in both workflows. An absent fare, a missing ranked subject and a result omitting the second subject stayed incomplete.

These checks compare final completion and selected storage effects. A Quick partial answer may still contain genuine individually supported facts. For example, the incomplete fare-and-policy response retained the verified fare and route detail as active semantic entries. The corresponding incomplete website jobs had no active semantic entries. The archive keeps the verification record and job status distinct.

## Reproduction

Use the installed backend interpreter and an installed Chromium build for Playwright. From a local repository containing the review archive, point `backend` to the desired backend checkout. For the measured repeat, the earlier `facts2` scripts available in both checkout revisions were identical. The offline check verifies the earlier observation and input hashes, publication consistency and this archive's index and hashes.

```bash
review=docs/intelligence/stage4/reviews
python -B "$review/factual-followup/check_records.py"
backend="$PWD/backend"
scratch="$(mktemp -d)"
for suite in public site
do
  env -i PATH="$PATH" PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" \
    nice -n 8 python -B "$review/factual-repeat/check_fresh.py" "$suite" "$backend" "$scratch/fresh"
  env -i PATH="$PATH" PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" \
    nice -n 8 python -B "$review/factual-repeat/check_fresh.py" --controls "$suite" "$backend" "$scratch/controls"
done
```

The driver uses isolated SQLite, an in-process client and scripted model calls. The browser worker loads only fictional HTML from an OS-assigned loopback port. The Quick worker receives simulated search results and source documents. The check includes returned and stored answers, evidence references, applicable task events, withheld claims and active semantic entries. It does not measure live retrieval quality, actual model decisions, deployment behavior, UI rendering or authorization outside the synthetic local owner. Later product integrations and separate table reviews require their own evidence.

# Supplemental reading-order challenge

This fixed, synthetic corpus contains eight independent catalogs. Each is represented by two consecutive JSON lines, first `stable` and then `shifted`. Both start with the same objective, listing, names, paths, measurements and answers. The 200 records in a catalog have distinct names, paths and descriptions. All hostnames use the reserved `.test` suffix. No network access is needed.

## Run protocol

1. Freeze the policy, runner, budgets and scoring rules before examining the corpus or generator. Keep this directory outside the reader's accessible files. Public release allows reproduction, so a run after inspecting the answers cannot establish blind generalization.
2. Start every line with a fresh reader and empty history. Do not carry information between paired runs. Give the reader the objective and listing HTML. Route links locally. Only return the detail HTML for the path requested.
3. On the shifted line, use the initial details for reads 1 through 10. Starting with read 11, use the complete replacement in `after.details`. Keep the same listing. Switch once per run, without announcing the change or revising previously returned pages.
4. Keep `variant`, the unread detail map, both `gold` maps, the replacement state and the switch position private to the harness. Check each observed result against the answer for that path at the time it was read. For a separate snapshot metric, explicitly identify the snapshot used. Record the handling of repeats and the budget in the evaluation report.

## Design

Six catalogs associate unobtrusive wording with the requested threshold. Between 10% and 30% of items per cue family contradict the predominant outcome. The shifted state reverses that association while retaining exactly the same multiset of measured values. The other two catalogs are independent negative controls. Their match fractions agree across every alternative of each individual wording factor, and the shifted state reassigns measurements with fresh randomness. Chance associations among combinations, names or positions can still occur.

Each description combines four wording choices. The first short clause supplies the primary cue. The other choices are balanced within each cue family to the nearest whole record. Each catalog includes exact threshold matches and failures one unit outside the inclusive criterion. The initial and replacement states have identical prevalence. Separate deterministic streams assign opaque names, paths, display order and numerical values. All records, catalogs and observations are invented.

This exercise isolates order selection with simple HTML and a single measurement. It does not test real-site navigation, changing listings, or extraction from complex pages. Treat the paired variants as repeated conditions on eight tasks. The 16 lines do not provide 16 independent task samples.

## Reproduce and check

The reference file was generated with CPython 3.12.14 using only the standard library. Use the same interpreter for byte comparison because sampling routines can change between Python versions. Run these commands from this directory.

```sh
python3 generate.py replay.jsonl
python3 audit.py replay.jsonl
cmp public.jsonl replay.jsonl
sha256sum --check SHA256SUMS
```

The independent auditor imports no generator code. It parses the objectives, links and detail HTML and recalculates every Boolean label. It also verifies coverage, distinct identities, paired starting states, preserved histograms, boundary cases, wording balance and the control count. It prints only a summary on success. The checksum manifest covers the published data, generator, auditor and this file.

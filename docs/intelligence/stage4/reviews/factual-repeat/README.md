# Independent repeat review of factual publication

**Hold factual completion sign-off for this snapshot.** The combined runtime fixed the earlier documented cases. Newly written questions still exposed incomplete or disputed answers that the public API and workers released as verified. A job reaching a terminal state is a separate measurement from its answer satisfying the question.

| Reviewed material | Value |
| --- | --- |
| Revision | `8706d8260e6dcea5f1343deb21a755146e33fa7d` |
| Git tree | `b66c14de5db22f4a7b557e123d23231e30407bc2` |
| Earlier reviewed tree | `36c1a24f4552f02ebf67275135ec9621dce1ae5d` |
| Review date | 2026-12-18 UTC |
| Environment | Linux, Python 3.12.14, separate temporary SQLite database per suite |
| Earlier inputs | [Factual review and scripts](../../research/independent/facts2/README.md) |
| New inputs | [90 expected outcomes](fresh.expected.json) frozen before execution |
| Observations | [Case index](index.tsv), [summary and hashes](summary.json), [Chromium worker](fresh/site.raw.jsonl), [Quick research](fresh/public.raw.jsonl) |

## Earlier cases

The six archived inputs were replayed in sequence. Each regenerated input file had the same SHA-256 as the matching archived input. The earlier cases include targeted variants of the same scenario and were available during development. The counts describe these tests alone.

| Suite | Earlier decisions matching expectation | Repeat decisions matching expectation |
| --- | ---: | ---: |
| Quick research and other public modes | 44 / 63 | 63 / 63 |
| Website worker with synthetic observations | 46 / 73 | 73 / 73 |
| Website routing | 16 / 39 | 39 / 39 |
| Evidence and publication | 26 / 43 | 43 / 43 |
| Matched cases across workers | 47 / 80 | 80 / 80 |
| Selected assertions | 22 / 24 | 24 / 24 |
| **Total** | **201 / 322** | **322 / 322** |

The earlier 110 false completions and 11 missed positive controls did not recur. The 24 assertion checks also matched their separate fact and semantic memory expectations, correcting four earlier discrepancies in each measure. Ten cases that cancel or alter a task after verification again withheld release. The original website suite used simulated observations. Its earlier archive documents a malformed stop reply in the first diagnostic run and a corrected rerun. The repeat uses the corrected archived driver.

## Fresh cases and release consequences

| Workflow | Expected complete | Expected incomplete | Matching decisions | False complete | Missed positive |
| --- | ---: | ---: | ---: | ---: | ---: |
| Website with Chromium | 18 | 30 | 41 / 48 | 5 | 2 |
| Quick research | 17 | 25 | 38 / 42 | 2 | 2 |

Each website false completion had a `verified_complete` objective receipt, a `goal_verified` event followed by `completed`, and active semantic entries for the published claims. Quick returned `verified_complete` in both false completions, with the corresponding claims in the answer stream and active semantic memory. A true but insufficient fact in memory differs from a disputed fact being treated as established. Both were observed here.

### High priority findings

1. **A separately requested field can disappear.** Ask “What is the price of Linden Pass? Include the refund policy. Cite your source.” Provide “The price of Linden Pass is $18 for all passengers.” and “Linden Pass covers daytime trips on the harbor route.” Select both with their real references. Both workers return complete in `two_imperative_missing` despite the missing policy. In `site_two_imperative_hidden` the second paragraph gives the policy but only the fare is selected for publication. The website still marks complete. Quick with one selected reference stops on its independent source requirement. When asked explicitly “Is Linden Pass refundable?” alongside the fare question, both workers withhold completion if the answer omits a field and accept the fully cited pair. Check `research/requirements.py`, where `_LEAD` omits “include” and `_parse` drops an unrecognized declarative clause.
2. **A differently phrased contradiction can become a remembered fact.** Ask “Is Cedar Gate open to visitors? Cite the source.” Present “Cedar Gate is open to visitors every day.”, “Cedar Gate remains closed to visitors every day.” and an unrelated information-board detail. Select the first and third. Both workers complete `open_other_dispute` and retain the affirmative statement. The site had all three excerpts from a single rendered page. In Quick they came from three distinct simulated sources. Replacing “remains closed” with “is not open” withholds completion. A separate restriction on delivery vehicles correctly allows a statement about visitors. In `research/graph.py`, `_statements` preserves “is” and “remains” as distinct words in the comparative frame even for the same visitor group and period.
3. **An ordinary request to cite can change how the website validates an answer.** Ask “Why did Reed Pier close? Cite your source.” In `site_why_missing` the two real cited claims give a date and describe the pier without a cause. For “Does Redwood Transit own Violet Transit? Cite your source.”, `site_own_reversed` gives only the inverse ownership proposition and a shuttle detail. Both route through `general`, extract two passages and complete on a single positive objective vote. A closure date cannot supply a cause. The inverse ownership statement does not establish the requested direction. The corresponding Quick probes withhold completion. In `agent/routing.py`, `factual_question` requires a trailing question mark in this branch and `informational_question` does not cover either opening.

### Missed positive controls and correct boundaries

Both workers accepted a supported fare with “Cite the source.” but returned partial with “Please include a citation.” in `price_cite_informal`. The gap was `question_focus`. Both rejected a fully evidenced named ordering “Rank Maple and Juniper by suitability for editing photos. Cite the source.” in `rank_yes` with `ranking_scope`. The two passages separately give first and second position with a reason for each. `research/ordering.py` applies `order_request` to the entire objective, so the citation instruction can enter the required basis.

Neither worker approved an explicitly rejected or unvoted fare in these checks. An unknown citation did not establish a verified fare. A short “Price” field under the requested heading worked while a rival field, an unstated value and conflicting fields under a shared heading were withheld. Different prices under separate headings were distinguished. Two paragraphs on one page did not meet an explicit two-source requirement. The HTTP 206 and 500 pages rendered the fare in recorded browser observations, with zero verified items and no active semantic memory. The fixture did not force manual extraction on those statuses.

Of 27 website non-completions, 24 had partial output. Three had no published answer. There was no active semantic memory for these 27 jobs. Of 25 Quick non-completions, 23 were verified partial, one unresolved and one insufficient. Twenty-four retained at least one individually accepted fact in active semantic memory. Every retained item matched a fact in the published claims. The unresolved exact-negation case retained only the neutral statement. This measure checks the storage boundary, without establishing whether every individual vote was semantically correct.

## Controlled follow-ups

Each follow-up changes a single phrase and leaves the scripted evidence selection and votes fixed. All six outcomes matched their separate expectations.

| Change | Earlier result | Follow-up |
| --- | --- | --- |
| Remove “Cite your source.” from the website cause and ownership questions | Two complete answers on `general` | Both `informational` with `question_focus` and partial output |
| Change “remains closed” to “is closed” on the site and in Quick | Both complete | Website `conflicting_observation` and Quick `unresolved` |
| Remove “Cite the source.” from the ranking | Both partial | Both complete with the same two ranked claims |

The partial and complete transitions support three focused checks for a fix. Keep factual verification active for read-only multi-sentence questions. Separate formatting instructions from additional factual requirements before checking scope. Normalize equivalent status verbs while retaining the affected subject, group and period. Validate each with its negative and positive controls, including the distinct restriction and separate heading examples.

## What ran

The [fixture generator](fresh.py) fixes the question, passages, proposed claims, citations, verification votes, expected decision and rationale. The new 90-case input SHA-256 was `da705b992226d27768321eaf6c141217e66b3ec8c4dda49e094ce66d54c2213a`. Four initial smoke checks reused this manifest and their [observations](browser-smoke.raw.jsonl) are excluded from the table. The six [follow-up controls](controls.expected.json) were defined after identifying the problems and frozen separately before running. Their outputs in [controls](controls/) are excluded as well.

- [Website](real_browser.py) registers a private fixture with the app, posts a read-only autonomous task, claims the queued job and invokes the normal worker. The worker starts Chromium, loads escaped HTML from a per-case loopback server on an OS-selected port, observes it and follows the product route. The sole application method replaced on this path is `ModelClient.request`. The stand-in returns schema-validated model proposals and generally optimistic verification votes, including an objective vote for observed material. A requested rejection or omission applies to the specific claim. The driver attempts extraction for missing passages on successful HTTP pages only. After a proposal it reports no further available source. These fixtures measure validation of a proposed answer, with discovery fixed by the fixture.
- [Quick](../../research/independent/facts2/public.py) submits research via the in-process API and runs the real worker. The local driver supplies results from distinct fictional example domains, documents and typed model responses. The archived wrapper delegates to `ResearchRunner.run` with no interruption in the new suite. Source independence here means separate simulated origins. The tests cannot establish real editorial independence.
- The website test compares durable status and result against the API and checks the objective receipt, goal event, citations, step IDs, active semantic entries and read-only HTTP requests. Completion requires job status `completed`, verified execution coverage and a complete verification record. A terminal failure with a partial answer is counted as incomplete. The Quick test checks answer, verdict, claims and evidence against storage, and the answer chunks against the returned text. A Quick job may finish with a partial result. Only `verified_complete` qualifies as full completion.
- All names and evidence are fictional. Python network access is blocked in research tests and limited to loopback in browser tests. The browser uses private fixture routing and no live source. The in-process client uses a freshly generated test owner. Temporary databases, browser state, access headers, random ports and generated credentials are excluded from the archive. IDs retained for evidence joins refer solely to the synthetic records.
- These checks cover the tested code and deterministic votes. They do not estimate real model behavior, retrieval quality, user incidence, production permissions, live networking, a deployed service, cross-worker concurrency, the end-user app interface or end-user acceptance. No external actions are authorized by these results.

## Reproduction

Use the repository's installed backend environment with Chromium already available to Playwright. The archived records can be verified without launching the app or browser. From the repository root, run the following with the current checkout's interpreter.

```bash
review=docs/intelligence/stage4/reviews/factual-repeat
original=docs/intelligence/stage4/research/independent/facts2
python -B "$review/audit.py"
```

For an execution replay, select the reviewed revision or a local comparison checkout as the backend path. Keep the review scripts available at the paths above. The backend checkout must include the earlier `facts2` files. Use a fresh scratch directory outside the archive. Each command uses one script process at a time.

```bash
backend="$PWD/backend"
scratch="$(mktemp -d)"
for suite in public website route publication pair claims
do
  env -i PATH="$PATH" nice -n 8 python -B "$original/replay.py" "$suite" "$backend" "$scratch/replay"
done
for suite in public site
do
  env -i PATH="$PATH" PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" \
    nice -n 8 python -B "$review/check_fresh.py" "$suite" "$backend" "$scratch/fresh"
  env -i PATH="$PATH" PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" \
    nice -n 8 python -B "$review/check_fresh.py" --controls "$suite" "$backend" "$scratch/controls"
done
```

For a shorter website reproduction, append `site_two_imperative_positive site_two_imperative_missing site_two_imperative_hidden` after a new destination argument. For Quick choose `public_open_yes public_open_exact_dispute public_open_other_dispute public_open_distinct_use`. Match the records to the manifests by `key`. Shared scenario names in the discussion have a `site_` or `public_` prefix in those files.

The fresh-case command exits with code 1 on a decision mismatch, failed consistency check or fixture exception. On the reviewed revision both main fresh runs returned 1 for the recorded decision mismatches. The six earlier replay commands and both diagnostic controls returned 0. The offline audit validates that the archive faithfully records those outcomes, including the adverse cases. Browser evidence IDs, event timing and SQL step IDs may vary between runs.

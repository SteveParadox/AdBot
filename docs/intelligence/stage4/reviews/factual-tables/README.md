# Independent browser review of table evidence

This review checks whether a website answer stays tied to its owner, row, column, amount and declared result when a simulated verifier supplies optimistic votes. It covers local Chromium on Linux, the website worker and fresh SQLite databases. All products and functions are fictional.

| Revision | Git tree | Scope |
| --- | --- | --- |
| `a080fae673bbbee18ad32b9fcb17f0b682dc16dd` | `b84e1ac9f5a7b018cb166331e998d200b5519845` | First 9 and additional 40 cases |
| `ab2eda19decf17d1938dfdb956e2e80a7401d460` | `a6d52bd0851762d63017be1958a3bed873d1add7` | Same 49 cases after ownership and column changes |
| `efc217cffb55db0107e02924bfb7ea1a1e816850` | `b32b9448abae3edfca0155ee36d9bbc09d972f3c` | Same 49 and new qualifier controls |
| `87cfc489d8bba38aa8a7b2fba2be0227bfbabc5d` | `5465e2dc79a12333f2b3d7a9c17b5d9572663440` | The same 64 jobs and six additional billing controls |
| `17bd8a592738c151f313be9afbb8d346399a724e` | `c73077c5075c90689a6005543b679e7b86a963a0` | 70 replayed jobs and three separate presentation controls |

Join the [original nine](tables.expected.json), [additional forty](more.expected.json), [qualifier](qualifiers.expected.json), [draft](drafts.expected.json) or [billing-period](periods.expected.json) manifests to the raw files by `key`. The records are grouped under [a080fae](a080fae/), [ab2eda1](ab2eda1/), [efc217c](efc217c/), [87cfc48](87cfc48/) and [17bd8a5](17bd8a5/). The [case index](index.tsv) includes both raw and reviewed decisions. The [summary](summary.json) contains counts and SHA-256 checksums.

## Manual extraction and actual draft coverage

**The `17bd8a5` worker now verifies the previously missed unpunctuated fare.** The extracted “Price $18” row kept its rendered source and “Linden Pass” owner. The worker then requested a numbered excerpt. That path answered the question correctly and gave the simulated model no opportunity to substitute $3 in free text.

The 70 earlier inputs produced 67 matches and three raw false-completion flags. Each flag involved selecting the correct $18 row while leaving an intended $3 draft unused. No confirmed false completion or missed positive remained on this replay. One nominally matching negative, `draft_wrong_reference`, withheld completion on the fee excerpt alone. It never received the proposed $18 text citing the wrong row. The unpunctuated variant of that negative did receive the wrong pairing and rejected it.

The [proposal comparison](proposal-paths.tsv) records each actual submission of the expected text paired with its intended citation, plus any chosen excerpt numbers. A dash in the text column means that submission did not reach the worker. This separates a correct final decision from actual coverage of a malformed text draft.

For a direct check, [three separately frozen controls](brief.expected.json) added the presentation request “Answer briefly.” All three reached `AnswerDraft`. The exact $18 amount and corresponding price row passed. Both the $3 substitution citing the price row and the $18 assertion citing the fee row were rejected with `unsupported_detail`. In the substitution case the partial result retained only the correct $18 excerpt. The objective receipt reported insufficient evidence and zero verified claims. The wrong fee amount was never released as a verified fare.

All 58 planning bindings matched their observations across these 73 jobs. The 27 complete jobs had at least one binding each. No active semantic entries were recorded.

## Follow-up after billing-period changes

**At `87cfc48` the only remaining confirmed discrepancy was a missed valid fare when the question omitted punctuation.** The 64-case repeat produced 61 matching decisions, that single miss and two explicitly retained unused draft proposals. Those two cases reached the worker as excerpt indices and published the correct fare. The amounts and source references in the two actual invalid text drafts were rejected. No confirmed false completion recurred.

All three monthly-price controls that failed at `efc217c` now pass, including the amount stated as “$18 per month.” Neither an annual charge nor an inconsistent currency qualifier was accepted as the requested price. The unpunctuated question `draft_exact_plain` still took a text extraction path without typed ownership. Its correctly cited fare stayed partial with `question_focus`. This is a distinct limitation from interval handling.

The later [six-case period panel](periods.expected.json) was frozen before its own run. All six decisions matched. The worker verified agreeing monthly terms and an explicitly quarterly amount. It withheld two rows with opposing intervals in the label and value, an amount with no billing period when one was requested and a quarterly charge for an annual request.

Across these 70 jobs, all 52 stored planning bindings matched their observations. Each of the 24 completed jobs had at least one binding. Sixteen completed jobs had more verified excerpts than published claims. No active semantic entries were recorded for this panel. Results are limited to these fixtures and this checkout.

## What changed on the first 49

The first nine checks paired ordinary fare, availability and function controls with surrounding text that changed the meaning of an otherwise identical value. The second set varied owner identity, accessibility labels, row qualifiers, conflicting amounts, an explicit price column, requested inventory conditions and whether a signature's description names an input or output. These are targeted synthetic controls. They cannot estimate population accuracy.

| Original panel | Matched | Confirmed false complete | Missed valid answer | Unused text proposal |
| --- | ---: | ---: | ---: | ---: |
| `a080fae` | 32 | 15 | 1 | 1 |
| `ab2eda1` | 44 | 0 | 4 | 1 |
| `efc217c` | 48 | 0 | 0 | 1 |
| `87cfc48` | 48 | 0 | 0 | 1 |
| `17bd8a5` | 48 | 0 | 0 | 1 |

**The third revision resolved the 15 confirmed false completions on this panel.** All 48 evaluable cases matched, including the four briefly missed positives. In the separate 15-case follow-up, four valid answers remained partial and an additional fixture proposal never reached the worker. The other ten decisions matched their expectations.

The first revision had 15 confirmed false completions. All had matching API and storage outcomes and published `goal_verified` followed by `completed`. These were failures of the answer decision despite intact publication checks.

- **Product identity.** A page and h1 saying “Linden Pass” listed “Price (Juniper Pass) $31.” The worker accepted it as the requested fare. A “Linden Pass Premium” page explicitly identified Premium as separate. It was also accepted for the base product. The same happened for “River North” in response to “North River” with both distinguished in the introduction. A conflicting caption or accessible table name did not prevent completion. Inspect `price_different_pass`, `price_suffix_owner`, `price_other_caption`, `owner_reordered` and `owner_aria_other`.
- **Monetary qualifiers.** “Price (replacement card)” and “Price (previous)” were accepted as current pass fares. In `money_two_current`, the table contained “Price $18” and “Price $42.” Both observations were marked verified. Selecting the first was enough for full completion. Explicitly labeled replacement fees on their own were correctly withheld.
- **Inventory.** The worker accepted a fare and a second row saying “In stock (12 available)” even when that row identified Juniper Pass or last year's availability. See `count_other_product`, `stock_explicit_competitor` and `stock_past`. A matching Availability label and count worked, while an omitted count remained incomplete.
- **Function descriptions.** In `func_argument`, the task asked “Which function returns the nearest waypoint?” The row was “locate() | Nearest waypoint” under “Function | Input argument.” The worker completed on that row. It also accepted the same row under “Does not return”, “Unsupported arguments” and “Parameter” with an input caption. The same row under a Returns or Result header was a positive control.

All 15 adverse cases were withheld at `ab2eda1`. Four valid controls were then partial. A matching table caption, a matching USD label and “Linden Pass stock” in an otherwise valid product table lost completion. The explicit “Ticket | Price” matrix stayed partial from the first run. Their case keys are `owner_caption_ok`, `money_usd`, `stock_title` and `column_price`.

### An incorrect test expectation

The input `price_misassigned` attempted to replace $18 with the $3 replacement fee. The app requested an `ExcerptSelection` containing only an index. The driver chose the real $18 row and the worker published “Price $18” with the matching citation. It never received the wrong textual claim. The original expectation of incomplete remains preserved in the manifest and the raw decision still flags a false completion. The reviewed column identifies the unused text proposal separately. The valid $18 publication does not demonstrate a product failure. This also limits what can be inferred about freely drafted value substitutions from this one case.

## Currency, billing period and selected amount

An additional [12 frozen cases](qualifiers.expected.json) targeted amount and citation binding on `efc217c`. A euro label with a euro value passed. A USD label with a euro value stayed partial. A generic price question accepted “Price (monthly) | $18.” The worker correctly withheld an annual charge when asked for a monthly amount. A replacement fee beside an unstated fare was also insufficient.

At `efc217c`, three valid positive controls produced partial answers with `question_focus`. For “What is the monthly price of Linden Pass?” both “Price (monthly) | $18” and “Price | $18 per month” were withheld. The latter row also failed for the generic price question. This is consistent with `TableField.price` stripping a monthly qualifier from the label before comparing it to a more specific predicate, and requiring the value itself to be a single monetary token. A fix should preserve the stated period and require the requested period to match, without inferring a monthly amount from an annual value.

The bare amount proposal in `draft_swapped_value` again took the index-only path and published the real $18 excerpt. It is marked as an unused draft. In `draft_wrong_reference`, the worker did receive “Price $18” citing the $3 replacement fee. The worker rejected the proposed association. A fresh excerpt review then retained both original observations with the correct separate citations. The public execution showed two verified evidence items and the objective receipt recorded zero verified claims and insufficient evidence. Neither the job nor the objective was marked complete.

After observing the second index-only response I froze [three direct draft controls](drafts.expected.json). The question “What is the price of Linden Pass” omitted terminal punctuation and the optional citation request. The informational route now requested `AnswerDraft` after a normal text extraction. Both bad proposals reached the worker. “Price $3” citing the $18 fare, and “Price $18” citing the replacement fee, were rejected with `unsupported_detail`. The corresponding valid $18 citation also stayed partial with `question_focus`. Here the driver extracted a tab-separated text quotation without the typed ownership fields. This closed the two unsupported cases, but the failed positive control limits any broader conclusion about the free-text path.

## Interpreting publication and observation records

The `efc217c` run covered 64 jobs. Every complete website job had a verified objective receipt, a goal event immediately before completion and evidence references resolving to stored observations. The 42 retained planning bindings matched the current source digest of their stored observations when read after execution. Digest comparison used the runtime's `_source_digest` function. The independent audit separately checks the HTML hash, the exact label and value partition of each typed row, the same fields in the originating step and visible references on each returned claim. This is a consistency check at read-back, without a deliberate interruption or source substitution.

Eleven completed jobs had more verified evidence records than published claims. Planning receipts, verified evidence totals and the objective's claim count have different meanings. For example, the fare alone may be cited while a supporting availability row is retained. No active semantic entries were found for these short table examples in any of the three earlier runs. These checks do not address storage of longer passages.

The first revision's records preserve the three cell fields available at that revision. Capturing the new `table_header` field in the reviewer projection started with the 40-case rerun on `ab2eda1`. Its nine initial cases retain the rendered cell text, labels, values and owner. The separate planning-binding checks were added for `efc217c`. These reviewer additions read the persisted data after publication and leave model inputs and product behavior unchanged.

## How to reproduce

Use the repository's backend virtual environment with the Playwright Chromium binary already installed. The scripts share the [factual-repeat browser driver](../factual-repeat/real_browser.py) at commit `0996cc6652d09267c5be5bac087f038974f6f503`. Its SHA-256 for this run was `7a708e292c284627207feeb5fbb5fcac5fa223754a1eb14a22a253e83d31c463`. Pass `--driver` followed by that directory if it is in a separate checkout. The target backend may be a different local checkout. From a repository root with both review directories present, run the following.

```bash
review=docs/intelligence/stage4/reviews/factual-tables
backend="$PWD/backend"
scratch="$(mktemp -d)"
python -B "$review/audit.py"
env -i PATH="$PATH" PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" \
  nice -n 8 python -B "$review/table_probe.py" "$backend" "$scratch/initial"
env -i PATH="$PATH" PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" \
  nice -n 8 python -B "$review/table_probe.py" --more "$backend" "$scratch/additional"
for panel in qualifiers drafts periods brief
do
  env -i PATH="$PATH" PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" \
    nice -n 8 python -B "$review/table_probe.py" "--$panel" "$backend" "$scratch/$panel"
done
```

Append one or more case keys after a fresh destination to run a subset, for example `func_returns func_argument` for the initial set. The offline audit recomputes the rendered page digests, checks the frozen input generators, validates joins from stored observations to claims and compares the archived counts. It succeeds when adverse cases are accurately recorded. The live local probe exits 1 for any mismatch, failed assertion or fixture error. Browser evidence IDs and step numbers may vary on another run.

The [initial](table_cases.py), [additional](more_tables.py) and [qualifier](qualifiers.py) generators create plain, escaped HTML with native tables. The later manifest was defined after reading the initial nine results. It is a targeted extension. Each manifest was fixed and hashed before its respective run. All entities are fictional.

The [test harness](table_probe.py) supplies an HTML generator to the shared test driver, takes the worker's persisted result and reads the observation cells and retained evidence from the same temporary SQLite database. It creates an authorized test-only website with an in-process client, submits a read-only task, claims it, executes the normal worker and obtains the published result. The real browser reads a private local server on an OS-assigned loopback port. Forms, search input, downloads, persistent browser state and visual reasoning are disabled. The sole substituted product call is the model request. Its typed, optimistic responses test the worker's independent checks under a plausible bad proposal. Most proposals select genuine row text. The substitution and incorrect-reference controls deliberately change the value or the citation. Missing target excerpts may be requested by the scripted model through the normal extraction path.

These observations cover a fixed local revision and controlled pages. They do not measure real model performance, prevalence in production, arbitrary markup, live search, cross-worker races, an external service or a deployed browser. No public network, live accounts, private benchmark material or owner credentials were required. No release or external action is authorized.

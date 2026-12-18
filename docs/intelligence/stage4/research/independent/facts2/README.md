# Independent review of factual verification and publication

**Recommendation for the reviewed snapshot — hold factual-completion sign-off.** Both workers published incomplete answers as verified. Some incorrect statements also became active semantic memories when memory was enabled. The controls showed that cancellation and tested post-verification changes withheld the result. These controls address the integrity of the release process. They leave the correctness of the original verdict as a separate concern.

This is a local development review of one combined tree on 2026-12-18. It makes no claim about later fixes or deployed behavior.

| Item | Value |
| --- | --- |
| Starting revision | `cf66d8fef0b7925988cffb56734405193e17349c` |
| Sole merged follow-up | `07f5021e9a14626c755fa77f881e0fd6584f5dbc` |
| Local review merge | `740acc137f277e34cdec289b5f10a2f05a8c124a` |
| Reviewed Git tree | `36c1a24f4552f02ebf67275135ec9621dce1ae5d` |
| Runtime | Python 3.12.14, one process per run, fresh SQLite, in-process ASGI client |

The [index](index.tsv) identifies each case, expected completion, published outcome and checks for selected assertions. Each suite pairs an `*.expected.json` file with a corresponding `*.raw.jsonl` file. Join on `key`. [Summary and SHA-256 hashes](summary.json) cover the input and observation files. All examples use invented names.

## What was exercised

The subject of each test was the admission-to-publication path. Expectations were saved before execution. The examples are purposefully diagnostic. Some repeat a question under different conditions, commitments or worker paths. Do not pool them into an accuracy estimate.

- Public research used `POST /api/research/v1/query`, the real SQL claim, `worker.execute`, task and evidence reads, and SQL comparison with the persisted answer, verdict, claim citations, evidence and answer-chunk events. The provider pool and fetcher supplied synthetic search hits and parsed document blocks. Ingestion, evidence selection, provenance, reconciliation, completion checks, usage admission, publication and memory logic ran in the application.
- Website tests submitted an authorized temporary target and an autonomous task through `POST /api/websites` and `POST /api/agent/tasks`. Browser startup, navigation and observations used in-process stand-ins. The real `AgentRunner.execute_page`, route, planning, evidence capture, decision handling, claim review, checkpoint, worker publication and task API ran. Each document in a website case is one observed passage on the same page. Each document in a public case is a separate synthetic source unless the case says otherwise.
- The model returned schema-validated, deterministic proposals and generally affirmative verification votes. Website objective checks normally cited all offered observations. Claim checks used the claim's own citations. Dedicated controls returned missing, rejected, substituted and partial votes. Some failures require model error. Others only require the model to return true, verbatim facts that fall short of the question. An optimistic vote is a test of the independent safeguards. This experiment cannot measure how often a live model would give that vote.
- Each test used one SQLite database per suite, a random in-memory fixture owner, no operator credentials, no browser process and no external traffic. The website fixture reserved an OS-assigned loopback port without listening or connecting. Python audit hooks denied connections, name resolution and subprocess creation. Redis, real providers, parallel review and browser persistence were disabled. Token reservations were constant synthetic values. No cost or latency inference follows.
- Memory was enabled only in the persistence and individual-claim suites and their diagnostics. The publication controls applied a single change in the isolated process after a positive result and before worker release. Cancellation was simulated by the durable cancellation flag. No real target, service or user data was involved.

## Main results

A match in this table concerns the predeclared completion decision only. The public job can finish successfully with a partial answer. A website job can fail while retaining a partial answer. The separate claim checks below catch errors in otherwise correct partial decisions.

| Suite | Cases | Expected complete | Matched completion | False completion | Missed positive |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Quick and Fact Check](public.raw.jsonl) | 63 | 13 | 44 | 17 | 2 |
| [Website](website.raw.jsonl) | 73 | 16 | 46 | 22 | 5 |
| [Routing and longer runs](route.raw.jsonl) | 39 | 9 | 16 | 21 | 2 |
| [Memory and publication](publication.raw.jsonl) | 43 | 6 | 26 | 17 | 0 |
| [Matched questions across workers](pair.raw.jsonl) | 80 | 24 | 47 | 31 | 2 |
| [Individual assertions](claims.raw.jsonl) | 24 | 2 | 22 | 2 | 0 |

The individual-assertion suite recorded **four incorrect factual acceptances and four corresponding active semantic entries**. Two errors occurred with an overall partial label. Its completion column alone therefore misses half of these claim errors. The other suites did not have a separate predeclared assertion-level metric. A blank field in the index means that a separate assertion-level check was not performed.

## High-priority findings

Paths below are relative to `backend/app` at the reviewed tree. The examples identify compact reproductions using the archived case keys. Most examples also have a matching control in the same suite.

### 1. Unsupported statements survive factual review and reach durable memory

**Claims** — `research_two_words`, `research_unknown`, `research_with_vocabulary`, `site_with_vocabulary`.

The only color evidence said that Maple Ferry was deep blue. Quick Search published “The color of Maple Ferry is bright red.” as a fact, included the sentence in an answer-chunk event and stored it as active semantic memory. The query was correctly marked partial with `question_focus`. An undisclosed color similarly became “somewhat blue.” Adding the word “mainly” before both conflicting colors yielded complete answers and active incorrect memories in both workers. Correct colors and explicit rejection were useful controls.

**Public** — `factcheck_antonym`, `factcheck_omitted`, `factcheck_yes`, `factcheck_single`, `factcheck_rejected`. A claim that Amber Harbor was open to all visitors received two corroborating origins when the second source said it remained closed to all visitors, or merely that it published a visitor handbook. The graph recorded no conflict. The exact wording “is not open” did trigger a dispute. In `publication/research_factcheck_antonym` the unsupported access claim was stored.

`research/statements.py:_statement_supported` accepts some multiword changes sharing the same names. `research/graph.py:claim_links` can grant whole-claim corroboration to a source with those same anchors. `research/coverage.py:_witnesses` can then treat a shared modifier as an answer. The semantic-memory writer in `cognition/memory/integration.py:task_outcome` admits retained public facts from partial tasks under its other checks. Test assertion support independently of objective coverage, compare the value of the requested property and exclude unestablished assertions from fact rendering and memory. A genuinely verified part of a partial answer can still be useful.

### 2. General website tasks and manually selected fragments lose essential context

**Publication** — `text_why_general_missing`, `text_why_general_invented`, `text_does_general_reverse`, `clipped_untrue`, `clipped_hypothesis`, `manual_status_206`.

The general route processed a plain page with no automatic research snippets. After `EXTRACT` and `COMPLETE`, a closure date alone answered a “why” question. In a separate test the only source described a white stone pier. The worker accepted an invented storm closure as verified and stored that assertion. “Eastline owns Northline” passed for “Does Northline own Eastline?” The correct direction and an explicit cause passed, and a negative verifier prevented completion.

The fragment “Northline owns Eastline” matched inside “It is untrue that Northline owns Eastline.” The shortened quote reached the verifier and became an active fact. The hypothetical suffix case showed the same problem. Independently, both workers accepted the positive proposition from the full sentence “It is false that Northline owns Eastline.” in `pair/*_clipped_false` with an optimistic verifier. These are two mechanisms. One omits the context before review. The other fails to interpret the retained denial.

Manual extraction accepted a partial HTTP 206 observation in the informational and general routes. The matched 200 control passed and the 500 control was withheld. Automatic capture does reject 206. These were synthetic response statuses, with no live transport involved.

Review `agent/runner.py:extract`, `agent/claim_review.py:review` and `_confirmed`, and `agent/research.py:capture_evidence`. Apply factual checks consistently to read-only questions across routes. Keep a verifiable binding to the source statement surrounding a selected span. Use the same observation eligibility rules for manual, automatic and restored passages.

### 3. A number, a date or a matching word can satisfy the wrong requirement

**Public and website** — `count_year`, `count_unrelated`, `price_year`, `price_other_item`, `time_document_year`, `time_price`, `time_schedule`, `proposition_unrelated`.

Verbatim evidence gave complete answers when a brochure year or number of routes replaced a seat count, a bulletin year or excluded booking fee replaced a ticket price, and a document year, a scheduled opening or a $3.50 fare replaced an opening date. An open letter addressed to all visitors was also accepted as proof that the harbor was open to all visitors. The matched tests `*_year_wrong_precision` accepted “a Monday morning” for a requested year. The reverse weekday question correctly remained incomplete.

The no-value controls, correct dates and prices, numerical swaps, changed lower bounds and altered rates demonstrate useful existing vetoes. They do not establish that the surviving value answers the right question.

In `research/coverage.py:Part.answers`, a statement-level quantity or temporal flag can discharge the requirement without binding the value to a particular field or event. The time pattern also matches some decimal prices. In `Part.about`, ordered words need not express the requested relation. Establish the role of the quantity, event, time precision and modality before granting coverage. Preserve short, correctly attributed fields.

### 4. Conflicts and corroboration depend on phrasing and incidental shared values

**Public** — `two_sources_wrong_year`, `two_sources_wrong`, `price_dispute_verb` and `price_dispute`. **Paired** — `*_support_covariate`, `*_support_only`, `*_support_other`, `*_fact_price_conflict`.

Two fact claims reported $12 and $29 for the same fare in 2025. The shared year supplied a common quantity and the result was marked complete for a two-source request. The corresponding disagreement without that shared number failed corroboration. The wording also differs across these controls. The code groups every shared quantity, which identifies why a shared year is dangerous.

“Is $12” versus “is $29” was detected. Changing the second predicate to “equals $29” left the contradiction in observed evidence while the worker published the first amount as verified. Inserting “currently” in an otherwise opposed availability status similarly escaped detection. An unrelated population and two different years correctly remained distinguishable.

Inspect `research/coverage.py:_witnesses` and `research/graph.py:_statements`, `reconcile`. Compare values for the same metric within the same explicit period and scope. Keep time and unit qualifiers as constraints on agreement. A shared year cannot itself confirm a fare.

### 5. Named rankings, comparisons and distinct fact quotas can be incomplete

- **Ranking** — `public/rank_missing` accepts two Solace-only facts when asked to rank Solace and Riven. In `route/rank_uncited_option_plain`, both options were observed under a neutral heading but the only published claim described Solace. Both workers also accepted two descriptions without an order. In `route/rank_missing_plain` the absent option was caught under a neutral heading, unlike the website case with a heading naming both options. Real ranked statements passed. Inspect `agent/answer_scope.py:research_gaps` where a sole criterion equal to the objective returns before `ranking_gap`, and `research/synthesis.py:objective_checks` where no equivalent rank requirement is supplied.
- **Comparisons** — `pair/*_comparison_missing_answer` asked for a price comparison. Both workers published “Alder has a ticket price of $12. Brio operates a city terminal.” The Brio source included its $19 price, but the answer did not. Omitting the second price from the source as well caused rejection. Both explicit prices and the correct $7 delta passed, and swapped prices and a wrong delta failed. The correct price comparison “Alder is cheaper than Brio” was withheld in this test. Review `research/coverage.py:_compared` where proposal matching supplies a cell's own subject as context. Check the subject and dimension together in the selected answer and its own citations.
- **Counts** — `pair/*_fact_price_rephrase` counts “The ticket price of Amber Ferry is $12.” and “Amber Ferry charges a ticket price of $12.” as two distinct facts. Both receipts report two verified facts. The same issue appears for a member benefit worded twice. Independent benefit and route-map facts passed, and explicit maxima were respected. `research/coverage.py:_facts` deduplicates term sets. Reuse a normalized subject, predicate, value and scope when a measurement is explicit. Distinguish the number of sources from the number of findings.

### 6. Short fields can inherit a competing subject or an empty value

**Website** — `price_short_named_rival`, `price_short_wrong_heading`, `price_short`, `price_different_heading`, `color_short_wrong_subject`, `color_short_pending`, `color_short_na`, `color_short_conflict`. **Routing** — `short_owner_tbd`, `short_owner_pair`.

Under “Amber Ferry” the only field “Ivory Ferry ticket price: $12” verified the requested Amber fare. A clearly different heading rejected an otherwise bare field. A genuine field under the right heading passed. “Color: pending”, “Color: N/A” and “Owner: TBD” all received positive completion. Unknown was rejected. Two different owner fields under a common heading, and similarly two colors, were not reconciled. Two conflicting numerical price fields were caught, but the same two prices under separate subjects were treated as a dispute.

Review `research/coverage.py:_context` and the quote-only counterevidence projection in `agent/claim_review.py`. Resolve an omitted subject only when the field itself does not name a competitor. Preserve subject context when checking conflicts. Treat placeholders as unknown values.

## Partial display, authorization and release

- Website `claims/site_unsupported`, `site_omitted` and `site_partial` all withheld final completion and semantic memory. A positive objective-level vote still left the negatively reviewed or unchecked literal in a partial answer labeled “These verified excerpts”, with two verified evidence items and no missing criterion in the partial verification object. The terminal objective receipt recorded insufficient evidence. This is an inconsistent partial display, distinct from a completed task. See `agent/runner.py:keep_research_partial` and `agent/api.py:task_output`. A fresh excerpt-only review in `site_fabricated_ref` is a separate case, so the automated display flag alone is not a finding of invalid approval.
- The publication suite has two unchanged positive controls. Each worker also received cancellation, a changed claim, a changed citation, a changed observation, and a changed original objective after verification. **All ten changes withheld final claims, positive release events and semantic memory.** Public results emitted no answer chunks in those controls. The ordinary research results agreed with durable task records and stream segments. The tested HTTP payloads and observations used synthetic local authority only.
- The review covers neither live owner policy changes across replicas nor a real authentication, permission, network, browser, delivery or deployment environment. It grants no authorization for such actions. No benchmark data, service credentials, paid usage, private browsing session or real external action was needed.

## Reproduction

Use the checkout's installed backend dependencies and an empty local destination. From the repository root the following first verifies hashes and read-back invariants, then reruns two controls and two adverse cases on the current local checkout.

```sh
archive=docs/intelligence/stage4/research/independent/facts2
work=$(mktemp -d)
python -B "$archive/inventory.py"
python -B "$archive/replay.py" claims "$PWD/backend" "$work" \
    research_valid research_two_words site_valid site_with_vocabulary
```

The last command returned 1 on the reviewed tree, with two differences from expectation. [Replay check](replaycheck.raw.jsonl) preserves this run. To run the six suites separately and keep each output, use a new scratch directory. Continue after an expected difference.

```sh
work=$(mktemp -d)
for suite in public website route publication pair claims
do
    python -B "$archive/replay.py" "$suite" "$PWD/backend" "$work" || printf 'Review output for %s\n' "$suite"
done
```

The replay checks supplied case identifiers against frozen expectations. It writes new inputs and results only under the requested directory and rejects existing raw files. Exit 0 means the expected decisions and selected claim checks matched. Exit 1 means a decision or assertion differed. Exit 2 from the completed runner indicates a probe error. Inspect tracebacks on initialization failures. The individual-claim suite also lists partial-display cases for manual review. Website observation identifiers change with the OS-assigned fixture port. Compare result semantics and citation relationships across replays.

## Diagnostics and limits

The initial website harness lacked the required text on the model's fallback `FAIL` action in ten no-capture cases. All original records remain in [website](website.raw.jsonl). The [corrected run](rerun.raw.jsonl) used valid fallback responses and the same ten expectations. All ten still stopped before verification. The three positive cases that never reached verification are collection or single-step diagnostics. They cannot be counted as verifier failures. With more steps and explicit extraction, the positive two-subject and explanation controls passed. A short opening-date label still lacked sufficient subject context after manual extraction. The [public smoke](smoke.raw.jsonl), [website smoke](sitesmoke.raw.jsonl), [memory smoke](pubsmoke.raw.jsonl) and four-case replay are diagnostics excluded from the main table.

The archived code includes the corrected mock response, optional selective extraction, additional read-back fields and formatting cleanup. The original observations are retained. The six input generators were checked against the frozen JSON. Each answer was assessed from public projections or the corresponding stored task and event records. The files omit random owner material, ephemeral job IDs, storage paths and timing. No script uses a live browser or model. The tests do not measure provider behavior, general question accuracy, network reliability, throughput, concurrent locking or production readiness.

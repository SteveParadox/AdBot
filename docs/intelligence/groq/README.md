# PR #39 live Groq comparison

The later [external autonomous task comparison](autonomous.md) tested the merged application on public websites with the same free-tier 20B model in both arms.

On December 17, 2026 the patched branch completed four of five browser tasks within budget. Main completed three. **The extra completion was the delayed page.** In both rounds the PR also caught a syndicated report that main counted as independent evidence. These are small, public regression samples. A successful model call alone earns no credit.

## Results by application revision

| Check | Main, round 1 | Original PR | Main, round 2 | Patched PR |
| --- | ---: | ---: | ---: | ---: |
| [Component probes](components.json), GPT-OSS 120B | 11/12 | 11/12 | 10/12 | 12/12 |
| [Final fact decisions](research.json), GPT-OSS 120B | 9/10 | 10/10 | 9/10 | 10/10 |
| Incorrect complete fact decisions | 1 | 0 | 1 | 0 |
| Supported retained fact citations | 11/11 | 10/10 | 10/10 | 10/10 |
| [Chromium worker tasks](browser.json), GPT-OSS 20B | 3/5 | 4/5 | 3/5 | 4/5 |

- Main was `764788e4c0de8070cd634a89fb5e5f53a9765059`. Round one used PR head `8bea369b107fee235ef676682e8df1287608bb0c`. Round two used `3811889859d996d7cb459e2855a03eaba559089a`. Subsequent commits add tests, benchmarking and documentation. All measurements used committed application code.
- For each suite the order was main, original PR, patched PR, main. The two model sizes served different suites. Compare revisions within one suite. Browser tests used live inference and synthetic loopback HTML. Research used live semantic checks on fixed excerpts. No third-party sites, external search, paid requests or other model providers were used for inference.
- The component probes cover simple and compound inventory routing, five record classifications with excerpt indices, dated price retrieval, abstention on missing data, supported and misleading evidence, controls inside a modal, and a constrained plan. Every revision classified all five records correctly. The raw main verifier accepted the wrong citation in round two. Its first round and both PR rounds rejected it. This variation on the same main commit cautions against attributing the entire score change to code.
- Research used the ten public [AdBotGym claims](../../../scripts/adbot_gym/v1.json) in two batches of five. Each revision supplied its verification prompt and schema. We isolated each proposal for local citation validation, synthesis finalization and publication audit. The independent grader compares publication quality and retained facts to the labels. A correct partial verdict counts, including when a fact is withheld. In both rounds Groq judged the wire reprint supportive. Both quotes do support the claim, but they have a common origin. Only the PR withheld full corroboration.
- Browser credit requires a completed job, successful verification, the expected tool and two functions in the answer, and a citation tied to the exact sentence in a persisted step observation. Each successful answer cited the Study Harbor statement about lecture notes and flashcards. Direct inspection, navigation and search passed on every run. On the delayed page the PR observed again before completing. Main retained evidence but used three requests including one HTTP 400 and failed to publish a verified answer.
- **Remaining failure.** The open-ended recommendation task had a single positive description and no evidence of limitations or trade-offs. Every run retained the source sentence but left the recommendation unverified. Both PR runs encountered an HTTP 400 on the third request. A missing comparison or a rejected request cannot be counted as a success. This test establishes neither a real-site success rate nor broad recommendation quality.

## Defects and retests

1. A rejected credential could produce a misleading contract cooldown or an exhausted retry message on the next request. The client now remembers the credential failure without writing a schema outage. Four 401/403 regressions reproduced and passed after correction.
2. Groq returned `json_validate_failed` for a missing `tab_id` and a null `input_method`. The client could treat generated text as evidence of unsupported provider features. Three regressions reproduced that persistent downgrade. The compatible retry now stays local to the request and the next decision can use strict JSON again.
3. In the initial PR run, the checkbox decision selected the right target but chose a generic click. The decision instructions now specify explicit checked states, strict nullable fields and defaults. The patched component run used `SET_CHECKED` with true and the unblocked target. Both controls returned valid strict JSON on their first attempt. The controller's permission and live-state checks still apply.

### Repeated controls

Two further [paired control runs](controls.json) tested the modal and checkbox again on main and the patched application. In this file both PR entries use the patched revision. Main passed 2/4 decisions across eight requests, including four HTTP 400s. It chose the correct unblocked target but issued a generic click on both checkbox trials. The patch passed 4/4 with four first-attempt HTTP 200 responses. This measures choice of action and target. It does not establish a browser effect.

## Usage and timings

Each row counts actual HTTP dispatches and sums the input and output tokens Groq reported for successful responses. Rejected requests had no usage in these receipts. The two latency columns measure time from dispatch to the last response byte for HTTP 200 only. The p95 uses nearest rank. The small samples often put the slowest call at p95. Pacing, browser startup and other application work are outside these latency columns. Per-case elapsed time and pacing waits are in the linked receipts.

| Suite | Revision | Calls | HTTP 400 | Input | Output | Median seconds | p95 seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Components | Main 1 | 14 | 2 | 10,352 | 2,344 | 0.643 | 1.492 |
| Components | Original PR | 14 | 2 | 10,352 | 2,297 | 0.606 | 1.519 |
| Components | Main 2 | 14 | 2 | 10,352 | 2,283 | 0.638 | 1.552 |
| Components | Patched PR | 12 | 0 | 10,501 | 2,842 | 0.817 | 1.316 |
| Research | Main 1 | 2 | 0 | 1,932 | 877 | 1.443 | 1.827 |
| Research | Original PR | 2 | 0 | 1,946 | 838 | 1.087 | 1.417 |
| Research | Main 2 | 2 | 0 | 1,932 | 1,037 | 1.580 | 1.614 |
| Research | Patched PR | 2 | 0 | 1,946 | 729 | 1.139 | 1.481 |
| Browser | Main 1 | 11 | 1 | 8,234 | 1,464 | 0.442 | 0.737 |
| Browser | Original PR | 11 | 1 | 6,798 | 1,450 | 0.442 | 0.613 |
| Browser | Main 2 | 11 | 1 | 8,232 | 1,445 | 0.386 | 0.534 |
| Browser | Patched PR | 11 | 1 | 6,794 | 1,371 | 0.460 | 1.223 |

Across the three suites and the additional controls, the receipts contain 118 HTTP requests split across two model quotas. There were 104 successful responses and 14 HTTP 400s. Successful responses reported 99,307 prompt tokens and 20,707 completion tokens. No HTTP 429 was recorded. These counts exclude connectivity checks and the pilot. There was no paid inference or independent billing audit.

The patched component run made fewer requests but consumed more reported tokens. Its browser run used fewer reported tokens with a higher p95. These measurements do not establish a speedup. Connectivity probes, an interrupted exploratory 120B browser pilot and the additional control samples are outside the table. The pilot exceeded three calls on the recommendation task, prompting a fixed three-dispatch ceiling for all scored browser runs.

## Local checks

Both the [original](gym-before.json) and [post-fix](gym-after.json) offline AdBotGym runs passed detached verification. Main scored 25/37 comparable deterministic cases and each PR revision scored 37/37 plus 11 candidate-only passes. All four arms passed 26/26 loopback checks, including four simulated worker successes each. Those model doubles contribute no live results. Run `.venv/bin/python -m scripts.adbot_gym_verify docs/intelligence/groq/gym-after.json` at the repository root to rescore the post-fix file.

The complete non-browser backend suite passed 1,051 tests and skipped four Redis and PostgreSQL/pgvector tests. Ruff passed. Two browser failover tests also passed when rerun independently after an initial port collision with AdBotGym.

## Reproduction and limits

Use Python 3.12, backend development requirements, Playwright 1.56.0 and Chromium. This run used Debian 13 and system Chromium 156.0.8078.79. Leave port 8765 free. The runner extracts each trusted revision's `backend/app` into a temporary directory and uses disposable SQLite storage. Only run trusted commits, since their code has access to the configured Groq credential. Supply `ADBOT_GROQ_API_KEY` through the environment. Never put it in a command or receipt.

Model discovery initially returned 401. After the operator updated the binding and confirmed a Free organization, discovery and a small inference succeeded. Both deployments returned rate headers consistent with Groq's [Free limits](https://console.groq.com/docs/rate-limits) of 100 requests per day and 8,000 tokens per minute. The flag below is an operator confirmation. It cannot determine a billing plan from a key. Check remaining quotas first. Run one suite and revision at a time and use a fresh output file.

```sh
.venv/bin/python -I scripts/benchmark_groq.py --free-plan-confirmed \
  --rev 3811889859d996d7cb459e2855a03eaba559089a --suite components --out patched-components.json
```

Repeat with `research`, `browser` and `controls`. Use the SHAs above for each arm. The [runner](../../../scripts/benchmark_groq.py) checks the models endpoint before execution. It uses Groq only, low reasoning effort, a maximum of 1,800 completion tokens, zero ordinary retries and bounded format negotiation. The request hook meters calls, paces them and uses the managed HTTPS proxy. Production request construction, validation and worker logic run from each archive. Deployment-specific egress configuration is outside this comparison. Browser settings request 12 steps, 30,000 tokens and 120 seconds per task. Success requires at most four steps and three requests. A failed grade exits 1, while a stopped run exits 2. Inspect case counts, missing responses and stop reasons before comparing.

The JSON files use `base1`, `pr1`, `pr2` and `base2` for the four arms. Harness hashes identify the file at execution time. Early component captures differ in diagnostic logging and location of the Git root. The first main receipt lacks action details, so only its failed grade is known for that checkbox. Component inputs and grading were unchanged. The runner gained browser, research and control modes incrementally. The original samples were inspected during development. They are public regression checks with no blind or statistical generalization claim.

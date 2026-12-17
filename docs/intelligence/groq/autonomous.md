# External autonomous task comparison

On 17 December 2026 the worker completed **8 of 8 attempts** on the patch and **0 of 8** on the merged main branch. Both used Groq Free and `openai/gpt-oss-20b`. The eight attempts cover **five distinct questions**. Three are repeats. This is a regression test on known failures, so it does not estimate performance on arbitrary websites.

The [paired measurements](autonomous.json) include the prompts, URL allowlists, expected terms, source hashes, browser steps, cited text, provider calls and per-attempt scores. Main was `ea05abb13052bb1f57d6a589ee0c7863bf084838`. The tested patch was `f2638392e5a803d00b9d84abcaafc10460ec2ec2`. Both measurements used committed application code. The live measurements apply to that revision. Subsequent review fixes have been tested locally. They tighten source matching and recovery, preserve competing prose alongside short fields, and isolate malformed successful responses while honoring quota resets. Those fixes have no new live Groq measurement.

## How much did the free tier explain?

Pacing accounted for at least 388.293 of the 502.006 worker seconds on main. Two documentation attempts timed out. Groq rejected a 40,739-byte navigation request with HTTP 413, then declined the smaller request with `tool_use_failed`. Three other 400s reported `json_validate_failed`. Two 400s had no recorded code. No call returned 429. These observations show request size and generation failures mattered. They cannot identify which errors a different plan would avoid.

Application defects also prevented completion. The first profile navigation stopped before contacting Groq. Both price attempts retained a correct excerpt but failed the separate check of the proposed claim. The worker dropped a short identifier row that the browser had already captured. The same model completed all five questions after the changes.

## Paired attempts

Each row keeps the original order, prompt, allowed URLs and cap on actual Groq dispatches. All eight main attempts failed verification or stopped earlier. Each patch attempt completed with a verified answer. Worker times are in seconds.

| Batch | Objective | Cap | Main | Patch | Main observation | Verified answer on patch |
| --- | --- | ---: | ---: | ---: | --- | --- |
| 1 | [Book price][item] | 3 | 42.363 | 16.059 | Unsupported detail in drafted claim | £51.77 |
| 1 | [Birth date and place][profile] | 3 | 53.682 | 9.396 | Two HTTP 400s | March 14, 1879 in Ulm, Germany |
| 1 | [Open profile][index], then answer | 3 | 4.367 | 12.180 | Shared cooldown, zero dispatches | March 14, 1879 in Ulm, Germany |
| 1 | [Identifier and stock][item] | 3 | 16.223 | 18.588 | Identifier absent from stored evidence | `a897fe39b1053632`, 22 available |
| 2 | [Low median function][reference] | 6 | 115.150 | 30.156 | Extracted the row, then timed out | `median_low()` |
| 2 | Price repeat | 6 | 88.472 | 11.900 | Same unsupported detail | £51.77 |
| 3 | Profile navigation in isolation | 6 | 66.627 | 21.615 | HTTP 413, then 400 | March 14, 1879 in Ulm, Germany |
| 4 | Documentation after a separate pause | 6 | 115.122 | 24.396 | Missing citation, then timeout | `median_low()` |

The patch recovered from one HTTP 400 on the identifier question. It used all three allowed dispatches there and two everywhere else. The two navigation jobs visited the profile before answering. For both, the supporting passage came from the observation saved immediately after navigation.

## What changed

- A rejected generation could suppress the next task using the same response contract. The client now treats a contract cooldown as a reason to choose another configured model. Actual quota, credential and availability checks remain in force.
- Short questions with a source instruction, a contextual prefix or a date and place request could trigger a full browser action prompt. Read-only questions now use evidence collection. A unique, permitted destination on an ordinary observed link can be visited directly, even if repeated labels make clicking ambiguous. The worker still checks navigation policy.
- Short field values could disappear before verification. The worker retains relevant rendered rows and labeled facts in context and prioritizes them within the capture limit. For a matching field, the model selects numbered excerpts. The worker binds the exact text and stored citation ID. This avoids adding details that the cited row alone cannot support.
- Verification still checks the original objective and each claim. Independent local checks can veto unsupported or conflicting claims. A partial answer, a correct tool action or a successful API response alone earns no credit. The nine cited excerpts on the patch matched their saved steps and independent source reads.

## Performance and controls

| Measurement | Main | Patch |
| --- | ---: | ---: |
| Combined worker seconds | 502.006 | 144.290 |
| Recorded pacing seconds, lower bound | 388.293 | 68.460 |
| Groq HTTP dispatches | 18 | 17 |
| HTTP 200 / 400 / 413 / 429 | 11 / 6 / 1 / 0 | 16 / 1 / 0 / 0 |
| Total request body bytes | 313,199 | 85,713 |
| Prompt / completion tokens reported | 34,715 / 2,152 | 19,447 / 2,281 |
| Successful request median / p95 seconds | 0.895 / 1.272 | 0.558 / 5.322 |

Combined worker time fell 71.3% and reported tokens fell 41.1%. Pacing uses a conservative estimate based on request size and provider headers. Worker time includes browser work, provider calls and pacing. It excludes setup and pauses between batches. Pacing only counts waits followed by a dispatch. Successful response time starts at dispatch and ends at the last response byte. With 11 and 16 successful calls, nearest-rank p95 is the slowest response in each sample. The patch had a slower tail. Rejected requests supplied no token counts. Live model output, network latency and quota state can vary between runs.

Separate extraction jobs used no model. Each revision read the same 15 pages across nine jobs and matched **198 of 198 rows, 786 of 786 fields and all 18 CSV and JSON exports**. Total extraction worker time rose from 67.366 to 71.150 seconds. An independent HTTP client and XPath parser checked the reference data. The Python documentation build timestamp changed between runs. All 20 reference rows were identical.

## Protocol

1. The operator confirmed a Groq Free organization. Model discovery returned HTTP 200 and listed the requested model before inference. Only that model was configured. There was no paid fallback.
2. Each arm ran the real FastAPI task and worker on SQLite, Python 3.12.14, Playwright 1.56.0 and system Chromium 156.0.8078.79. Fixture mode was disabled. Sites were read over HTTPS with robots checks, a two-second crawl delay and the URL allowlists in the measurements.
3. Both runs used autonomous mode, low reasoning effort, six steps, 20,000 task tokens, 1,800 maximum output tokens and zero configured AI retries. Memory, search, vision, form input and downloads were off. The meter counted compatibility requests and rejected calls. Tasks shared a database within each batch. Each following batch used a new process and database. Batches 2 and 3 started with a conservative empty token allowance. Batch 4 followed a separate 64-second pause.
4. The original grader required completed status, complete verification, all expected values in the published claims and complete citations. Each cited ID had to resolve to a quote on the correct source and in the corresponding saved step, including a possible post-action observation. The cited evidence also had to contain every expected value. The same grader was rerun against both sets of saved records.

[item]: https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html
[profile]: https://quotes.toscrape.com/author/Albert-Einstein/
[index]: https://quotes.toscrape.com/
[reference]: https://docs.python.org/3/library/statistics.html

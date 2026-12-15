# Open issue verification, 15 December 2026

The starting point was `df7a3a8061a210d26b3de5939927d693cc40f8db` on main. The application changes end at `a7c4d81f070cef0821a6093d280c9ac7761fa1ce`. The local restore script is at `a3538320f1dc32e148d2e107f8a6cece1b3f2b35`. These results use local services and controlled browser fixtures on Linux x86-64, Python 3.12.16 and Playwright 1.56.0. GitHub CI and Actions were excluded by request.

## Verified on main

| Issue | Evidence |
|---|---|
| #3 | The focused deadline test passed three consecutive runs. It asserts a positive timeout capped at seven seconds. The suite also exercises expired deadlines, retry delays and provider budget sharing. |
| #10 | Both partial formats passed through the owned export worker. Tests cover a timed-out agent, valid and invalid rows, truncation, cancellation, empty scope, changed records and schema, a second owner and preserved failure status. The user must request this export from the dataset Runs panel. |
| #4 | The crawl completed with the completed badge, five recorded pages, five visible rows, About, HTTP 404 and a viewable screenshot. A fresh run against main took 5.9 seconds, with at most seven page reads. The dashboard suite includes coalesced event batches, terminal reconciliation and replay. |
| #5 | Replaying the historical test steps from main ancestor `f1505355` on the current app stalled on the exact-label browser rotation select for 59,065 ms. The subsequent GET on a closed test request context obscured it. With the current browser fieldset and role locator, selection took 113 ms. The weighted test passed after the ordinary editor test in 5.3 seconds. It exercises partial typing, invalid JSON and persistence. Cleanup uses an independent request context. Set `ADBOT_EDITOR_TRACE=1` for local timing diagnosis. Keep traces private. |

## Changes for merge

- **#12** adds `SET_SLIDER` with a numeric `slider_value` and an observed target. Native range input uses Playwright fill. Keyboard ARIA sliders require a readable current value. Each key must approach the requested value within 24 presses and the interaction deadline. Unsupported widgets, stale targets, invalid steps and denied input fail. Dispatched input follows the existing uncertain-action path.
- **#8** adds plain-language `control_query` to `OBSERVE`. It matches control names, roles, regions and headings. Each document allows six expansions of at most 12 controls. Already expanded nodes are excluded, with a remaining-match count. In a Chromium fixture with 117 ordinary buttons and one sensitive field, the three populated windows returned 12, 12 and 6 unique controls. They took 1,207, 527 and 270 ms and measured 19,112, 19,154 and 11,145 serialized observation characters. The fourth window returned zero. Timings are individual samples under concurrent load.
- **#9** adds dataset options `pagination_button` and `max_button_clicks` (default 5, maximum 10). For example, use `{"pagination_button":"button.load-more","max_button_clicks":4,"scroll_end_selector":".end-of-list"}`. The button is configured by the dataset owner. Only a unique, visible, named, actionable non-form button is eligible on a crawl. The existing request policy, pause gate, delay and lease checks still apply. The worker saves each batch before advancing. Repeated pages, an absent or ambiguous button, rate limits, navigation and exhausted budgets leave incomplete coverage. A visible end marker may confirm the last window. Button runs never infer removals. Existing link pagination and nested scrolling remain available. A delayed change beyond the bounded observation interval can still leave a partial result.
- **#7** adds discovery in permitted frames and open shadow roots. Discovery scans at most 6,000 nodes and 2,000 candidate controls across documents, up to 12 child frames and three frame levels. The per-frame admission and scan timeout is 500 ms. Each document allows four shadow levels and 32 open roots. Physical tokens are mapped to Playwright order in shadow documents. Frame identity, host visibility, modal state and current document are rechecked at resolution. Closed roots are explicitly unsupported. Blocked or truncated scopes do not establish full coverage.

## Local verification

Run backend commands from `backend` with the development dependencies and Playwright browser binaries. Use `frontend` for npm commands.

| Command or check | Result |
|---|---|
| `python -m pytest -m 'not browser'` | 798 passed, 4 service-dependent cases skipped |
| PostgreSQL, pgvector and Redis subset | 47 passed, including all four skipped cases. Counts overlap with other suites. |
| `python -m pytest -m browser -W error::pytest.PytestUnraisableExceptionWarning` | 147 passed in four file groups. A new fourth-level shadow test then exposed a locator ordering error. After fixing it, all seven browser cases in the control and shadow rerun passed. The combined IDs matched all 148 cases in final collection. |
| `npm test -- --maxWorkers=1`, `npm run build` | 75 unit tests passed. TypeScript and Vite passed. |
| `ADBOT_E2E_STARTUP_MS=120000 npm run test:e2e` | 28 passed against main with the additional crawl assertions, 28 passed against the changed backend. No change to the 60-second per-test timeout. |
| `ruff check backend scripts/check_local_restore.py`, `python -m compileall -q backend/app scripts/check_local_restore.py`, `git diff --check origin/main` | Passed. Framework deprecation and optional SOCKS warnings remain. |

The full suites preceded the final shadow locator adjustment. The affected shadow cases were rerun. No deployment or live inference occurred.

## #11 evaluation and remaining evidence

The current revision has no authorized live-model budget. No provider quality or billable cost measurement is available. Run the following local cases independently of any external evaluation.

| Fixture or simulation | Observed result |
|---|---|
| `python -m pytest -s tests/test_directory_workflow.py::test_directory_workflow` | Six scenarios passed. Four complete cases each recovered 119 unique records and exactly 23 expected names with 23 citations. Normal took 8.71 s, recovery 4.77 s, rankings 6.38 s and reload 18.73 s. The cycle retained 105 records and 21 matches. The three-step run retained 30 records and six matches. Both stayed partial. Zero model calls, zero tokens. |
| `python scripts/benchmark_agent.py` from root | Simulated local provider, Chromium, 15-step limit, 100,000-token cap. Verified the launch-month objective in 2.94 s, two steps, three calls, 2,400 fixture tokens. |
| `python scripts/benchmark_extraction.py` from root | 1,000 synthetic records. JSON and CSV each contained 1,000 rows. Total 8.35 s, zero reported errors. This measures pipeline throughput. It does not measure live field accuracy. |

For a future authorized run, include native and ARIA slider tasks, duplicate labels, shadow and frame controls, the large directory, delayed pagination, interruption and JSON/CSV export. Use the local controls and pagination tests as reproducible references. On the authorized XavKit homepage, request “list all AI chatbots” and enumerate the complete tools catalog independently for that run. Include standalone conversational assistants and answer engines. Exclude unrelated products that only offer chat as a feature. The November 25 [historical reference](../execution-engine/VERIFICATION.md) lists Kimi, Perplexity, ChatGPT, Claude and Gemini among 119 entries. Revalidate titles, URLs and purpose before scoring. A changed catalog invalidates that historical denominator.

Record the revision, operating system, engine, provider, model, routing order, budget, selection schema and reference timestamp. Measure exact field matches per expected field, distinct matched references per expected reference, duplicate keys, citation agreement, verified completions, retained partial rows, calls, charged tokens, latency and billed cost if known. Separate website changes, model mistakes, tool errors and unavailable environments. The external run remains pending.

## #6 local recovery and remaining evidence

Run `python scripts/check_local_restore.py` from the repository root as a non-root user with PostgreSQL client and server tools on PATH. The script creates a disposable local cluster, migrates an empty database, seeds 20 website records, dumps and restores to a second database, unpacks two synthetic files and compares their hashes. It checks the schema before and after. The scripted restore and unpack took 0.324 s. Both schemas passed Alembic drift checks at revision `2143c02248f7`. A separate exploratory restore took 0.243 s. Neither time is a production recovery target.

A real hosting backup and retention policy, isolated restoration of the actual artifacts and configuration, multi-host interruption and restart, routing and TLS validation, authorized proxy infrastructure, deployment DNS and firewall evidence still require a designated staging environment. The local drill cannot close the production issue.

# Stage 4 dashboard verification

This study covers the AI Agent operator interface. It tests what a workspace operator can inspect and control. It does not grade the agent's ability to solve new tasks.

## Runtime integration

The task API and worker remain responsible for authorization, evidence, verification and accounting. The dashboard subscribes to existing task and step updates. It introduces no additional write endpoint, model call or periodic poll.

* **Plan and execution.** The objective and authorized domains appear with the interpreted plan. Inspect dependencies, per-subtask limits, attempts, stalled coverage, recorded gains, strategy changes, recovery and checkpoint reuse. Recommendations reflect their observation step. A plan preview becomes invalid when the form changes.
* **Outcome and evidence.** Job status and objective outcome have separate labels. A pending review can contain only a publication guard. Unknown external effects, historical gaps, objections or conflicting completion counts withhold the verified result and its export. Older jobs still need a positive server verification. The dashboard shows partial rows, missed criteria and linked citations. An unresolved or repeated citation ID cannot link to an arbitrary source.
* **Scope and disclosure.** Public counters cover confirmed and uncertain actions and blocked duplicates. The view excludes private ledgers, raw memory and provider payloads. Text filters mask common credential patterns and tagged reasoning as an extra precaution. The server must still remove secrets from public fields. Exports require a verified result and an exact same-task API route. Authenticated downloads reject redirects.
* **Limits and response.** Operators can set step and token limits before launch. An empty token field preserves the server default. Check the submitted ceilings against effective steps, remaining time, pages, tokens and model calls. Reservations can contribute to usage. Actual billing is unavailable. A configured environment alone says nothing about cloud inference. Fixture runs are marked simulated and routing measurements are historical.
* **Review and recovery.** Pause, resume and cancel use existing job controls. Approvals require the current waiting step. A stale response triggers a refresh without resubmission. A revoked task or step read hides cached details. After a lost task reply, manually retrying the unchanged mounted form preserves the acknowledged target and idempotency key. Edits, a page reload or leaving the form end this protection. If the initial website registration reply itself was lost, inspect registered sites before another submission.
* **Experience.** Open site history or the skill registry for the selected site. Review retained outcomes, ratings, failures, proposals, versions, transfer checks and identity warnings. A warning leaves all rows intact. Existing review, retirement and restoration operations remain version-bound. No automatic promotion or unrestricted routing override is available.
* **Drafts.** For a verified report, opening the preview displays up to three plain-text drafts. The identity and contact must match the same captured row and evidence line, step and source. No sending control or mail link exists. The preview cannot establish mailbox availability.

## Reproduction

The frontend baseline is `d22c27c77d57f101abca795cef80105dd34386c1`. The tested implementation is `9cc84be18898c81553099edbf8c2d5b88a273c77`. The second backend is `52a53585f11bb8bd23f8ae157475fdf9ab3ba09b`. Check out each revision separately. Use the repository Python environment with its browser dependencies, Node 24.22.3, npm 11.19.1 and Python 3.12.14.

Run the following from the candidate frontend directory with free local fixture ports. For the original frontend, omit the new agent operations spec. To reproduce the first three failures, copy only that spec from the candidate to the original frontend and filter by the three test titles in the results file.

```sh
npm ci
npm test
npm run build
npm run test:e2e -- e2e/agent-operations.spec.ts e2e/traffic.spec.ts
npm run test:e2e -- e2e/agent.spec.ts e2e/intelligence.spec.ts
ADBOT_E2E_BACKEND_ROOT=/path/to/cognition/backend npm run test:e2e -- e2e/agent.spec.ts e2e/intelligence.spec.ts
```

The recorded checks isolated concurrent local studies. Vite listened on 127.0.0.1 port 17432. Route simulations used the Playwright CLI against that origin. The integration harness mounted the existing API, browser fixture and simulated model on loopback port 17431, ran Alembic against a disposable SQLite database and launched a worker. Temporary spec copies changed only fixture addresses and authentication setup for the isolated session. Grading assertions were unchanged. The repository runner above uses separate default fixture ports. Neither setup needs an external model.

## Local results

| Check | Original frontend | Candidate frontend |
|---|---:|---:|
| Vitest | 84/84 | 101/101 |
| TypeScript and Vite production build | Passed | Passed |
| Existing traffic and workspace isolation tests | 9/9 | 9/9 |
| Pending review, uncertain action and job history probes | 0/3 | 3/3 |
| Additional operator interaction probes | Unmeasured | 8/8 |
| Main JavaScript, kB gzip | 132.15 | 138.22 |
| Main CSS, kB gzip | 11.65 | 12.37 |

The three initial probes reproduced an exception on a pending review without findings, a stale verified heading and export after an uncertain action, and a job success percentage labeled as verified. During refinement, an unchanged retry after a lost response registered a second site and a denied refresh kept the previous task visible. Both new tests failed before the repair and passed after it. They belong to the eight additional probes. The first temporary integration run also failed two setup requests because authentication headers still used the standard fixture configuration. Matching the temporary session fixed the harness. No product behavior or grading requirement changed for those two failures.

The production build increased the main script by 6.07 kB gzip and the main stylesheet by 0.72 kB gzip. Peak child RSS for the build went from 660,760 KiB to 703,996 KiB. The test process includes TypeScript and Vite. These figures do not measure memory in a running browser.

The browser probes use intercepted API responses, including the 73 of 100 partial case, aggregate effect counters, specialist checkpoints, skill validation and unsent draft previews. All five integration cases passed on each pinned backend, giving five distinct checks and ten attempts. The five cases comprise two tasks against real local web pages with simulated model responses, one plan preview and two intercepted interface cases. Running those five cases against a second backend is a compatibility repeat. No inference billing, production latency, deployment safety, live provider behavior or broad autonomous success rate follows from these checks.

[Machine-readable measurements](dashboard-results.json) include timestamps, process resource readings, build assets, browser case timings and original failures. Peak RSS is the Linux child-process high-water mark per invocation. It excludes separately started processes such as the shared Vite server and does not sum concurrent process memory. The checks ran under variable shared host load. Single runs support regression checks only.

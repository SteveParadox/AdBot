# Purchase evidence in the research dashboard

A reviewer found that a disputed listing could show both “Within budget” and “Observed requirements met” even when the worker had excluded it. A valid combined purchase could show “Budget fit unverified” on each product. The same problem hid verified price intervals, delivery fees and partial subtotals.

## What is shown

[Product results](../../../../frontend/src/Research.tsx) separate the worker’s selection at the time of review from the retailer’s own fields. [Offer review](../../../../frontend/src/offerReview.ts) binds a positive label to a completed shopping task with a cited observation receipt, unique selected IDs, matching product and source observations, coherent counts and compatible stored costs. It checks decimal arithmetic in millionths of the recorded currency. It never adds a listing, converts a currency, or grants completion. An individual selected item can be part of an incomplete answer. A partial subtotal describes only the selected items.

Disputed rows identify the field and withhold fit claims. The [claim inspector](../../../../frontend/src/ResearchChecks.tsx) includes counterevidence even when the answer did not cite the disputed item. Displaying a comparison makes no additional requests. Expanding the existing source panel requests that task’s evidence. Typed observations and arbitrary seller specification fields stay separate. Older results without a receipt retain listings with an unverified selection warning.

## Matched local comparison

| Measure | Before | After |
|---|---:|---:|
| Scenarios satisfying every check | 0/7 | 7/7 |
| Individual checks | 14/33 | 33/33 |
| Disputed offers with a positive fit or budget claim | 3/3 | 0/3 |
| Disputed offers with the field named in both the row and source review | 0/3 | 3/3 |
| Price interval, delivery, partial basket and missing fee scenarios satisfactory | 0/4 | 4/4 |
| Evidence fetched only on demand, once | 7/7 | 7/7 |
| No document overflow at 390 px | 7/7 | 7/7 |

[Before](before.json) and [after](after.json) contain the browser text and all assertion results. [Resource log](runs.json) records elapsed time, child CPU time and the maximum individual child RSS reported by Linux for each command, in seconds and KiB. The commands ran serially within this study at nice level 10 on a shared host with other tests. Timing includes process startup. There is no speed claim.

Vite reported these compressed asset sizes for the research page. Together the two files grew by 2.83 kB between the baseline and the reviewed fix. These figures exclude shared dashboard assets and HTTP overhead.

| Build | JavaScript, gzip kB | CSS, gzip kB |
|---|---:|---:|
| Original `0c00f7a` | 58.25 | 1.50 |
| First review `9131f41` | 60.17 | 1.79 |
| Reviewed fix `7db08c8` | 60.79 | 1.79 |

The [comparison](compare.py) runs seven synthetic, model-free research sessions with the backend test fixtures. It exercises extraction, ranking, reconciliation, `Research.run`, the publication check and a production frontend bundle. The browser receives the resulting API payloads through local Playwright interception. The study excludes real retailers, live prices, provider quality, HTTP authentication, scheduler behavior and database persistence. The timestamps are generated locally. An observed offer does not establish current checkout terms.

These are developer-visible diagnostics. The three field disputes share one task template, and two delivery cases share a second. The seven scenarios cover four distinct user questions. Replays are repeat observations. This suite cannot establish an independent completion or false-success rate. The UI depends on correct source binding, eligibility and conflict detection in the backend. It cannot discover a missed conflict from the comparison alone.

## Revision ledger

* `e547b6aefffbe287afe3dd887a5760416913f36d` supplied the service and original dashboard. The diagnostic was frozen at `0c00f7aabceab1f5815f07725ed0ee9ada31ce37` before production changes. The baseline and both subsequent comparisons use backend tree `3a0321b9630bd944f705e500dbe3bf20cd9be3ab`.
* After exposing the original component to Vitest, eight assertions failed on the old rendering. The first implementation passed those assertions. A mobile retest then found ambiguous nested region names. Additional stale, incomplete and price boundary checks exposed two more test failures. The first follow-up `ed325267b66c44cc83045495f2e954bac74b47df` passed the seven browser scenarios.
* A keyboard smoke check found that the End key did not scroll the table horizontally. The arrow keys worked. The regression uses ArrowRight. Visual inspection also led to stronger contrast, sticky product names on suitable screens and a more readable column order.
* `9131f412f94238cdbb0f64dc6d62d4c7fce058d4` supplied the first reviewed UI, recorded in [after.json](after.json). The production build, all 127 Vitest tests and three focused Playwright cases passed. The same unchanged comparison passed seven of seven. No broader browser suite is claimed here.

## Follow-up to independent review

The independent review at `2bf1e5ae7529b2492f413d939172aecd0c5cc177` found a genuine display error. A synthetic retailer advertised free delivery on orders of at least £100. The saved offer was £39.17 and the service correctly marked the charge unknown. The table row said “Cost unverified” while the expanded card repeated “Free shipping.” The card now displays a fee only when the stored item cost and delivery amount agree. A retailer promotion with no established fee shows “Delivery fee unverified.”

The review also modified synthetic history responses to exercise client resilience. These failures were never observed on an intact worker response. Eight new [unit tests](../../../../frontend/src/OfferReview.test.tsx) and one [browser test](../../../../frontend/e2e/shopping.spec.ts) failed against the reviewed UI before the fix. A further unit test caught an inconsistent requirements summary. That test also checks that observation time cannot postdate retrieval and that workload estimates stay advisory.

* A saved selection must agree with the corresponding objective check when present. Availability, explicit requirements, observation time and supporting records must remain consistent.
* The table and saved notes now use the same selection check. Where a receipt exists but fails review, the dashboard withholds the entire unstructured note list. This can hide otherwise useful notes. Answer text and evidence remain available for inspection. Historical results from before receipts still display their notes.
* An absent variant or broken dispute reference leaves the comparison visible and withholds selection. These checks cover the tested cases. The dashboard does not validate arbitrary malformed response fields or recompute eligibility from the original documents.

The reviewed fix is `7db08c8484c63d83675c5802f510c57bc7c291a0`. The [unit and browser runs](runs.json) passed all 136 Vitest tests, the TypeScript and Vite build, and four focused Chromium tests. The [unchanged mobile replay](after-review.json) again passed 33/33 checks across seven scenarios.

The independent reviewer at `fc5dfc5518783ded69ca81bd2c9ce12a0e49f991` reported 27 intact synthetic API responses rendered with their recorded selections, including old responses, and 12 altered history probes that withheld selection without a render failure. These counts measure display behavior. They do not measure shopping task success.

## Reproduction

Use two disposable checkouts, one at the diagnostic freeze and one at the UI revision under review. The environment used Linux x86-64, Python 3.12.14, Node 24.22.3, npm 11.19.1, Playwright 1.56.0, Chromium build 1194, Vitest 4.1.12 and Vite 7.3.7. Install the pinned backend development dependencies, the Playwright Chromium browser and frontend lockfile dependencies once. Use an isolated development shell without provider credentials. All diagnostic traffic stays on loopback.

Run in each checkout from the repository root, using the same port sequentially.

```sh
python -m pip install -r backend/requirements-dev.txt
python -m playwright install chromium
npm ci --prefix frontend
npm run build --prefix frontend
(cd frontend && exec node_modules/.bin/vite preview --host 127.0.0.1 --port 14931 --strictPort) &
preview=$!
trap 'kill "$preview" 2>/dev/null || true' EXIT
curl --silent --fail --retry-connrefused --retry 15 http://127.0.0.1:14931/ >/dev/null
python -IB docs/intelligence/stage4/offers-ui/compare.py --port 14931 > /tmp/offer-observations.json
python -c 'import json; print(json.load(open("/tmp/offer-observations.json"))["passed"])'
```

Use the final checkout for the frontend regressions with the preview still running.

```sh
cd frontend
npm test -- --maxWorkers=1
ADBOT_E2E_BASE_URL=http://127.0.0.1:14931 node_modules/.bin/playwright test \
  e2e/shopping.spec.ts e2e/intelligence.spec.ts e2e/research.spec.ts \
  -g 'a disputed offer|unavailable selection|claim review resolves|researches without' --workers=1
```

The comparison prints results even when a case fails. Check the `passed` count and each case’s `checks`. Use `sha256sum -c SHA256SUMS` in this directory to check the archived files.

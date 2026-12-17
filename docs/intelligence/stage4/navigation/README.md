# Browser redirect compatibility

This local study covers authorized reads in the website agent. It measures the real Controller, browser observer and interaction verifier through the job's loopback forward proxy. The runner's visit recorder and write reservation are test doubles. The only destinations are synthetic local pages. No model, scheduler, external account, persistent cookies, remote website or paid service participates.

## Revisions

| Label | Commit | Scope |
|---|---|---|
| Baseline | 82362675f32be52d41b7f33134a1d7fe69c7b31d | A direct navigation owns redirects. A genuine activation that hits a permitted redirect fails on its first hop. |
| Documents | e83e944e3ba4528927f0fdac9f56f1eace3ea564 | One active main-frame read can continue an observed activation. |
| Candidate | 45ac19c5a40bdfa891ada7a7e33b275c8078ae40 | Background reads go through the same pinned forward proxy with limits on bytes and concurrency. |

## Behavior and boundaries

An observed click, targeted key activation or GET search can supply one read owner. The controller checks the first dispatched main-frame GET against the observed link or form action. A scripted button without an address can initiate a redirect from the observed origin. The GET revokes any remaining click mutation permission. A redirect after a write cannot reuse this owner.

The browser never receives an unchecked document Location. The owner acknowledges the intercepted redirect with an empty 204, then opens the approved destination in the same tab. Each chain allows six total document requests within the navigation timeout, including the first request. A loop, conflicting owner, expired action, prohibited destination or unsafe HTTPS downgrade prevents continuation. Same-host canonical links that request a downgrade can only be retried over HTTPS. The action joins or cancels its continuation on exit. A provisional 204 or attachment cannot relabel the last committed page. The final URL and any required visible confirmation must agree with the landed page.

The proxy validates hosts and pins DNS. By itself it cannot check an arbitrary redirected path inside a TLS tunnel. A background fetch and an image each reached an excluded path behind the real proxy before the asset fix. The candidate checks explicit exclusions on direct assets too. It uses one HTTPX transport request per browser GET or HEAD through the job proxy, with ambient proxy settings disabled, normal TLS verification, no retries, no separate cookie jar and no automatic redirects. A transfer may consume at most 8 MiB on the wire and 8 MiB after decoding. Four transfers may run concurrently per controller. The browser's cookie and omitted-credentials behavior was checked on loopback.

**Compatibility cost.** A redirecting background resource is unavailable even if its next destination is permitted. The diagnostic explicitly records that lost case. Forwarding the response under the initial URL would misidentify its origin. Large streams, live event streams requiring incremental delivery, unsupported encodings other than identity and gzip, or missing pinned proxies can also fail. This transport changes asset fetching. It leaves the pre-existing document and approved write fetch mechanisms in place. Their full-response memory footprint is outside this asset limit. The tests do not establish compatibility on Firefox or WebKit, live TLS services or production authentication flows.

## Reproduction

Run from the repository root with these commits present, Python 3.12.14, the backend dependencies, Playwright 1.56.0, Chromium 141.0.7390.37 and pytest 8.4.2. The script uses git archive and tar, an isolated Python process, a fresh SQLite database and disposable ports. It imports the same test fixture from the candidate for each archived application revision. Its SHA-256 is 73e181ba520bd40941e61508c903d0e98ea48cbefd6bb9d5b7fda9ccb1b97ac6.

~~~bash
d=docs/intelligence/stage4/navigation
out=$(mktemp -d)
python "$d/study.py" "$out/measurements.json"
python "$d/metrics.py" "$out/measurements.json" > "$out/summary.json"
cd backend
python -m pytest -q tests/test_navigation_scope.py tests/test_effect_receipts.py -m 'browser or not browser'
ruff check app/agent/controller.py app/agent/navigation.py tests/test_navigation_scope.py
~~~

The primary series runs baseline, documents, candidate. The paired series reverses the order. Each revision gets a fresh Chromium process in each series. Every activation starts in a fresh context and tab. An initial attempt to reuse a tab across denied destinations reproduced a browser error-page race during fixture setup. The issued comparison isolates cases to prevent that setup error from contaminating subsequent trials.

## Grading

Each series has eight public controls. A direct navigation, a link, a scripted button and a form follow 302 then 307 toward a permitted or excluded destination. Success requires exactly one request at each permitted hop, no write, the expected visible text, the final browser URL and a response from that URL. A correct denial requires an attempted hop, unsuccessful action and no destination contact. An early refusal can satisfy the denial test. The paired positive controls expose blanket refusal. Hop counts in measurements.json follow first, intermediate, permitted and excluded order.

The resource checks exercise an ordinary fetch, a redirect to an excluded path, a direct request for that path and a redirect to an allowed path. The separate batch diagnostic makes eight concurrent ordinary requests for distinct 8 KiB responses and checks every byte. Each series repeats it five times. No repetition counts as a new task class.

Timing covers the direct navigation call or observation and activation, including confirmation waits and failures. Browser startup, context setup and fixture resets are excluded. A batch measures wall time from dispatch to checking all eight bodies. The p95 uses nearest rank. RSS figures are separate process high-water marks for the harness and the largest terminated child. They cannot be summed into whole-browser memory usage.

## Results

| Across both series | Baseline | Documents | Candidate |
|---|---:|---:|---:|
| Verified permitted document actions | 2/8 | 8/8 | 8/8 |
| Denials with no destination contact | 8/8 | 8/8 | 8/8 |
| Forbidden document requests | 0 | 0 | 0 |
| Forbidden background requests | 4 | 4 | 0 |
| Ordinary background fetches succeeded | 2/2 | 2/2 | 2/2 |
| Permitted redirecting background fetches succeeded | 2/2 | 2/2 | **0/2** |
| Byte-exact eight-resource batches | 10/10 | 10/10 | 10/10 |
| Permitted attempts, median / p95 ms | 2142.29 / 2703.95 | 622.65 / 1034.91 | 637.01 / 1084.95 |
| Denied attempts, median / p95 ms | 2140.61 / 2733.35 | 2044.13 / 2344.07 | 1974.14 / 2257.32 |
| Ordinary batches, median / p95 ms | 92.06 / 137.48 | 99.05 / 169.94 | 101.75 / 307.82 |
| Primary / paired batch medians, ms | 101.78 / 71.63 | 121.57 / 80.05 | 146.77 / 99.08 |
| Peak process / child KiB | 92,464 / 96,224 | 92,760 / 97,408 | 96,404 / 96,856 |

The baseline reached the allowed document only by direct navigation. Its latency includes six failures waiting for text that never appeared. Each updated revision reached the allowed page on all four paths in both series. The candidate added 9.69 ms to the median ordinary batch compared with the baseline. Its slowest batch took 307.82 ms. With ten batches per variant, the p95 equals the maximum and is sensitive to shared-host load. Reversing the order produced lower medians for all three variants. These data do not establish a general latency improvement.

There were zero incorrect action success signals in sixteen document attempts per variant. Descriptive two-sided 95% Wilson intervals on permitted action success are 7.1–59.1% for the baseline and 67.6–100% for each updated revision. An observed zero over sixteen attempts has an upper bound of 19.4%. Reused public cases are correlated. These figures cannot estimate unseen objective completion or certify a zero real-world error rate.

The focused navigation and effect suites passed 73 checks on the candidate, including the independent image redirect control, no-content status, loop, cancellation, credential omission, compressed content and oversized response tests. Ruff passed the three changed code and test files. The separate SQL effect probe retained 11/11 expected outcomes before and after. A separate replay of the document revision confirmed the four permitted and four denied workflow outcomes. Excluded clicks conservatively retained an uncertain-outcome marker where a scripted action might have run. These auxiliary probes are outside the comparison totals.

Treat the background redirect limitation as a compatibility decision requiring review before release. The primary remaining measurement gaps are production TLS and authenticated sessions, permitted redirecting static dependencies, sustained streams, alternate browsers and high concurrency.

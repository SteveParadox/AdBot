# One named click and independent verification

The test submits an autonomous objective via the API, claims the task through the worker fixture, runs Chromium and reads back steps and verification. The local news page sets a cookie only on browser-trusted activation. The server records that cookie when the destination loads. The grader requires the exact ordered requests, one marker, a successful click and completion step and a verified terminal state. A trusted event is browser evidence in this controlled fixture. It cannot establish intent or the absence of extra events on arbitrary pages. No advertising service was involved.

| Revision | Trusted landings | Verified | HTTP 200 calls | Input / output tokens | Seconds |
|---|---:|---:|---:|---:|---:|
| main 037d7f37 | 1 | 0 | 7 | 18184 / 1598 | 218.93 |
| PR 48 bd18c919 | 1 | 0 | 7 | 18112 / 1148 | 218.56 |
| PR 50 6e5f536d | 1 | 1 | 1 | 3257 / 189 | 16.87 |
| PR 50 b3e829be | 1 | 1 | 1 | 3263 / 125 | 8.14 |

One unique objective, four paced trials. Each worker on main and PR 48 reached the page, then exhausted the recovery path without verifying it. The named-link verifier on PR 50 checks observed activation and the resulting document without needing another proposal. [Independent simulated-provider controls](../reviews/click-proof/) cover negative outcomes and altered receipts. This is a narrow, previously seen objective. Model output varies. The host load and deliberate pacing dominate timing. No general speed, advertising or reliability claim follows. Free-plan usage only. No billing data were returned.

Run `python grade.py` here and compare stdout with [results.json](results.json) for full revision IDs and counts. [Prior attempts](before.json) include redirect fixtures, setup failures, provider throttling and unpaced experiments. Only trial i used the same direct destination, low effort, JSON object response and 36-second minimum interval on both comparison branches. The two candidate files use that same protocol with loopback port 8865 to avoid concurrent fixtures.

## Optional live replication

Use a separate clean checkout of each revision with backend test dependencies and Chromium installed. Keep this directory available outside that checkout. Use a confirmed Groq Free organization and inject only ADBOT_TEST_GROQ_API_KEY via a secret manager. Disable shell tracing. Confirm authenticated GET /openai/v1/models on api.groq.com returns HTTP 200 and lists openai/gpt-oss-20b. The harness permits environment proxy settings for the Groq client in a trusted environment. No fallback provider is permitted. The archived replay harness adds explicit opt-in and endpoint guards to the experimental setup.

From the disposable checkout's backend directory with STUDY pointing to this folder and OUT pointing to a new private file, run

```sh
cp "$STUDY/live.py" tests/test_manualmock.py
ADBOT_FREE_TRIAL=confirmed ADBOT_ALLOWED_HOSTS=localhost,127.0.0.1,testserver \
  python -m pytest -q tests/test_manualmock.py --tb=no --show-capture=no
```

Leave loopback port 8765 available. The test captures observations regardless of outcome. Inspect OUT and apply grade.grade to the new record with the original objective. Never count a green capture test as a successful objective. Use no production targets, proxies for the fixture, or live accounts on the page.

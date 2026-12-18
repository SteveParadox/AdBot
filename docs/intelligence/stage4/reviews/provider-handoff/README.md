# Independent provider handoff review

The review exercises the production request path with simulated provider responses. It uses SQLite for provider quota and a separate integration panel with real task rows. Each panel reports engineering controls. The panels overlap and do not measure autonomous objective completion or live provider accuracy.

## Scope and isolation

Each run extracts the named commit's `backend/app` into a fresh temporary directory and starts an isolated Python worker. An audit hook blocks network connections and DNS lookup. The HTTP client uses an in-process mock transport. The worker receives a minimal environment with temporary home and local numerical thread limits, creates an ephemeral fixture secret and never receives provider credentials. No live inference, browser, Redis, PostgreSQL, external service or billed request is involved.

Python 3.12.14, pydantic 2.12.3, httpx 0.28.1 and SQLAlchemy 2.0.44 ran on Linux with one CPU affinity and nice level 14. The wire configuration uses a compatible primary and peer or a native primary and compatible peer. Local fixtures set an 800-token output ceiling, zero general retries, a four-second task cap and a fixed provider quota clock. Individual probes lower the timeout, attempt ceiling or RPM allowance. Slow persistence probes add a 320 ms delay against a 150 ms wire timeout. These timings stress ordering under a shared CPU and cannot establish a service latency improvement.

## Prespecified controls

| Panel | Source freeze | Design |
| --- | --- | --- |
| Wire | `6618c1dfdf3fd2f2d7047a16f7cf122e9e11bb2c` | 36 cases including malformed output, native and compatible gateways, refusals, 429 and 422 responses, usage subsets, lost replies, fallback, exhaustion, cancellation, local storage delay and fresh clients |
| Interruptions | `4fab6a9b4f1caaaa4776378a91a39059ff3b2564` | 10 overlapping and additional cases covering local storage during negotiation, cancellation after SQL commit, mixed refusal signals, a native response alias and an exhausted success |
| Durable | `c26f516c772a640ae6229250e9f43cac821cd104` | Six integration cases run through `AgentRunner.ask_model` with an owned SQLite job, task and shared quota. The worker cancels the outer caller immediately after an observed database commit and yields before the return value can be delivered. |

The first wire launch used a repository-relative archive path from a nested directory. The first interruption launch omitted a Python import. Both failed before any test episode started. The table identifies corrected source freezes before the first grades. Each raw file includes source SHA-256 hashes. Further runtime revisions use the same scripts, grading data and expectations.

A wire case passes only if all listed checks pass. A and B identify the primary and peer. The order and terminal class must match. A generated or ambiguous failure retains the reservation once. A proven pre-generation rejection releases tokens while retaining the issued request debit. A known valid receipt reconciles the charge, including valid charges for unusable content. SQL quota and task callback charges must agree. A partial receipt may increase the remaining estimate. The test requires explicit refusals to stop without another dispatch. A malformed output can affect its contract while another purpose or schema remains eligible. The same failing contract may use the peer. The 429 controls require the longest reset of 62.5 seconds. The durable panel separately checks the actual task-token balance, the shared request and token balance, the trigger point, endpoint and terminal status.

The harness records only allowlisted fields and counts. It checks random synthetic markers in log messages, provider events, surfaced exception text and unrelated requests. It does not verify arbitrary workspace data isolation or every logging sink. Each revision runs each panel once unless explicitly identified as a repeat. The probes deliberately target known fault classes. No population confidence interval or production failure estimate is justified.

## Findings before correction

* On the initial candidate, HTTP 422 replies with compatible input/output usage or a reasoning-token subset still caused a full token refund, an unnecessary compatibility retry and a persistent schema downgrade on a fresh task. A native tool reply and native generated text under the response alias also caused unjustified refunds.
* Slow local quota or task writes during a rejected request had previously interrupted settlement, diverted the retry to the peer and suppressed the primary for 30 seconds. The initial candidate completed these writes. It also respected the terminal mixed-gateway refusals and kept a partial rejection from triggering another dispatch.
* Both original revisions stranded 885 task tokens when cancellation landed after the task admission commit and before receipt delivery, despite zero dispatches and zero shared debits. Cancellation after shared settlement also left 885 task tokens when the committed shared charge was 23 or zero. The six-case panel confirms those observations with actual task rows. The reported model-call counter records admissions, which can differ from wire dispatches.
* The malformed-output cases, generated JSON validation retry, bounded attempt controls and RPM controls passed on both original revisions. The provider-wide quota and contract-specific health paths remain distinct in these cases.

## Reading the receipts

The wire and interruption samples list the endpoint, response format and byte length per request in `wire`. The `reserved` rows contain input and output estimates. Each `charged` row contains the admission number, input and output tokens. The `sql` rows contain request count, token debit and remaining cooldown in seconds. Usage counters separate reported and estimated tokens. The durable samples list task admissions, input and output tokens in `task`, alongside shared requests and tokens in `quota`. An empty `failed_checks` array indicates that all required assertions for that case passed. Worker exit status alone does not imply passing grades.

## Runtime identity

| Revision | Commit | Git tree for `backend/app` |
| --- | --- | --- |
| Baseline | `9a09ff009cc2bb5a1290d7a39f9cf33cd9446595` | `8b8fb9d1d110523510fd7bd91e1b8b4c6f422391` |
| Initial candidate | `943c5f46a7879905d585d11b2206429255b66b70` | `a48758d597cb63b32d23574ec03302ba3b32004d` |
| Metadata correction | `e849b9ed1047d23ddf10fc0661dc2730e3c71108` | `daa0ed7d297dcc7270f959364be01c9bc3bdba53` |
| Native output correction | `f9aefc2db0e7d868fa497a7f45d6505884c26d2d` | `bb40876eac5b1c652db6d761fec40bdd1ddb159a` |
| Internal ledger correction | `ec76bdbcab013d6f0e72d3027ca4a8667584d562` | `7f891f1862c67f28e067f79f97e8ad973527fb9b` |
| Plain callback correction | `2160bb6576a400b6dd7c3710c846c086149b6793` | `ab5911986b353826baf0b4860f499c48653aa43e` |
| Executor correction | `1408258a7c9a25f7dfd62cc3f12309404302e003` | `7f2b18cb40f2c85673fdc3b3ff0da119ab838725` |
| Combined candidate | `f42ad20714c35f251c633490d150c1940bd87d2f` | `aa90fc05a7c505b02a3cd15f92d0e55355bbf9ba` |

## Results

Each cell is a pass count over evaluated cases. A dash means that panel was not run at that revision. The four executor checks are additional cancellation controls. No score combines overlapping probes.

| Revision | Wire | Interruptions | Durable | Executor |
| --- | --- | --- | --- | --- |
| Baseline | 24/36 | 2/10 | 3/6 | 2/4 |
| Initial candidate | 33/36 | 7/10 | 3/6 | — |
| Metadata correction | 36/36 | — | — | — |
| Native output correction | — | 8/10 | — | — |
| Internal ledger correction | 36/36 | 8/10 | 6/6 | — |
| Plain callback correction | — | 10/10 | — | 3/4 |
| Executor correction | 36/36 | 10/10 | 6/6 | 4/4 |
| Combined candidate | 36/36 | 10/10 | 6/6 | 4/4 |

The first correction changed the three expected wire traces and restored the strict format for unrelated tasks. The native output correction retained the missing 901-token estimate. Internal ledger ownership corrected all three stranded task receipts. The unmarked immediate callback still missed both post-commit settlements until a separate change offered it the confirmed charge once before cancellation. The delayed executor probes are described below.

### Wire resource measurements

The table uses the same 36 cases and 46 request invocations per revision. Token columns sum the recorded input and output counters separately. Estimated tokens include conservative reservations and the missing portion of partial receipts. Recorded debits rise as unjustified refunds disappear. Simulated amounts do not establish vendor billing. Median and nearest-rank p95 timings cover each full test episode including the SQLite setup, injected delays and repeat requests. Peak resident memory covers the Python worker including its imports.

| Wire panel | Dispatches | Reported input | Reported output | Estimated input | Estimated output | Median ms | p95 ms | Peak KiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline | 65 | 697 | 240 | 4926 | 12639 | 91.718 | 891.263 | 73912 |
| Initial candidate | 62 | 646 | 222 | 6827 | 15199 | 101.073 | 1286.519 | 73856 |
| Metadata correction | 62 | 646 | 222 | 7972 | 16735 | 40.973 | 563.812 | 73860 |
| Internal ledger correction | 62 | 646 | 222 | 7972 | 16735 | 43.184 | 537.312 | 74012 |
| Executor correction | 62 | 646 | 222 | 7972 | 16735 | 111.776 | 2097.916 | 73940 |
| Combined candidate | 62 | 646 | 222 | 7972 | 16735 | 82.784 | 1206.767 | 73876 |

The wire panel made three fewer simulated dispatches. Its median fell by 8.934 ms and its p95 rose by 315.504 ms. Three episodes deliberately delay storage and the workers shared a loaded host. A single trial cannot attribute either change to the implementation. The corrected run retains 25,575 observed or estimated tokens versus 18,502 on the baseline. Budgeting a possible charge can reduce later capacity. It avoids interpreting a lost reply as proof of free inference.

### Cancellation with a blocked executor

A separate four-case panel at `576d69aec8d1e015d09fbc77a4fd28f4ddc6d226` holds a worker thread immediately after a real SQLite admission commits. No wire dispatch occurs. The caller is cancelled before delivery. The timely control releases the worker immediately. The delayed control gives the caller 6.25 seconds to stop before releasing the worker. This permits scheduling overhead above a five-second receipt deadline. Both standalone and worker-managed executors are exercised.

The baseline waited for the fixture's release in both delayed cases. A first bounded implementation returned at 5.006 seconds in the managed pool but still waited for the standalone pool to drain. The corrected code retains ownership of the draining operation while ending the receipt wait. Both delayed callers stopped before release at 5.034 seconds standalone and 5.030 seconds managed. Both timely controls refunded the shared debit. The delayed controls retained one shared request and 19 tokens because the application had no confirmed receipt at the deadline. The fixture controls the thread and knows the SQL operation committed. The application must not rely on that knowledge.

### Independent assessment

The final revision passed all four engineering panels. Seventeen pytest checks validated the archive. A separate audit matched all 19 archived files to their source and runtime tree digests. The three earlier panels produced the same outcomes, request shapes and receipt fields on the final two revisions after excluding timing differences. No material defect remained in the specific paths and fault schedules exercised. A bad generation left the primary eligible for fresh, unrelated contracts. The tested explicit refusals triggered no peer attempt. Genuine rate exhaustion persisted across clients. The final durable rows totaled 69 tokens across the six cases, down from 2,701 after removing the three stranded reservations. A cancellation during task admission can still consume a model-call admission with no wire request. Dispatch counts and admission counts should remain separate in reporting.

The receipt timer bounds a single cleanup wait. Native SQL work can outlive its caller. The review did not establish a bound on all driver shutdown time, concurrent stalled connections or total cancellation latency. It also did not exercise live providers, provider billing, PostgreSQL, real worker lease transfer, external custom callbacks doing I/O or a production workload. A late or unconfirmed receipt can leave conservative quota consumption until the accounting window changes. This review supports the provider changes under the tested conditions. It cannot establish Stage 4 readiness.

## Reproduction

Run from the repository root with backend development dependencies installed and the commits in the local Git object database. These commands assume Linux CPU 3 is available. Each worker uses an exclusive output path. The original run used the cloud's local subreaper around the same commands. The launcher never checked out, rewrote or fetched the runtime branches. The scripts intentionally install the audit hook and select the isolated runtime before application imports. Running Ruff with default rules flags these late imports under E402. The targeted offline lint check excluded E402 and passed.

```bash
P=docs/intelligence/stage4/reviews/provider-handoff
R=$(mktemp -d)
BASE=9a09ff009cc2bb5a1290d7a39f9cf33cd9446595
META=e849b9ed1047d23ddf10fc0661dc2730e3c71108
NATIVE=f9aefc2db0e7d868fa497a7f45d6505884c26d2d
INTERNAL=ec76bdbcab013d6f0e72d3027ca4a8667584d562
PLAIN=2160bb6576a400b6dd7c3710c846c086149b6793
DRAIN=1408258a7c9a25f7dfd62cc3f12309404302e003
FINAL=f42ad20714c35f251c633490d150c1940bd87d2f
for panel in compare interruptions durable
do
    nice -n 14 taskset -c 3 python -IB "$P/$panel.py" --out "$R/$panel-first.json"
    nice -n 14 taskset -c 3 python -IB "$P/$panel.py" --out "$R/$panel-optin.json" "$INTERNAL"
    nice -n 14 taskset -c 3 python -IB "$P/$panel.py" --out "$R/$panel-drain.json" "$DRAIN"
    nice -n 14 taskset -c 3 python -IB "$P/$panel.py" --out "$R/$panel-final.json" "$FINAL"
done
nice -n 14 taskset -c 3 python -IB "$P/compare.py" --out "$R/metadata.json" "$META"
nice -n 14 taskset -c 3 python -IB "$P/interruptions.py" --out "$R/alias.json" "$NATIVE"
nice -n 14 taskset -c 3 python -IB "$P/interruptions.py" --out "$R/plain.json" "$PLAIN"
for revision in "$BASE" "$PLAIN" "$DRAIN" "$FINAL"
do
    nice -n 14 taskset -c 3 python -IB "$P/cleanup/check.py" --out "$R/executor-$revision.json" "$revision"
done
nice -n 14 taskset -c 3 python -IB -m pytest -q -p no:cacheprovider "$P/test_receipts.py"
```

Without a revision argument the first three launchers compare the baseline and initial candidate. Fresh results go to `$R`. The pytest command checks the archived files in this directory, including source digests, fixed case identities, the final joint runtime and selected independent grade recomputation. The raw initial files are `v1a.json`, `interruptions-v1a.json` and `durable-v1.json`. The later filenames identify the change under review. The final files are `final.json`, `interruptions-final.json`, `durable-final.json` and `cleanup/final.json`. The time-varying fields differ between runs. Compare dispatch, receipt, status and grade fields separately from timings.

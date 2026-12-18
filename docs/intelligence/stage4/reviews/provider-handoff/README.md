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

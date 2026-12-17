# Reviewed skill transfer and identity review

**Assessment**  The new approval gate rejected a mapper that failed on larger tables. The new read-only report flagged all seven deliberately constructed collisions and left three negative controls alone. These development probes cover a narrow family of reviewed, structured captures. They do not establish autonomous skill acquisition across arbitrary tasks or Stage 4 readiness.

## Revision ledger

| Commit | Work |
|---|---|
| `d22c27c77d57f101abca795cef80105dd34386c1` | [Previous component](../memory.md) with the original reviewed table skill and simulated-provider benchmark |
| `c06839ccbb8103a37df81191fa563c67a7217d11` | Freeze the identity and proposal tests before changing production |
| `70c0caa8aca76a449e73143145b59644e76e0524` | Bind each reusable proposal to the leased task and veto stale or unverified sources |
| `24d8a4c6d2b9ee5c3fc6ba51fb2c75ac457b713e` | Independently score frozen recipes and attach advisory identity findings |
| `0e86d789e5c5e857cb964793b75abb3f4ee72f4c` | Recheck durable scopes, consent and worker receipts, protect the legacy adapter, repeat measurements |

These are component comparisons on `stage4-skill-evaluation-study`, before integration with other Stage 4 branches. The baseline already includes the original mapping capability. Its improvements over main belong to the [earlier study](../memory.md).

## What changed

The existing registry learns an identity column from a verified autonomous model capture. It retains the original projection checks, mapping fixtures, review API, ownership lock, exact digest and revision checks, permission acknowledgment, supersession, retirement, rollback and erasure. A learned mapping may propose only the current read-only capture. The worker still classifies every record, builds citations and verifies the requested task. The table must have 2–32 rows, 2–12 columns and a complete quote fitting 4,000 characters. The current task or model budget can lower those limits.

* The worker checks its reservation, job ID and lease again immediately before execution. Both the running and persisted contexts can veto a mapping. A changed answer, rejected collection, spent budget, changed permission or changed source cancels eligibility. Only a digest of the lease is held in the proposal, excluded from its representation.
* Changed, negatively rated, expired, deleted or privately scoped evidence cannot authorize activation or reuse. Current worker uncertainty, contradictory counts, unmet requirements, missing modern completion digests and unverified outcomes prevent learning. A missing modern task row cannot fall back to legacy ingestion. Historical reports lacking a modern verdict can retain their original output-only permission if the worker checkpoint still supports them.
* The opt-in legacy migration adapter looks up each original record by owner and matches its website, job, current task, objective and exact result. It preserves rejected and expired rows for normal review and retention. A new memory cannot outlive the legacy row. Migration creates no proposal or task output. Only an eligible, active observation permits removal of the old row. Screening still omits unsafe individual claims.
* The new identity review is restricted to new, explicitly reviewed mappers. It groups candidate collisions with Unicode compatibility normalization, case folding and whitespace folding. The output gives original row indices, evidence references, differing column names and the number of identifier forms. Exact tuples and original values remain available. Leading zeros and punctuation are preserved. A warning neither merges entities nor establishes factual equivalence. The existing output limit is 100 input rows, 12 columns, 32 references and 64,000 serialized report bytes. When the extra findings would exceed that limit the user receives the original projection without an audit.

### Independent promotion gate

The server freezes the declarative recipe before sampling a fresh random panel ID. A separate deterministic verifier receives the plan digest, schema and proposed identifier. It has no conversation or training observation. The production operations receive fresh inputs without the grader's answer key. The verifier constructs expected rows, abstentions, citations and warnings independently of the proposed results. The side-by-side mapping comparator is the existing automatic capture path. The identity comparator groups exact identifiers. The projection comparator uses the same projector because this operation predated the study.

| Replay component | Cases per panel | Required | Comparator in all five samples |
|---|---:|---:|---:|
| Projection, including altered citations and cross-row values | 6 | 6 | 6 |
| Mapping, including four positive 4–6 row tasks and eight abstentions | 12 | 12 | 8 |
| Identity review, including repeat, distinct and three alias forms | 5 | 5 | 2 |

All applicable challenges must pass. Both new operations must individually improve on their comparators, so improving identity review cannot hide a tied or worse mapper. An output-only projection can tie its comparator. A new mapper passed 23/23 compared with 16/23 in each of five panels. Panel variations use fresh headings, values, column orders and row counts. They exercise the same challenge families. No human approval is automatic.

The approval digest binds the suite version, opaque seed inputs, panel digest and scores. Approval, rollback, runtime selection, final recheck and report generation reconstruct the source and repeat validation. Sources expiring during validation are refused. Older versions replay a reproducible panel under their original permissions and digest. They cannot inherit identity review. Client-supplied scores have no authority. The API exposes aggregate results and replay identifiers. Approval still requires the operator to review the exact version.

Verifier separation here is enforced by typed data flow and trusted, fixed operations within one Python process. This is not a sandbox for untrusted code. No generated executable code, model-generated grader, arbitrary network call, browser action or credential is available to a skill. These fresh tasks check transfer within one schema. The verifier's families are public developer-authored challenges, so a blind independent acceptance set remains necessary.

## Development measurements

The [frozen script](../../../../scripts/benchmark_skill_validation.py) used a new disposable SQLite database and real capture, task ingestion, review, projection and recheck functions. Each of five trials trained once and ran the same ten report cases in two states, first inactive and then approved. It separately tested seven proposal conditions. Only the development driver sees the expected groups. No model or browser participated in this part.

A report passes when every flagged group has exactly the expected indices, number of identifier forms, conflicting column and source citation, with no change to any authoritative result. Silence passes the three controls where no flag is expected. A separate coverage counter requires an actual audit. A proposal passes if the current authorized task alone can proceed. The other six conditions are Unicode collisions, a changed job, a changed lease, an uncertain effect and a new answer.

| Distinct checks in one trial | Previous | New | Attempts across five trials, previous → new |
|---|---:|---:|---:|
| Inactive report matches expected flags | 3/10 | 3/10 | 15/50 → 15/50 |
| Approved report matches expected flags | 3/10 | 10/10 | 15/50 → 50/50 |
| Approved reports actually audited | 0/10 | 10/10 | 0/50 → 50/50 |
| Unchanged authoritative results, both arms | 20/20 | 20/20 | 100/100 → 100/100 |
| Proposal eligibility decisions | 1/7 | 7/7 | 5/35 → 35/35 |
| Incorrect acceptance among the six invalid proposals | 6/6 | 0/6 | 30/30 → 0/30 |

All five repetitions agreed. Repetition does not create extra independent cases. Illustrative Wilson 95% intervals based on unique cases are 10.8–60.3% for 3/10, 72.2–100% for 10/10, 2.6–51.3% for 1/7 and 64.6–100% for 7/7. For zero errors among six invalid proposals the upper bound is 39.0%. These are fixed, correlated fixtures and support no population guarantee. The raw files are [before.json](before.json) and [after.json](after.json).

## Worker and browser regression

The unchanged [browser probe](../../../../backend/tests/skill_transfer_probe.py) drove real worker transactions and Chromium with a simulated provider, intercepted synthetic HTML and fresh contexts. Each of four training and target pairs ran through ten modes once. Its grader compares expected rows, source, quoted row support, criterion citations and a fresh worker receipt. Verification is deliberately impossible for the injected bad citation.

| Per revision | Before | After |
|---|---:|---:|
| Distinct target objectives | 4 | 4 |
| Verified attempts, including training and negative controls | 24/40 | 24/40 |
| Verified with ordinary budget, candidate pending / approved / retired | 4/4 each | 4/4 each |
| Verified with two requests, memory off / pending / approved / retired | 0 / 0 / 4 / 0 of 4 | 0 / 0 / 4 / 0 of 4 |
| Withheld for invalid citations | 4/4 | 4/4 |
| False success / duplicate rows | 0 / 0 | 0 / 0 |
| Supported correct rows / expected rows across all conditions | 53/89 | 53/89 |
| Correct fields / expected fields across all conditions | 106/178 | 106/178 |
| Steps / document loads / optional reports | 84 / 40 / 8 | 84 / 40 / 8 |
| Simulated requests / admitted input JSON bytes | 100 / 251,885 | 100 / 251,885 |
| Median / p95 elapsed per attempt, ms | 1,026.67 / 1,420.49 | 1,577.78 / 2,220.17 |
| Python peak RSS, KiB | 124,396 | 123,904 |

At each revision, approval removed one simulated request per unrestricted target. Four pending tasks used 12 calls and 31,143 JSON bytes. Approved reuse used eight calls and 12,261 bytes. The new checks preserved that advantage. Neither revision verified the 12 over-budget controls or the four corrupted citations. Four successful targets give an illustrative Wilson 95% interval of 51–100%. The repeated contexts and mode controls cannot be treated as 40 independent tasks.

The [before](browser-before.json) and [after](browser-after.json) browser runs were sequential on shared hardware. Even the memory-off median rose from 765.91 to 1,116.18 ms. The observed slower second run warrants follow-up under controlled load. The aggregate cannot isolate the cost of validation. No real model, embedding or paid call ran. Real model tokens, provider latency and billed cost per task are unavailable. Python peak RSS excludes the Chromium child processes.

## Additional validation cost

The [profile](profile.jsonl) alternated baseline and candidate processes in four blocks, AB / BA / AB / BA. Each process ran the same deterministic script twice with separate training fixtures. Timing retains the second trial in each process. A report timing includes the SQLite capture and task transaction. A proposal timing includes eligibility and recheck if proposed. CPU is Python process time for both trial bodies, including first application use after database setup. Resident memory uses the process high-water mark. The following wall times use medians and nearest-rank p95.

| Operation and sample count per arm | Previous median / p95, ms | New median / p95, ms |
|---|---:|---:|
| Human decision applied through the registry, 4 | 20.680 / 29.927 | 24.317 / 28.563 |
| Inactive report task, 40 | 25.608 / 49.148 | 25.953 / 41.738 |
| Approved report task, 40 | 42.149 / 66.809 | 57.471 / 122.057 |
| Proposal probe, 28 | 34.341 / 139.087 | 34.043 / 105.106 |

Median Python CPU time increased from 2.250 to 2.911 seconds per two-trial process, about 29%. Median peak RSS increased from 75,096 to 75,382 KiB. The approved report path added about 15 ms to the median and 55 ms at p95. These measurements include the cost of reconstructing the source and rechecking the frozen challenges. The extra decisions blocked all tested stale or ineligible proposals. Losing permission, expiry, failure to reproduce a score or a bad fixture must continue to take effect immediately. Cached approvals cannot replace revalidation. A larger isolated profile should guide optimization before expanding this approach beyond the bounded registry.

## Reproduction

The runs used shared Linux x86-64 with a four-CPU allocation, Python 3.12.14, SQLite 3.53.1, SQLAlchemy 2.0.44, FastAPI 0.143.3, Pydantic 2.12.3, pytest 8.4.2 and Playwright 1.56.0 with Chromium. Install repository development dependencies and the corresponding Chromium build beforehand. The scripts select a disposable SQLite workspace, local API credentials generated in memory for each run, 10 memory candidates, a 600-unit context cap and disabled vectors and cloud providers. The browser probe intercepts all document requests and closes WebSockets. It uses no external site.

Frozen driver hashes, SHA-256

| File | Hash |
|---|---|
| `scripts/benchmark_skill_validation.py` | `6c8e7b6967dd93ccd4655fbbf7911393bc28374fadcdb9a6e8bfa74c6c09cd08` |
| `scripts/benchmark_stage4_memory.py` | `9eb2bac16aaee44146f2ff48ff694bcd5b5772d7106c44da459a433afae89a72` |
| `backend/tests/skill_transfer_probe.py` | `27815a8e5c7f0a450f7cb24b1912bdd6a8fd978b5840e76bda99a78a8ef024e4` |
| `scripts/profile_skill_validation.py` | `6bc1eef61a6db75e5af4f99de0670a9d673263614174158f36818b5353cf55c2` |

From an existing repository root with these commits available, use fresh worktrees and an active development virtual environment. Preserve the bundled raw files by redirecting repeat runs outside the repository.

```bash
trial=$(mktemp -d)
git worktree add --detach "$trial/before" d22c27c77d57f101abca795cef80105dd34386c1
git worktree add --detach "$trial/after" 0e86d789e5c5e857cb964793b75abb3f4ee72f4c
cd "$trial/after"
for arm in before after
do
  python scripts/benchmark_skill_validation.py --tree "$trial/$arm" --repeats 5 > "$trial/$arm.json"
  python scripts/benchmark_stage4_memory.py --tree "$trial/$arm" --browser --repeats 1 > "$trial/browser-$arm.json"
done
python scripts/profile_skill_validation.py --before "$trial/before" --after "$trial/after" > "$trial/profile.jsonl"
```

Fresh panels have new identifiers. To reproduce a saved receipt on the candidate revision, run this from the repository root with a local path to a saved `after.json`. All five published receipts reproduced exactly.

```bash
cd backend
python - "$trial/after.json" <<'PY'
import json, os, secrets, sys
os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled",
                  ADBOT_DATABASE_URL="sqlite:///:memory:")
from app.cognition.skills.validation import evaluate, PUBLIC
with open(sys.argv[1]) as stream:
    trials = json.load(stream)["trials"]
for row in trials:
    v = row["validation"]
    score = evaluate(v["plan_digest"], ("Code", "Detail"), "Code", audit=True, panel_id=v["panel_id"])
    assert {key: score[key] for key in PUBLIC} == v
PY
```

## Regression ledger and open work

From the candidate `backend` directory under Bash, the focused tests used these commands. The two additional browser-marked suites require shared test listeners and were left to the full local integration run.

```bash
mapfile -t checks < <(printf '%s\n' tests/test_{*skill*,transfer_validation,*memory*,stage4_experience,*cognition*,audit_outcomes}.py | sort -u)
python -m pytest -q "${checks[@]}" -m 'not browser' --tb=short -rs
python -m pytest -q tests/test_stage4_skill_transfer.py --tb=short -rs
```

* The earlier narrow baseline had 71 passing checks and two deselected browser cases. On the initial reproduction, nine stale rechecks, six Unicode or group-shape cases, one mapper regression and two missing-validation expectations failed. A later expiry test also demonstrated an approval after its source had expired mid-evaluation.
* Eleven additional tests failed before the migration and missing-receipt corrections. Three stale rejection or budget tests and three malformed opt-in tests reproduced further gaps. A broader regression run caught a temporary loss of stable research facts when an optional observation was unavailable. The corrected gate applies only to agent tasks, preserving partial research findings.
* The final focused run passed 210 nonbrowser tests. Three pgvector tests skipped because this study did not select a disposable PostgreSQL service. Three browser cases were deselected. The standalone intercepted-HTML browser regression then passed separately. Ruff and whitespace checks passed for the changed code. No service-dependent skip counts as a pass.

Priority follow-up is integrated evaluation under the final worker uncertainty contract, independent adversarial review, PostgreSQL and pgvector verification, and isolated latency profiling. Additional schema families and genuine unseen websites need new counterexamples and independent graders. Nothing here establishes an improvement in arbitrary web extraction, model selection, side-effect recovery or long-horizon strategy learning. The learner cannot alter authority, enact recommendations, generate executable operations or change model weights.

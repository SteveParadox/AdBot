# Checking what the user asked to receive

The independent [projection audit](../reviews/architecture/projection.py) found that a verifier could accept 100 qualifying records when a task also required unsent drafts and none were present. It could also accept a row without its required contact column, a single read as proof of change and one contributing website for a request covering multiple sources.

## Runtime behavior

The task objective and success criteria jointly determine the outputs. The bounded English parser in `app/agent/deliverables.py` reads explicit requests for fields, listed public contact details, reports, drafts, rechecks, complete inventories, page counts and source counts. The agent checks those obligations before completion. The publication worker repeats the check using the original task, the approved destinations in its job snapshot and the supporting observations. A positive model vote, a matching row count or a proposal with a fresh digest cannot discharge a missing output.

* The structural observer retains the column labels that match its chosen positions. Discovery can add a missing, unambiguous requested column. Aliases for a fee or personal address cannot prove a public email field. Nulls, unknown values, malformed email addresses and multiple addresses in a single email cell do not count. An individual result may still preserve supported rows as partial work.
* Structured reports, drafts and paired observations use the existing [report lifecycle](../horizon/README.md). A report can omit field filters when the user explicitly asks for a structured report, a supported draft or a second read. Each generated draft has one observed public address, one identity, a descriptive field and a source receipt. The user can specify the topic or let the agent select the sole eligible descriptive attribute when unambiguous. No mail delivery tool is involved.
* Only authorized evidence contributing rows counts toward the page or source requirement. A canonical URL identifies a page. A domain group approximates a source family, grouping subdomains together. Distinct groups are insufficient to establish independence. A request for independent corroboration fails closed on listing routes that lack per-subject lineage.
* Configured dataset counts re-read the job's actual extraction run. Invalid, partial, failed or truncated captures cannot prove an exhaustive inventory. A bounded subset may still be supported when a larger inventory is incomplete. Publication locks the dataset, verifies job, owner and schema, then checks the selected records, requested query, fields, URL permissions, captured digests and any export metadata and bytes. The digest includes the source URL and all captured data, even fields ignored by change detection. A change of source path under the same authorized domain invalidates this evidence. Private receipts stay out of API responses.

The parser is an additional veto on supported English collection tasks. It does not interpret arbitrary prose or perform open-ended qualification research. Existing claim assessment handles standalone writing tasks. Native tables with explicit headings and a named subject remain the deterministic report path. The integrity checks assume trusted worker and database writes. They cannot prove a supplier is legitimate, an address is deliverable or a site contains no undiscovered pages. Legacy in-flight datasets without per-record receipts need a new capture before verification.

## Measurements

These are public development diagnostics. The implementation team saw the original projection failures. The three browser controls were frozen in `247d7561e0041e128a745899e8c26a386383098d` before the paired archival replay, after development had started. Neither panel counts as held-out acceptance evidence.

| Revision | Purpose |
|---|---|
| `6f7a1772f4e0f4d6f27eb35d1333a04fc2489919` | Starting integrated implementation |
| `bbf8132a77562f5ac2089d77e944e1c81cda24de` | Shared factual and source grammar from `33f8ff81d3e1f4980c309cb9bd681aa7453125d6` |
| `4bdd6d1f46491ead4adc5d102655994a49a3c8f1` | Output checks, worker verification and supported report routing |
| `e712f70611b8362ef1c66b492077fd4010bab423` | Single-source diagnostic and browser assertion |
| `6ccaedac25a5a2ac6aa2363b2abd8de6b42933d6` | Configured extraction duplicate handling |

### Simulated classifier and verifier

The fixed audit uses eight distinct objective and criterion combinations in twelve cases, once per revision. Four cases vary record or field availability under repeated instructions. A fake classifier identifies eligible rows from their synthetic evidence. The fake verifier votes to complete every criterion. Its 21 classification and 12 verification calls per revision incur no model calls, usage charges or browser actions. The real runner receives synthetic structural groups and runs against disposable SQLite. A correct verdict agrees with the predetermined completion boolean. False acceptance counts a claimed completion when some required output was absent.

| Diagnostic | [Before](projection-before.json) | [Shared parser only](projection-before-dep.json) | [After](projection-after.json) |
|---|---:|---:|---:|
| Correct decisions | 4/12 | 4/12 | 12/12 |
| Correct positive decisions | 3/3 | 3/3 | 3/3 |
| Incorrect acceptances among incomplete cases | 8/9 | 8/9 | 0/9 |
| Incorrect acceptances among all cases | 8/12 | 8/12 | 0/12 |

The Wilson 95% intervals for correct decisions are 13.81–60.94% before and 75.75–100% after. For false acceptance across all cases the corresponding intervals are 39.06–86.19% and 0–24.25%. The repeated inputs weaken statistical independence. Correct rejection of the incomplete 100-row proposal is only evidence for rejection. A separate loopback trial measures a completed 100-row request.

### Loopback worker and Chromium

The browser panel submits three distinct objectives once per revision. One deliberately lacks the required second publisher. Its expected outcome requires all four supported rows, a partial result, no drafts and no completion claim. The other two require actual verified completion. Grading runs outside the worker. The server listens on an OS-assigned loopback port. No model calls or tokens, mail connections, human approvals, screenshots or remote pages are used. All recorded requests are GETs. The archived worker, case budgets, environment isolation and memory measurements follow the [original harness](../horizon/README.md).

| Case | [Before](browser-before.json) | [After](browser-after.json) |
|---|---|---|
| 100 eligible facilities and unsent drafts | HTTP 503 before dispatch | Resumed after a browser interruption on the second capture. 100 cited rows, 400/400 fields, 100 personalized drafts, zero duplicates. |
| Four venues from multiple sources | Incorrectly accepted two pages at one publisher | Kept four cited rows and correctly refused completion. |
| One verified change across two observations | HTTP 503 before dispatch | Two reads. Exactly one cited change matching the expected field and both values. |

| Metric | Before | After |
|---|---:|---:|
| Expected case outcomes | 0/3 | 3/3 |
| Verified completions among attainable objectives | 0/2 | 2/2 |
| False completion claims per admitted episode | 1/1 | 0/3 |
| Worker claims including retries | 1 | 4 |
| Capture steps / navigation steps / GET requests | 2 / 1 / 3 | 9 / 6 / 14 |
| Admitted episode median / nearest-rank p95 seconds | 7.0596 / 7.0596 | 11.1873 / 18.6444 |
| Peak worker / peak child RSS in KiB | 120908 / 113100 | 124984 / 120888 |

Unavailable episodes are failures in expected-outcome scoring and excluded from worker timing. The two sample mixes differ, so the timings cannot establish a speed change. Worker and child maxima are separate peaks. They cannot establish aggregate memory use. The 95% Wilson interval for 3/3 expected browser outcomes is 43.85–100%. Zero observed false successes in three admissions has an upper bound of 56.15%. One interruption recovered in one trial. This sample cannot establish a recovery rate, the Stage 4 false-success target or readiness for external use.

### Regression replays

The error message for the single-publisher case originally described a page shortfall. The follow-up commit changed the explanation to identify the actual missing source. All three related pytest browser checks passed. The [projection replay](projection-follow.json) preserved all twelve decisions and the [browser replay](browser-follow.json) preserved all three expected outcomes.

The original [nine eligibility objectives](horizon.json) and [five monitoring objectives](monitor.json) used their unchanged manifests and independent graders. [Aggregates](horizon-summary.json) record 15 worker claims across 14 episodes including one recovered interruption. Ten objectives completed and four returned the expected partial results. All 194 available rows, 885 checked fields, 153 requested drafts and three cited changes matched. The checks saw no duplicate rows, false success claims or writes. All model and token counts were zero. These archived replays used the single-source diagnostic revision. No configured dataset participates in this report route.

### Configured database duplicate controls

Self-review found that the extraction store retained the first source for a repeated identical item while the new receipt recorded its later page. The worker correctly noticed a mismatch but rejected a valid result. Conversely, when an update was suppressed by a skip or review policy, the old receipt could remain valid even after a conflicting price was observed. A price excluded from change tracking could also disappear from page deduplication.

The correction keeps the first matching observation for unchanged rows. For an agent run the page fingerprint accounts for fields excluded from change notifications. A suppressed conflict leaves the dataset policy intact, removes that identity from the task scope and records an unresolved duplicate. The agent treats that extraction as truncated. Repeating the older value cannot restore the identity in that job. An actual revision is still verifiable against its updated value and source. All changes are confined to agent receipts and capture completeness.

[Six synthetic checks](duplicates.json) on disposable SQLite include two positive controls, three stale-value decisions and a repeated-observation count check. The first revision passed 1/6 and the corrected revision passed 6/6. Expected outcomes are preserved in the exact test file identified by its digest in the result. These component checks bypass browsing and call the real persistence and receipt functions. The follow-up selection passed 188 tests with six deselected. Cases, timings and booleans were extracted from JUnit data. Private test-process details were excluded.

On the final configured extraction revision the [projection replay](projection-final.json) returned the same twelve decisions and the [browser replay](browser-final.json) returned the same three expected outcomes. The last browser trial set had 8.6127 seconds median latency and a 14.4197 second nearest-rank p95. These reruns test for regressions and add no new task types.

## Reproduction

The test host used Linux, Python 3.12.14, SQLite 3.53.1, FastAPI 0.143.3, SQLAlchemy 2.0.44, pytest 8.4.2, Playwright 1.56.0 and Chromium 141.0.7390.37. Use the backend Python environment and its installed Chromium. The worker harness uses `git archive` and `tar`, with providers disabled and temporary storage. The projection script takes a checkout path, reads its git revision and creates a temporary database in the current directory. Run from an integrated checkout containing the architecture audit and the revisions below.

~~~bash
set -e
repo="$PWD"
out=$(mktemp -d)
probe="$repo/docs/intelligence/stage4/reviews/architecture/projection.py"
printf '%s  %s\n' 2ca05090e48896812b5de5627f1cabc7d9c80c5b39d2e522edbb858720795eac "$probe" | sha256sum -c -
before=6f7a1772f4e0f4d6f27eb35d1333a04fc2489919
dep=bbf8132a77562f5ac2089d77e944e1c81cda24de
after=4bdd6d1f46491ead4adc5d102655994a49a3c8f1
follow=e712f70611b8362ef1c66b492077fd4010bab423
final=6ccaedac25a5a2ac6aa2363b2abd8de6b42933d6
for revision in "$before" "$dep" "$after" "$follow" "$final"
do
    git worktree add --detach "$out/$revision" "$revision"
    (cd "$out" && python -IB "$probe" "$out/$revision" > "projection-$revision.json")
done
for revision in "$before" "$after" "$follow" "$final"
do
    python -m scripts.adbot_gym.horizon.deliverables "$revision" "$out/browser-$revision.json"
done
python -m scripts.adbot_gym.horizon.evaluate --rev "$follow" --out "$out/horizon.json"
python -m scripts.adbot_gym.horizon.monitor "$follow" "$out/monitor.json"
python -m scripts.adbot_gym.horizon.summarize "$out"/{horizon,monitor}.json > "$out/horizon-summary.json"
~~~

The smaller shared-parser baseline had 307 passing tests with 22 deselections. The output revision passed 579 focused non-browser tests with 29 deselections and ten selected Chromium tests. The two selections differ because the latter includes more existing regression tests, the shared factual suite and new output checks. The three warnings concerned deprecated telemetry and test-client dependencies and optional SOCKS support. Deselected tests are outside these totals.

~~~bash
cd "$out/$dep/backend"
python -m pytest -q tests/test_{planning,objective_outcomes,enumeration_history,category_enumeration,structure_discovery,cardinality,qualification_report,qualification_integrity,partial_delivery,audit_outcomes}.py -m 'not browser' --tb=short
cd "$out/$after/backend"
ruff check app/agent/{deliverables,structure,discovery,dataset_review,outcomes,runner,reports,report_review,report_contract}.py app/extraction/persistence.py app/api_support.py tests/test_output*.py ../scripts/adbot_gym/horizon/deliverables.py
python -m pytest -q tests/test_{planning,objective_outcomes,enumeration_history,category_enumeration,structure_discovery,cardinality,qualification_report,qualification_integrity,partial_delivery,audit_outcomes,stage4_skill_mapping,stage4_recovery_review,extraction_first_discovery,effect_receipts,factual_obligations}.py tests/test_{extraction_privacy,output_requirements,output_dataset}.py -m 'not browser' --tb=short
python -m pytest -q tests/test_{qualification,output}_browser.py -m browser --tb=short
cd "$out/$follow/backend"
ruff check app/agent/reports.py tests/test_output_browser.py
python -m pytest -q tests/test_output_browser.py -m browser --tb=short
cd "$repo"
for revision in "$follow" "$final"
do
    backend="$out/$revision/backend"
    cp "$out/$final/backend/tests/test_output_dataset.py" "$backend/tests/test_configured_replay.py"
    (cd "$backend" && python -m pytest -q tests/test_configured_replay.py --tb=no --show-capture=no \
        -k "duplicate or ignored_field_change or revision_policy or conflicting_observation" \
        --junitxml="$out/duplicate-$revision.xml") || test "$revision" = "$follow"
    python - "$out/duplicate-$revision.xml" "$repo/docs/intelligence/stage4/deliverables/duplicates.json" "$revision" <<'PY'
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

results = list(ET.parse(sys.argv[1]).iter("testcase"))
assert len(results) == 6 and all(r.find("error") is None and r.find("skipped") is None for r in results)
expected = next(run for run in json.loads(Path(sys.argv[2]).read_text())["runs"] if run["revision"] == sys.argv[3])
assert {r.get("name"): r.find("failure") is None for r in results} == {r["name"]: r["passed"] for r in expected["cases"]}
PY
    mv "$backend/tests/test_configured_replay.py" "$out/test-configured-$revision.py"
done
cd "$out/$final/backend"
ruff check app/extraction/persistence.py tests/test_output_dataset.py
python -m pytest -q tests/test_{output_dataset,output_requirements,objective_outcomes,extraction_privacy,extraction_first_discovery,partial_delivery}.py -m 'not browser' --tb=short --show-capture=no
cd "$repo"
for revision in "$before" "$dep" "$after" "$follow" "$final"
do
    git worktree remove "$out/$revision"
done
~~~

The [workstream record](../horizon/ledger.md) tracks failed experiments, corrections and repeat measurements. The two browser panels share fixtures and should be reported separately.

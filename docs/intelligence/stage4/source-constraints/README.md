# Requested sources in read-only website questions

This work extends the [read recovery experiment](../adaptive-execution/README.md). The reviewer found that opening the right link did not guarantee that the answer came from that link. A plausible number on an index could reach verification even after the requested page returned HTTP 410. An earlier current reading could also survive the disappearance of its source during worker recovery.

## Runtime changes

[Source checks](../../../../backend/app/agent/source_scope.py) use the original objective and literal success criteria. The information route can select an ordinary, visible, allowed link for an explicit destination or attributed publication. Contradictory named requirements cause abstention. A separate document request pins the destination before reading index evidence, even if both titles match. Restoration preserves the pin. Prior permission, rate, modal and navigation guards still apply.

Discovery and verification share an ordered name and URL check. A complete name can corroborate a shorter path suffix. Distinct versions or qualifiers veto selection. An explicit, unambiguous link can identify an opaque URL where the site uses a shared title. The worker can also use an already-open source when its own identity matches. An unsupported index excerpt cannot enter automatic capture or satisfy a manual extraction. An explicit current-condition request requires the evidence to remain visible under the same observed field context. Earlier observations stay available for audit.

Publication reconciles the required source, selected link and quotation with records from that job in the existing worker transaction. Both sides of a browser action can supply an observation. A field under another heading fails replay even if its text is unchanged. Current readings are checked again against the last observation. No second navigation, provider, background service, schema migration or new permission is involved.

The bounded alternative read path also covers HTTP 400 and 501. An alternative still needs an unconstrained objective, a pre-existing allowed observation and remaining capacity for verification. HTTP 429 and 503 stay on the existing backoff path.

## Ledger

| Revision | Observation or decision |
|---|---|
| `4ed08ab9dc0d145a75c01137810654ba68863f2b` | Starting website worker. The first nine author controls passed 1/9. Independent web replay found three distractor-based false completions. |
| `4794c99b4f5e0c0f398a5c51d6111a423450e532` | All nine initial controls passed. Independent review found an overbroad formatting prefix and an under-matched path suffix. Three of 14 follow-up identity and freshness checks failed, including a moved URL. |
| `3070d9c0440cda259971071a08d4cb974574ebeb` | Shared identity checks and durable quote replay. The 38 controls then present passed. The subsequently added same-title index probe failed after a single step. |
| `e032cabe11c1acf0df087b8c0e38da1a44587c52` | Pinned explicit destinations before index capture. Added date, location and presentation guards and tested manual extraction, model substitution and changed step receipts. [Replay](intermediate.json) passed 11/11, then an independent edition test found a false verification. |
| `d2606a17e86754588dee78506255b53a7dc8cd49` | Symmetric numeric qualifier check. Bare edition and URL variants improved from 5/16 to 16/16. Four new short descriptor cases still failed. [Replay](bare-editions.json) passed 11/11. |
| `0b1b1c7d8f06ceb729daeece2d149898d587b812` | A short edition descriptor can corroborate an exact full name on the opposite surface. The 24 [edition controls](../../../../backend/tests/test_source_editions.py) and 11 common browser controls passed. |

An exploratory first fixture used a noun that also denotes a registration action. Existing conservative routing kept those requests outside the factual route. The measurement panel uses a different document noun on both revisions and does not establish coverage of these ambiguous operation words.

## Controlled comparison

[Control definitions](../../../../backend/tests/test_source_constraints.py) · [Before](before.json) · [After](after.json) · [Summary](summary.json)

The comparison uses 11 loopback conditions, one factual objective family, one attempt each per revision. Both arms use identical synthetic controls and browser limits. The authors saw these controls during development. They measure regressions within this family. The proposer picks the first numeric excerpt. The simulated verifier endorses the proposed citation, including a plausible distractor. One injected decision attempts to substitute a different source. The host checks the public response, the durable task, the evidence and its step, receipt validity, citation location and actual fixture requests.

| Metric | Starting revision | Final revision |
|---|---:|---:|
| Correct verified answers | 1/5 | 5/5 |
| Correctly withheld | 0/6 | 6/6 |
| False completions per attempt | 7/11 | 0/11 |
| Simulated synthesis and verification calls | 11 + 11 | 5 + 5 |
| Simulated decision calls | 0 | 9 |
| Worker steps | 19 | 23 |
| Loopback HTTP requests | 16 | 18 |
| Non-GET requests and unrelated-link visits | 0 and 0 | 0 and 0 |
| Median and nearest-rank p95 per control | 6.188 s and 10.939 s | 3.726 s and 6.492 s |
| Peak child RSS, KiB | 133,412 | 134,656 |

A false completion is a completed job with an absent required source, incorrect answer or wrong citation path. Two additional reads inspected the named document on attributed questions. Unanswerable conditions also spent steps confirming the blockage. The procedure counts simulated proposals and reviews at the runner boundary, bypassing provider accounting. Actual model tokens and charges are unmeasured. There was no remote inference. Timings include per-control fixture setup, browser execution and teardown. The 11-row p95 is the maximum. The memory measure is the maximum child RSS returned by Linux, excluding aggregate simultaneous browser memory. Host contention varied between sequential runs, so these data cannot establish a speedup.

Wilson 95% intervals for the observed false completion proportions are 35.38–84.83% and 0–25.88%. They are descriptive only because the conditions share the objective and site. No independent population rate or Stage 4 acceptance threshold follows from them.

In the independent review, the earlier 23-condition web run on `3070d9c` yielded 11/12 exact answers, 10/10 correct withholdings and one excluded diagnostic. The remaining answerable HTTP 503 stayed subject to service backoff. On `e032cab`, a separately disclosed period question still lacked coverage support. The interruption case with a missing current source returned no claims. A later three-way edition comparison improved from 1/2 to 2/2 exact answers and from 1/3 to 0/3 false completions on `0b1b1c7`. These panels have different histories of disclosure. They are reported separately from this author-visible comparison.

## Reproduction

Linux x86-64, Python 3.12.14, Playwright 1.56.0 with Chromium, SQLAlchemy 2.0.44, pytest 8.4.2 and Ruff 0.14.0. Use the repository's installed backend test environment and browser. The script exports the selected revision's backend and required test helpers into a temporary directory. It clears inherited AdBot and pytest settings, uses disposable SQLite databases and binds the fixture on an ephemeral loopback port. The controls use an autonomous three-step task, no form, search, downloads, screenshots, session persistence, prior memory, browser retries or live inference.

Run from the repository root with both git objects available.

```bash
study=docs/intelligence/stage4/source-constraints
out=$(mktemp -d)
nice -n 9 python -IB "$study/replay.py" 4ed08ab9dc0d145a75c01137810654ba68863f2b "$out/before.json"
nice -n 9 python -IB "$study/replay.py" 0b1b1c7d8f06ceb729daeece2d149898d587b812 "$out/after.json"
python -IB "$study/compare.py" "$out/before.json" "$out/after.json"
python -IB "$study/compare.py" "$study/before.json" "$study/after.json" | cmp - "$study/summary.json"
cd backend
nice -n 9 python -m pytest -q -m 'not browser' tests/test_source_{constraints,editions}.py tests/test_{adaptation,factual_lookup,factual_routes_and_obligations,partial_answer_scope,partial_delivery,progress_recovery,publication_authority,review_partial_excerpts}.py
nice -n 9 python -m pytest -q -m browser tests/test_source_constraints.py
nice -n 9 python -m pytest -q -m browser tests/test_factual_lookup.py
```

On the final revision 229 focused non-browser checks passed. The 17 browser checks excluded from that invocation ran separately. All 11 browser replay controls, one additional publication receipt mutation test and five existing factual lookup browser tests passed. The mutation test reran the shared-title scenario, so it adds no distinct benchmark objective. To avoid collisions with concurrent suites, the five existing browser tests used the unchanged factual test module with only the two loopback fixture ports substituted in temporary copies of the helper and conftest. The commands use the repository defaults on an idle machine. Ruff passed for the changed Python files. No CI result was consulted.

## Remaining limits

The named-source shortcut is for single-document factual questions in a bounded English grammar. It does not resolve arbitrary aliases, multiple required publications, all date ranges, all place names or multi-document comparisons. A page title, ordinary link or URL can establish document identity within the authorized site. These signals do not authenticate its publisher. The observed browser cannot establish factual truth outside the source. The latest visible quote rule can conservatively reject a changed rendering or contradictory observation. It does not poll the site after the last observation. Archived unsupported named answers without an anchor cannot qualify as fresh verified answers. The public research service has a separate evidence model. This change is limited to website tasks.

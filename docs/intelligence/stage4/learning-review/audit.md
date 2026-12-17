# Independent review before runtime changes

I reviewed the integrated rehearsal at f39721e14ead44839687cbe5795cd47dd8eb2938 on 2026-12-17 UTC. The review covers memory ingestion, retrieval and correction, provenance, deletion, worker episodes, experience summaries and the reviewed table skill. It uses local synthetic tasks, SQLite and disabled providers. Service, browser, live inference and restored production data are outside this review.

## Reproduced test isolation failure

All eight memory screening variants passed in a fresh process. Running just the outbound manager construction from an earlier test in the same process caused all eight to fail when inserting their benign control sentence. The synthetic manager extends the process redaction registry. A later test inherited those extra registrations. The first assertion about rejecting the untrusted instruction passed in both orders. This explains the eight failures without weakening memory screening.

The paired replay archives the requested code revision, exercises the original test assertions and writes only call statuses. It substitutes an inert server object and stops the outbound case immediately after registration. The setup-only skip is intentional and gives no outbound coverage. Raw statuses are in order-before.jsonl.

Run each case from the repository root with the backend Python dependencies installed.

~~~sh
unset ADBOT_GROQ_API_KEY
python docs/intelligence/stage4/learning-review/replay.py f39721e14ead44839687cbe5795cd47dd8eb2938 alone
python docs/intelligence/stage4/learning-review/replay.py f39721e14ead44839687cbe5795cd47dd8eb2938 ordered
~~~

The fixture change will copy the existing registry for each test and restore it during teardown. It must retain preexisting registrations and continue rejecting newly registered values within the test. No production redaction behavior changes.

## Runtime review questions

* Does an explicit correction preserve the source retention ceiling, validity, scope, provenance and deletion guarantees across a later read or recovery? Can a retired correction be made current again?
* Does the bounded lexical lane spend its candidate allowance on unrelated substrings before the whole-token scorer runs?
* Do retained outcomes and strategy summaries remain consistent with the worker receipt and current opt-out? Does withdrawal of training evidence prevent reusing an already proposed mapping?
* Can new experience grant its own permissions, be promoted without independent checks, or alter an existing baseline when those checks fail?

These are open questions at baseline. The follow-up report gives separate measurements and remaining limitations.

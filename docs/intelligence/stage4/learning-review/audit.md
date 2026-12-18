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

## Runtime reproductions before production changes

The fixture-only revision 8094ee14831b344757a2cbe26b99a2217103abf9 preserved all runtime code. The order replay then passed all eight controls in both orders, with the synthetic construction skip kept separate. The review test file was frozen against this revision before editing production code. It had 2 passing redaction controls and 26 failing regression probes.

* Seven correction cases lost a one-day retention ceiling, a validity end or source links, activated a noncurrent fact, or reopened a superseded, archived or expired entry.
* Three retrieval cases exhausted the ten-candidate lexical lane on longer words or missed a Unicode case variant. Whole-token scoring runs too late if the correct row is absent from that lane.
* Nine checkpoint cases returned historical hints or attempted a simulated embedding dispatch after cancellation or opt-out. One case revokes opt-in during the await. The async stub performs no I/O.
* Five experience cases double-counted one failed task after retry or accepted inconsistent restored metadata. A repeated observation could trigger a recommendation intended for two failures.
* Two mapping cases allowed promotion or execution recheck after losing the source episode provenance. The retained training task and its verified capture were otherwise unchanged.

These are constructed regression probes. They share fixtures and are unsuitable for estimating field error rates. The original development latency probe supplies an independent timing control on 240 records, 24 queries per sweep and three measured sweeps after one warmup. It uses SQLite, disables models and embeddings, and allows 100 candidates and 600 bytes per context. The raw files retain all samples.

## Second review after the first repairs

The first runtime revision 76de7d601c6105842a4bbc70e3bf2c9cdcfccd1a passed 205 selected local tests. I then independently exercised the restored runner, reviewed mapping and consolidation paths with 25 follow-up cases. The rehearsal passed 5. The first repair passed 6, including rollback of a rejected correction inside an outer transaction. Both preserved the existing approval quarantine and explicit opt-in controls.

The remaining failures included restored string and numeric flags admitted as agent consent, cached legacy hints after revocation or lease transfer, lexical lookup on an expired lease, incorrect attribution of an earlier observation to a later source, two Unicode casefold expansions and mismatches between the modern terminal receipt and retained output. These cases are recorded in recovery-before.jsonl and recovery-first.jsonl. They are separate from the initial review cases.

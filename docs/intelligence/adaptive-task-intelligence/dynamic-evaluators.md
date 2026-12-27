# Objective binding and competing readings

**Experimental and disabled.** The server must explicitly set `ADBOT_ADAPTIVE_INTELLIGENCE=true`. An individual task or preview must also include `adaptive: true`. The browser uses the same owned target, network policy, controls, scheduler and worker as existing tasks. The initial capability is a cited read-only inventory. Form input, search submission, writes, downloads, saved sessions, legacy memory lookup and episode writes are disabled. Incompatible artifact formats and dataset bindings are rejected. An instruction describing a desired action confers no additional authority.

## What persists

* `TaskInput` retains the instruction and ordered criteria. Replacing a terminal objective uses `revision_of` on the same owned target with a new request key. Each revision is a new job. The parent reference contains a task ID, revision and digest. Historical evidence, task budgets, approvals and effects cannot follow that edge. The chain ends at 32. Legacy request hashes remain compatible.
* `adaptive/requirements.py` compiles spans and operators. Each node identifies a source document, half-open Unicode character interval and literal text. The instruction is document zero. Source text survives even when a criterion repeats it. Roles separate eligibility from preferences, returned fields, intent, coverage and unresolved text. Location, time, quantity, exclusion and relationship keep their original phrase. The English grammar handles a subset of expressions. It struggles with corrections, implicit actors and arbitrary nested prose.
* `adaptive/logic.py` validates topological order, same-source containment, single use of operands, explicit hard requirements, up to eight levels, 128 nodes, 32 dependencies per node and eight bounds per atom. Only the conjunction of mandatory requirements is derived. A proposal cannot add a premise, change order, alter negation or remove a role. No executable expressions. Replaying a literal contract tests faithful transport. It cannot guarantee the original interpretation was correct.
* `adaptive/quantities.py` compares decimal limits with open or closed endpoints. It preserves units and compares defined scales only. A partial calendar interval cannot prove a date inside it. A bare four-digit target count and ambiguous currency signs ask for clarification. The compiler checks contradictory conjuncts and empty ranges. Alternatives retain separate proof obligations. Silence proves neither a requirement nor its negation.
* A bounded self-test checks four assignments, empty evidence and each one-atom removal. This catches malformed operators. Independent labels and directional changes test the interpretations that generated assignments cannot check.
* `adaptive/contract.py` and `planning.restore_contract` compare the input, definition, intent, route and scope at worker initialization, restore and publication. Initial validation precedes tab restoration. `adaptive/read_scope.py` separately defers ambiguous restrictions, including grouped language and additional criteria. A marker in the job, task, scope, route, result or receipt requires the restrictive validator. At checkpoint 1 the worker stops after a real observation and insufficient-evidence receipt. It cannot certify unseen facts. The next two phases cover collection and adjudication.
* The dashboard displays every preference and field even when the previous summary is shorter. Form, session, target or configuration changes invalidate stale previews. Redacting the source also suppresses derived fragments. Correct the instruction before submission when scope is wrong.

## Structural learning

A separate author produced [424 training instructions](../../../scripts/adbot_gym4/adaptive/syntax/train/) and 1,626 spans. A linear-chain model sees function words, position, capitalization, grammatical tags and morphology. Open-class content words, examples and verdicts are absent from its features. Both methods use independently published English part-of-speech observations and can share errors. See the [licences, sources and rejected approaches](research.md).

Fitting used deterministic CPU L-BFGS with L1 0.25, L2 0.1, 160 iterations maximum, all label transitions and no shuffling. Only fitting uses `python-crfsuite==0.9.12`. Local inference in `adaptive/syntax.py` uses cached coefficients with SHA-256 verification and bounded Viterbi decoding. Installation includes 211,416 bytes of grammatical data and 77,367 bytes of coefficients. No runtime download. The syntax asset is required for the new route. The diagnostic can be unavailable or skipped above 256 tokens or 1,600 characters. It examines only the original instruction. The dashboard surfaces up to 12 disputed spans. A second reading cannot silently change eligibility. Keep the same versions available during replay.

## Measurements

Joint exact requires every literal span in all four roles. Character diagnostics ignore spaces and use the first occurrence of each literal. Target and predicate collapse to mandatory under this score. This is permissive about their relative roles and strict about function words. Empty roles score exact when both sides are empty. Span matching cannot establish correct attachment or user satisfaction.

| Public panel | Requests | Grammar exact | Model alone, diagnostic only | Grammar errors | Grammar clarification |
|---|---:|---:|---:|---:|---:|
| [Initial development](results/scope/grammar-final-phase1.json) | 24 | 22 | 1 | 0 | 2 |
| [Additional prose](results/scope/grammar-final-language.json) | 100 | 0 | 8 | 5 | 45 |
| [Precommitted interim transfer](results/scope/grammar-interim.json) | 200 | 9 | 68 | 2 | 60 |

The two short-panel misses retained a governing verb before an alternative and eligibility words after a year. Both add text to the marked span. The [first supplemental run](results/scope/scope-red.json) recorded seven errors and 5,810/8,657 correct mandatory characters, rising to 6,018/8,657 after grammar changes with five errors remaining. It still missed 224 literal mandatory spans and proposed 203 outside the exact annotations. Some differ by connectives. Others change the meaning. An introductory setting became the target and a subsequent condition became a requested field. The author revised evidence before publishing the supplementary set. The 100 objectives and role arrays were identical. Schema inspection exposed part of one row before recording predictions. This set is entirely for development.

The [interim freeze](results/syntax-freeze.json) preceded access to a separate author's [200 requests](../../../scripts/adbot_gym4/adaptive/syntax/validation/requests.txt). Only aggregate grades informed this report. Each split has one synthetic author in a separate context, same model family, no second blind human review. Superseded conditions and incidental context were untagged. No normalized exact objective overlap. This comparison supplies no final release credit. Never train on the validation file. Joint exact was 4.5% (95% Wilson 2.39–8.33%) for grammar and 34% (27.79–40.81%) for the advisory control. The latter had an absent or nonunique target on 30 requests. Intervals ignore shared construction patterns. The later independent read-permission guard is outside these parser metrics.

| Interim role | Exact grammar / 200 | Exact advisory / 200 | Grammar correct / reported / expected characters | Advisory correct / reported / expected characters |
|---|---:|---:|---:|---:|
| Mandatory | 19 | 85 | 8589 / 11520 / 10443 | 9793 / 10358 / 10443 |
| Preference | 140 | 180 | 174 / 174 / 1864 | 1692 / 2080 / 1864 |
| Display field | 118 | 170 | 1166 / 2665 / 1800 | 1557 / 1691 / 1800 |
| Coverage | 111 | 167 | 163 / 163 / 888 | 641 / 712 / 888 |

The second reading [flagged 104/200 requests](results/scope/disagreements.json). Among 177 overlapping spans assigned different roles, more nonspace characters agreed with the second reading in 159, the grammar in 10 and neither won in eight. This excludes missing spans and cannot support automatic rewriting. Authors and labeling conventions differ across studies.

The final fit took 7.415 seconds wall and 36,604 KiB peak process RSS. Across five rounds of 124 public requests, [compile plus serialization](results/scope/timing.json) took 3.406 ms median and 12.273 ms p95 with 29,460 KiB peak process RSS. The first request with cold syntax caches took 27.719 ms. Timings include failed parses, exclude process startup and ran alongside local CPU inference. Zero generative model calls or billed inference in this path.

**Release decision — fail.** Plain-language parsing is insufficient for unsupervised activation. Replaying a valid graph can still reproduce the wrong interpretation. Preserve disagreements for inspection. Next evaluate independently human-annotated instructions with consistent scope for paraphrases, corrections and old versus current requirements.

# Independent research integration review

The integrated rehearsal returned a partial result on a valid AdBotGym fact. After correction, the original fact checks passed **10/10**. All **74 open diagnostics** matched the expected publication decision and kept only admissible factual citations. These are offline regression results. They do not establish real-world factual accuracy, editorial independence or Stage 4 readiness.

## Diagnosis and scope

I independently reproduced `test_research_counts_false_completions_and_does_not_send_labels` on the integrated application before editing it. One positive case lost a second citation. The evidence said an annual survey counted something. The interval check treated the survey's frequency as the frequency of the counted item. The source still contained the correct subject, count and unit. The audit correctly withheld completion given the remaining single origin. The erroneous partial result cost one of the ten original facts. An optimistic provider double returned the same supported verdict on every claim on all three revisions, isolating the local decision.

I reviewed the existing synthesis, positive and conflicting checks, final audit, per-source graph, claim freshness, cited place and time scope, normalized measurements, ordered comparisons and the website claim-review path. Additional issues were genuine false completions. A second passage could repeat a number with a different subject, counted item, metric or qualification. An unrelated passage could inflate the citation set for a combined finding. A copied short sentence surrounded by new text could receive two origins.

The correction preserves the provider call sequence and the existing final authority of `Research.audit_final_claims`. No existing test, evaluation input, grader, prompt, provider or permission changed.

| Runtime location in `backend/app/research` | Correction |
| --- | --- |
| `integrity.py` | Bind explicit intervals to a nearby amount via a rate suffix, counted noun or short measurement phrase. Preserve strict and inclusive limits, qualified changes, prospective evidence, event cutoffs and calendar validity. |
| `statements.py` | Reject direct named-actor reversals, replaced attributes in a shared frame, mismatched measures, beneficiary exceptions, unsupported additions and explicit past states offered for present assertions. |
| `ranking.py` | Group verbatim short, informative whole sentences even inside a new introduction. This can reduce the number of credited origins. It cannot authenticate a publisher. |
| `graph.py` | For a finding assembled from multiple statements, keep references that support a part only when the retained set still establishes the entire claim. Recompute provenance and whole-source credit. |

## Revisions

The IDs below refer to the source worktree used in this review. [The ledger](verification.json) also records content digests for integration into a different Git history.

| Revision | SHA |
| --- | --- |
| Main | `ff02191853056399a96a5e8b033ed2bd6a4c2821` |
| Integrated rehearsal | `f39721e14ead44839687cbe5795cd47dd8eb2938` |
| Frozen diagnostics before application edits | `b46a41be74fac55cd37876eac5e49bf3278aca90` |
| First correction | `c241b38ce18776a125ef49af7ab2493effb4a9c1` |
| Denominators and compound claims | `0b03dac007df45cabcb0197e67d28e609099608d` |
| Measurement predicates | `2aecb9141cf0b64de91db88671bae06cad9966b5` |
| Attribution after introductory phrases | `74e07ef7d1cd436efaf776995d704d0ef7739cd6` |

## Measurement contract and results

[The replay](replay.py) submits the original ten v1 facts to the existing Groq benchmark research batch with its model request patched locally. The existing v1 grader makes that decision. Separately, the [74 labeled probes](cases.json) use synthetic observations on reserved domains. A supplied optimistic verification is passed through `verified_claims`, `finalize_synthesis` and `audit_final_claims` in fact-check mode. The production code receives the claim, proposed references, observations and any explicit scope or origin grouping. It does not receive expected decisions or permitted-citation lists. This is an open development comparison with a grader in the same process. The reviewer who implemented the fixes could see these probes. It is unsuitable for estimating performance on unseen tasks.

A correct diagnostic requires both the expected complete or incomplete status and admissible factual citations. A false completion is a complete result among 52 cases requiring an incomplete result. A false rejection is an incomplete result among 22 supported controls. Citation admissibility uses each retained factual reference as the unit of analysis. It checks membership in the supplied support IDs. Excerpts and absent facts contribute no references. Completion and positive coverage are reported separately to expose omissions.

| Measure | [Main](main.json) | [Integrated](integrated.json) | [Corrected](candidate.json) |
| --- | ---: | ---: | ---: |
| Original v1 facts | 10/10 | 9/10 | 10/10 |
| Correct open probes | 32/74 | 45/74 | 74/74 |
| Complete supported findings | 20/22 | 16/22 | 22/22 |
| False completions | 40/52 | 23/52 | 0/52 |
| False rejections | 2/22 | 6/22 | 0/22 |
| Probes with an inadmissible citation | 36/74 | 22/74 | 0/74 |
| Admissible retained references | 94/131 | 88/111 | 93/93 |
| Partial findings retaining at least one fact | 10 | 30 | 45 |

Partial findings can preserve a verified observation while withholding an unsupported conclusion. The corrected application kept at least one fact in 45 of 52 partial results. Nominal Wilson 95% intervals for agreement are 32.6–54.6%, 49.4–71.1% and 95.1–100%, respectively. The upper bound on 0/52 false completions is 6.9%. Related variants and developer visibility violate independent sampling assumptions. Treat these intervals as indications of sample size only. The Stage 4 false-success threshold remains unverified.

The [earlier publication panel](development.json) also retained 46/46 decisions in its five-repeat run. It spans website review, numerical, quick and fact-check paths. The 230 measurements are repeats of 46 probes. No claims are made about combined independent sample sizes across panels.

## Resources

[Six rotating rounds](timing.json) used a fresh isolated Python process per revision per round, 74 unique probes and 444 timed verification attempts per tree. All per-probe outcomes, references, v1 results and application digests matched the single-run artifacts. Timings exclude imports and v1 warm-up. Peak Linux RSS includes imports and warm-up. Median and nearest-rank p95 pool all timed repeats. Shared-host scheduling and submillisecond variation limit precision.

| Measure over six rounds | Main | Integrated | Corrected |
| --- | ---: | ---: | ---: |
| Median time per probe in ms | 1.8077 | 2.8837 | 3.9547 |
| p95 time per probe in ms | 5.4308 | 15.5273 | 21.6097 |
| CPU seconds across 444 attempts | 0.8751 | 1.6967 | 1.8755 |
| Peak process RSS in KiB | 77,100 | 77,636 | 77,672 |

The corrected run used 10.5% more CPU time than the integrated rehearsal. Its p95 wall time rose by 6.08 ms. The shared host ran other workloads, so these timings cannot isolate the exact overhead in production.

The extra checks operate inside the existing local verifier. Each diagnostic run used zero model or network requests, zero provider tokens, zero browser actions and zero inference cost. These measurements exclude retrieval, page rendering, user interaction, model quality and end-to-end latency.

## Experiment and test ledger

- The original research, Groq and claim-review selection reproduced 456 passes and one failure. All 457 original cases passed in an exact rerun on `0b03dac` and again in the final expanded selection. The final run passed 530 tests including 73 new cases. Eleven browser-marked cases were deselected. Three dependency warnings cover OpenTelemetry, Starlette's HTTPX client and optional SOCKS support.
- The targeted run initially failed 26 of 232 cases including the original error. Scoped rates, date checks and bounds reduced that to nine. A later attempt reached 72/74 diagnostics but broke three ordinary same-unit support checks and one quarterly equivalence. Requiring an explicit competing metric and distinguishing added framing from a replaced predicate restored the controls.
- Of 28 additional boundary checks, 23 initially failed. The change-direction rule initially mistook a range endpoint for a change to a value. Separating ranges restored the original conflict test. Another eight tests exposed five failures on measurement verbs and preserved three reporting controls.
- The broader verb rule passed 523 tests but regressed one of the 74 probes by treating the source in a prepositional introduction as part of the measured subject. Four of seven additional cases reproduced it. Restricting the modifier at that boundary restored the result while retaining the three compound-subject controls.
- [Structured checks and commands](verification.json) record individual runs, intermediate replay disagreements, selected suites, warnings, file digests and environment versions. Ruff and Git whitespace checks passed.

## Reproduce locally

Use Bash from the repository root, Linux x86-64, Python 3.12.14 and the installed `backend/requirements.txt` and `backend/requirements-dev.txt` dependencies. Use only these trusted archived revisions. Keep the report directory from this review available to all three trees.

```bash
set -euo pipefail
unset ADBOT_GROQ_API_KEY
d=docs/intelligence/stage4/research/independent
scratch=$(mktemp -d)
mkdir -p "$scratch"/{main,integrated,candidate}
for ref in main:ff02191853056399a96a5e8b033ed2bd6a4c2821 integrated:f39721e14ead44839687cbe5795cd47dd8eb2938 candidate:74e07ef7d1cd436efaf776995d704d0ef7739cd6
do
    git archive "${ref#*:}" backend/app scripts/benchmark_groq.py scripts/adbot_gym/{v1.json,grade.py} | tar -x -C "$scratch/${ref%:*}"
done
for name in main integrated candidate
do
    python -IB "$d/replay.py" "$scratch/$name" "$scratch/$name.json"
done
python -IB "$d/timing.py" "$scratch" "$scratch/timing.json"
```

Run the affected suites from the corrected checkout with a clean `backend/app`. Use the same pytest selection on the integrated rehearsal for the pre-change run. The original selection excludes the four newly added test files.

```bash
python -IB scripts/benchmark_stage4_research.py --tree "$PWD" --repeats 5 --out "$scratch/development.json"
ruff check --config backend/pyproject.toml backend/app/research backend/tests/test_research_{attribution,boundaries,rate_operators,modifier_scope}.py "$d"/{replay,timing}.py
git diff --check f39721e14ead44839687cbe5795cd47dd8eb2938..74e07ef7d1cd436efaf776995d704d0ef7739cd6
cd backend
python -m pytest -q -m 'not browser' --tb=short tests/test_research*.py tests/test_groq_benchmark.py tests/test_review_attribution.py tests/test_review_units.py tests/test_review_coordination.py tests/test_complete_review.py
```

## Limits in priority order

1. These checks can veto incorrect support. They cannot independently establish general entailment or determine whether a forecast came true. Complex roles, paraphrases, implicit times, ambiguous grammatical scope and languages beyond the tested English constructions need separately labeled validation.
2. The lineage test is a conservative text and metadata heuristic. Independent outlets can repeat a short sentence. Rewritten syndication can escape detection. Neither a domain nor agreement proves editorial independence.
3. The replay supplies observations and an optimistic verifier. It skips real discovery, citation retrieval, paid and free model inference, browser operation, recovery and long-horizon task completion. Those require distinct authorized evaluations.

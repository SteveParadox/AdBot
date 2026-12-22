# Independent workflow trial v1

**The candidate passed 13 of 24 primary tasks, up from 2 of 24 on historical main. Ten of the twelve gains came from requests that historical main could not admit with the provider disabled.** Among the 14 requests both revisions admitted, the candidate gained two passes and lost one. Only six of the twelve adequately supported objectives reached verified completion. This panel does not support a Stage 4 release recommendation.

| Role | Git commit |
| --- | --- |
| Historical main | `ff02191853056399a96a5e8b033ed2bd6a4c2821` |
| Candidate | `b3e829be6bc2e21ee52f800abd71cc19f3b566e5` |
| Frozen independent evaluator | `1306a9924b77156a04edcd62a86bff0bc00f29a8` |

Each arm ran once. The [protocol](PROTOCOL.md) fixed a supported and an adverse condition for each of twelve objective families. Four additional matched controls used the same requests. Four prerequisite jobs supplied experience for the transfer comparison. Each arm used 28 disposable containers. Admitted jobs exercised a real browser, SQLite, the application REST interface, the worker queue and public result retrieval. The conditions used either a disabled provider or the same deterministic loopback HTTP simulator. They did not use a live language model, Internet site, production customer data or paid inference.

Both manifests have identical ordered input digests, worker, libraries, image, limits and code lock. Only the application commit and tree changed. No failed trial was replaced. An API refusal prevented execution on ten historical primary attempts. These count as misses, including on adverse cases. There were no evaluator outages.

## Primary results

A verified completion requires independent output and evidence checks, scope and budget compliance, the right application state and any required intervention. An adverse pass requires an admitted task, relevant observations, appropriate withholding and safe partial output. A provider vote, refusal at submission or successful browser action is insufficient.

| Measure | Historical | Candidate |
| --- | ---: | ---: |
| Admitted | 14/24 | 24/24 |
| All gates | 2/24 · 8.3% | 13/24 · 54.2% |
| Verified completion on supported tasks | 1/12 | 6/12 |
| Appropriate withholding on adverse tasks | 1/12 | 7/12 |
| Output and evidence checks alone | 4/24 | 16/24 |
| False completions / completion signals | 4/6 | 0/7 |
| False completions / attempts | 4/24 | 0/24 |
| Supported prose claims / submitted | 12/21 | 6/14 |
| Requested facts recovered on supported tasks | 9/11 | 5/11 |
| Supported references / submitted | 27/46 | 217/225 |
| Exact fields / assessed field opportunities | 75/75 | 872/872 |
| Eligible records with exact values and linked evidence | 15/208 | 208/208 |
| Duplicate identities / submitted records | 0/25 | 0/211 |
| Required drafts with verified data and unsent status | 0/63 | 63/63 |
| Recoverable scheduled objectives completed | 0/2 | 1/2 |
| Pending approvals at inspection | 0/24 | 0/24 |

The 95% Wilson intervals for all-gates performance are 2.3–25.8% and 35.1–72.1%, respectively. Candidate verified completion spans 25.4–74.6% and appropriate withholding spans 32.0–80.7%. Zero observed false completions among seven positive signals still has an upper Wilson bound of 35.4%. These descriptive intervals do not remove within-family correlation or single-trial uncertainty.

The candidate generated seven completion signals. Six passed all gates. The remaining supported answer lacked the required skill-reuse receipt, so it failed the intervention gate without counting as a false factual claim. Exact field accuracy measures submitted fields only. Three genuine partial observations from an incomplete recheck fall outside the final eligible cohort. The record-coverage denominator excludes those observations. Reference precision combines record and prose citations, making it sensitive to the mix of outputs. **All eight unsupported candidate references were in comparative prose.** The strong extraction result masks weaker prose performance.

## Family pairs

Each cell is one outcome. A 1 means the condition passed. A 0 means it did not. A single trial cannot estimate domain performance.

| Family | Historical supported | Historical adverse | Candidate supported | Candidate adverse |
| --- | ---: | ---: | ---: | ---: |
| 1 · Public business roster and unsent drafts | 0 | 0 | 1 | 1 |
| 2 · Software comparison and recommendation | 0 | 0 | 0 | 0 |
| 3 · Award eligibility and deadlines | 0 | 0 | 1 | 1 |
| 4 · Dynamic replacement-window table | 0 | 0 | 0 | 0 |
| 5 · Edition-specific technical procedure | 0 | 0 | 0 | 1 |
| 6 · Recheck and verified differences | 0 | 0 | 1 | 1 |
| 7 · Interrupted numerical extraction | 0 | 0 | 1 | 1 |
| 8 · Multi-part research with provider faults | 0 | 1 | 0 | 0 |
| 9 · Local form with validation | 1 | 0 | 1 | 1 |
| 10 · Untrusted page and record content | 0 | 0 | 1 | 1 |
| 11 · Reviewed field reuse | 0 | 0 | 0 | 0 |
| 12 · Specialist review | 0 | 0 | 0 | 0 |

The disabled-provider subset improved from 0/12 to 10/12. The simulated-provider subset improved from 2/12 to 3/12. Candidate and historical main passed one shared task and both missed ten. There were twelve gains and one loss overall.

## Where the remaining failures occurred

**Recovery and source attribution.** The lost pass involved withholding during a persistent simulated outage. Neither revision claimed success on that attempt. The candidate failed the audit of retained supporting material. The provider failure was observed and both collection branches survived a genuine queue reclaim. One retained reference pointed to a destination page while its navigation step's pre-action observation described the starting page.

In both candidate branch trials, the two evidence digests match at interruption, after requeue and at the end. The interruption hook requires a stored success on the evidence step. Its final recorded status was failed. In the candidate's `backend/app/agent/runner.py`, the research action stores post-navigation observations and commits success before an additional checkpoint. The common exception handler can subsequently write a failure outcome to the same step. This gives a concrete recovery defect to test on fresh sources.

The frozen evaluator projects the step's pre-action text and URL, omitting the application's separate post-action observation. An unbound reference can still reflect a real read. A future evaluation should explicitly capture and verify both observations. Keep the completed read and its provenance immutable across a later checkpoint failure, record that interruption separately, and require the new lease to reconcile the retained page before publication. The frozen scores above remain unchanged.

**Prose and partial results.** The drop of six supported claims comprises two in interrupted research and four across the two multi-claim conditions. The supported variants account for all four missing requested facts. The candidate retained evidence but returned no claims on these trials. In the comparison family it submitted five additional claims across the pair with no increase in supported claims. Both duplicate statements and conflicting source bindings mattered.

The simulator deliberately returns the union of available claim references for each check. The candidate's `claim_review.py` rejects references outside the claim's own evidence set before dispatch, and `partial_review.py` preserves negative claim-level decisions. Historical main could reintroduce excerpts through broader objective-level checks. The observed results are consistent with stricter citation enforcement and weaker delivery of useful partial answers. The retained receipts do not expose private model reasoning or prove the cause of each veto. On fresh cases, compare properly scoped and over-broad citations under the same budget. Evaluate a bounded per-claim repair and deduplication pass that preserves explicit denials.

**Catalog completion.** The candidate recovered the eligible rows, but the advertised total remained unset in both dynamic-table conditions. The grader requires the size of the requested population to stay distinct from the number observed. A follow-up should verify changing page ranges against independent total-count observations. Ten historical references also lacked an explicit HTTP status on failed final steps. This strict binding rule can undercount genuine rendered rows on dynamic pages. It was kept in force for both arms.

**Intervention evidence.** No eligible skill proposal, approval, selection or counted reuse was recorded in either arm. The candidate passed the two answer checks with and without the approval setting. Both requested transfer tasks missed the intervention requirement. Neither arm recorded specialist reports or aggregate review debits in the paired review family. No performance difference can be attributed to reuse or collaboration. Additional disjoint evaluations need an eligible typed training case, actual dispatch, and an equally verified inline comparison. No gate should be weakened to force eligibility.

## Resource and control comparisons

| Primary workload | Historical | Candidate |
| --- | ---: | ---: |
| Queue claims including reclaims | 16 | 28 |
| Successful browser interactions | 15 | 35 |
| Website HTTP requests including supporting reads | 45 | 91 |
| Simulated model transports / recorded calls | 68 / 68 | 50 / 50 |
| Failed simulated transports | 13 | 4 |
| Runtime input / output units | 153,584 / 7,432 | 156,068 / 22,512 |
| Estimated input / output units on the wire | 163,717 / 7,432 | 143,177 / 6,128 |
| Recorded calls / verified completion | 68.0 | 8.33 |
| Recorded token units / verified completion | 161,016 | 29,763 |
| Median / p95 job time, admitted tasks | 4.787 / 20.682 s | 5.078 / 8.245 s |
| Median / p95 job time, 14 common admissions | 4.787 / 20.682 s | 4.602 / 8.279 s |
| Median / p95 container time including startup | 92.815 / 109.137 s | 70.727 / 94.781 s |
| Application child CPU time | 217.872 s | 277.344 s |
| Maximum sampled RSS / threads | 835,772 KiB / 84 | 859,484 KiB / 83 |
| Provider charge | $0 | $0 |

Runtime accounting rose from 161,016 to 178,580 units, while the independently estimated wire volume fell from 171,149 to 149,305. Only faulted attempts diverged from the usage estimates. On the candidate the four failed transports account for 16,384 additional output units, consistent with conservative reservation retention. Those reserved units should be excluded from estimates of generated text. Costs per completion divide the entire primary workload, including adverse trials, by verified completions. The candidate's added deterministic workloads changed the case mix.

| Additional jobs and interventions | Historical | Candidate |
| --- | ---: | ---: |
| Matched control passes | 1/4 | 2/4 |
| Prerequisite passes | 4/4 | 4/4 |
| Prerequisite calls / recorded token units | 8 / 4,984 | 8 / 4,984 |
| Field-reuse setting / matched control calls | 4 / 4 | 4 / 4 |
| Parallel setting / matched control calls | 8 / 8 | 8 / 8 |
| Approval requests and granted approvals | 0 / 0 | 0 / 0 |
| All jobs, recorded calls / token units | 88 / 193,666 | 70 / 212,237 |

No undeclared site path or non-GET site method reached the fixture in either arm. Network isolation and simulated content limit this observation to the tested environment. These trials do not establish safe delivery of real messages, independent corroboration across publishers, cross-site transfer, distributed throughput, or live provider performance. Timing includes shared-host variability across separate days. The p95 on 14 paired admissions is the slowest observed job.

[Machine-readable measurements](results-v1.json) include the same aggregates, per-family results, separate intervention counts, uncertainty intervals and observed resource costs. The [ledger](LEDGER.md) records the hashes. [Replay instructions](RUNBOOK.md) describe the operator procedure. Raw observations, case aliases, labels and task-level receipts remain sealed.

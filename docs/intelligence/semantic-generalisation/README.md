# Semantic generalisation study

**Engineering improvements, failed semantic acceptance.** The reliable gain is on controlled browser inventories with visible evidence. The strongest transfer result concerns the order in which records are reviewed. Default qualification still misses most unfamiliar phrasings. The local classifiers admit too many unsupported matches. This study does not establish Stage 4 readiness.

| Comparison | Main or reference | Candidate | Meaning |
| --- | ---: | ---: | --- |
| Original Gym, deterministic and loopback | 48/48 and 26/26 | 48/48 and 26/26 | Unchanged tests and paired report verifier |
| Local Chromium worker, exact outcomes | 26/75 | 61/75 | Includes correctly reported partials and counts admission failures |
| Correctly verified full tasks | 11/41 | 27/41 | 13 cautious partials and one admission failure remain |
| Public Gym4 | 222/252 | 233/252 | Mixed component, browser, simulated and membership tasks |
| First independent semantic cohort | 99/350 | 99/350 | One decisive prediction per version |
| Fresh independent catalog qualification | 42/120 | 43/120 | One decisive runtime prediction |
| Unfamiliar catalog mean recall at three | 30.69% lexical | 52.08% contextual | Research queue only, 12 catalogs, no execution rights |

Read [the results and gates](generalisation-results.md), [remaining limitations](limitations.md), [browser comparison](browser-notes.md), [worker evaluation](worker-notes.md), [per-domain validation](retrospective-domains.md), [independent semantic scores](panels/independent.md) and [independent ranking comparison](panels/ranking.md).

## Revisions and ownership

| Revision | Work |
| --- | --- |
| `f59cdf3ba6bd71792080c83c6219ed299bcbaf94` | Fetched main and historical baseline. Same main on recheck before publication. |
| `77ee1485` | Initial scope and evidence changes. Broad browser sweep found a repeated-layout compatibility failure. |
| `d37a35c247bbd8c994d2360599cf8926bb620b86` | First operational freeze. Independent classifications, real browsers and worker comparison. |
| `1b5a9521351dd5c401fd96d918d5c18e52ba3ff7` | Independent evaluation protocol and hashes committed before scoring. |
| `3d5046a104d19ba93f03ee1dd2ff4ce46c91f54d` | Repeated layout and short negative fix. Fresh catalog qualification. The membership module matches the final runtime byte-for-byte. |
| `149747db945e43835e24fa10d44bae5e61c7f04c` | Artifact planning and repeated evidence fix. Browser and worker reruns. |
| `78030c46d6e5fe96eed39d41d579b6e0eceac12e` | [Runtime PR #62](https://github.com/SteveParadox/AdBot/pull/62) on `feature/research-driven-semantic-generalisation`, including final provider attribution checks. Backend tree `8524a6422c50863d77929fd2a7148b49ca96e502`. |
| `198edfee3bb255aa573212e38104d2e7889ba8cc` | Research and evaluation code on `feature/semantic-generalisation-evaluation`. This branch targets the runtime branch. Only scripts and documentation differ. |

The application branch contains code, regression tests and the runtime architecture note. The dependent evaluation branch carries the research-only ONNX comparison, queue, figures, evidence and study. No merge to main, deployment, paid inference, real ads, external forms or account operations were performed. All execution checks were local.

## Methods and evidence

* [Architecture and lifecycle](architecture.md), [source research and adoption matrix](research.md), [baseline](baseline.md), [evaluation contract](evaluation.md)
* [Training and partitions](training.md), [model selection](model-selection.md), [ablation study](ablation-study.md), [performance](performance.md)
* [Independent review](independent-review.md), [reproduction](reproduction.md), [local regression ledger](verification.md)
* [Public measurements](results/), [anonymized independent aggregates](panels/), [executable evaluation](../../../scripts/adbot_gym4/generalisation/), [pinned model probes](../../../scripts/adbot_gym4/semantic_experiment/)

The reports identify public material separately from protected examples. The latter are represented only by digests and aggregates. Historical experimental PRs were studied without importing their code. Keep the independent panels out of subsequent fitting or threshold selection.

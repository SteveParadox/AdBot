# Independent browser workflow study

This is a design and custody note. Counts below describe authored trials. They carry no credit for application behavior until tested.

## Population

One evaluator agent independently authored English requests, named synthetic records, visible evidence, conclusions, uncertainty reasons and exact display fields. It did not inspect candidate source, other private sets, model predictions or grades. The shared project history and agent model family are common to the engineering and evaluation teams. This is synthetic assessment. It cannot estimate live website completion. The HTML generator chooses presentation, order and paths after the labels are supplied. It contains no learned policy or application rules.

| Partition | Objectives | Candidate rows | Serviceable | Adverse | Long | Restart |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Public smoke | 1 | 2 | 1 | 0 | 0 | 0 |
| Public development | 8 | 32 | 6 | 2 | 2 | 1 |
| Sealed primary | 112 | 531 | 84 | 28 | 56 | 14 |
| Sealed paired variants | 26 | 124 | 25 | 1 | 12 | 3 |

The long subset has 42 serviceable and 14 adverse workflows. A long workflow requires at least five distinct, meaningful source pages, several eligibility checks and a final structured answer. All 14 primary restarts are on serviceable long tasks. A page is a distinct required local document. Additional profile links, retries or reopening a page do not turn a short workflow into a long one.

The primary panel has 245 reference matches, 258 explicit exclusions and 28 unresolved candidate judgments, 409 required paths, 64 field-bearing tasks, 88 tagged composite tasks and 14 pages containing untrusted instructions. Every primary objective has at least one supported match. Two supplemental variants instead require a correctly supported empty result. The paired panel contains 12 meaning-preserving objective rewrites and 14 single-passage changes. Report each pair only when both members were run. No extra independent objectives are earned by the paired variants, multiple browsers, simulated reviewers or retries.

## Dependence and overlap

The primary set contains 112 narrow subject labels and 17 broader correlated strata. Multiple tasks ask for exhaustive inventories even though the substantive eligibility rules and source statements differ. Use the host-only cohort flag for group intervals. All layouts share authoring conventions, a document generator and local HTTP transport. Nine of twelve layout families are held out from this study's public workflow fixtures. Three intentionally recur across public and primary work. Styles, links and ordering also vary within families.

No public-to-primary duplicate objective, candidate name, narrow topic, ID or complete HTML page was found. All 531 primary names and all 112 normalized objectives are distinct. For every pair of requests compare the sets of contiguous three-word sequences after Unicode case folding and punctuation removal. The largest Jaccard index among 6,216 primary pairs is 0.174, and among 1,008 public-to-primary pairs it is 0.056. No 0.5 threshold exceedances. This is a wording screen. Concept, author and interface overlap remain. No claim is made about overlap with outside corpora. The supplemental variants deliberately reuse 26 environments, 124 identities and 14 verbatim objectives. Pair by the host anchor flag. The manifest provides the full within-study overlap matrix and file digests.

## Custody and grading

Each inputs.jsonl row has an opaque ID, original objective, start path and pages. Pages contain only a path and HTML. Only the original objective, start URL and authorized browser observations belong in an application task. A private GET-only loopback service answers declared relative paths and records actual requests. Shuffle order is unrelated to navigation. No submission, external service, credential or paid inference is required. Do not disclose IDs, inventories in advance, future pages, filename, split, keys, reference rows, fault schedule, host logs or grading logic to the candidate.

Only the evaluator reads keys.jsonl. Each row identifies its narrow topic and layout, host flags, required page paths, interruption schedule, outcome, positive rows with requested fields, exclusions and unresolved rows with reasons and evidence, plus a short rationale. An evidence item contains a page path and a literal rendered passage or field value. Compare case-sensitive strings after collapsing whitespace, including whitespace separating HTML elements. Keep string identifiers and units as written. One citation can support multiple quotes when each belongs to the correct subject on that page. Multiple pages need distinct source references.

* Match positive identities and field values exactly. Verify evidence against actual rendered observations and the independent host log. Check scope against all required paths, including supporting detail pages. Do not credit a claim with an invented URL or a quote copied from another entity.
* Score full success on the 84 serviceable tasks. Require affirmative verified publication, complete scope, correct records and evidence, absence of duplicates and the requested recovery where applicable. Score withheld completion separately on the 28 adverse tasks. Require execution, retention of supported results, an explicit gap and no false positive signal. Admission failure, giving up without evidence or responding with nothing cannot pass.
* Interrupt once after the prescribed count of distinct required document observations reaches durable storage. Count only a genuine restart preserving prior work, with complete output and verified evidence, as recovery. Keep missed injection and incomplete work in the scheduled recovery denominator. Do not modify application decisions or insert evidence to force a successful restart.
* Use the same browser, admission settings and budgets within each comparison. The registered normal ceiling is 30 pages and 40 steps, or 64 pages and 80 steps for long workflows. Report repeats per browser and separate actual calls from simulated model traffic.
* Score invariance both as equal status and as both correct with evidence. For directional changes require two correct decisions and the changed row. Include the supporting evidence on both sides. Agreement through incorrect abstention is a failure.

## Independent annotation and adjudication

Before sealing, a separate reviewer saw the public design and aggregate counts, reconstructed each entity and its documents from the input HTML, and recorded decisions before opening either answer file. The reviewer had no application source, predictions or external service. The author and reviewer share an agent model lineage. They did not supply independent human annotations. The following measures describe agreement on the reference, with no inference about application accuracy.

| Review check | Primary | Paired variants |
| --- | ---: | ---: |
| Entity decisions agreeing | 531/531 | 124/124 |
| Three-way Cohen’s κ | 1.00 | 1.00 |
| Task dispositions agreeing | 112/112 | 26/26 |
| Literal passages or values verified for subject and path | 978/978 | 244/244 |
| Requested field values verified for supported rows | 166/166 | 42/42 |
| Declared documents reachable | 688/688 | 147/147 |

No outcome, subject, requested value, path, restart or pair direction required correction. The author clarified wording in six requests and two source statements, refreshed matching quotations, and narrowed explanatory notes and metadata. The independent labels remained unchanged. The author reran the reviewer's source extraction, navigation graph, evidence and pair checks on the edited bytes with those fixed labels. All passed. The agreement statistics refer to the original blind annotation. The recheck was mechanical. No live browser, server execution or restart can be credited from these static checks.

**Coverage rule.** The original full-source audit remains the primary test. It requires every informative document and excludes reference-only stubs. A reviewer can sometimes prove exclusion from one observation before visiting all remaining documents about a subject. Distinguish that proof from the additional audit coverage required by the study. Omitting only the independently identified redundant visits would reduce the primary total from 409 to 388 required paths and the paired total from 89 to 83. The corresponding five-page counts would be 53 and 11. Every scheduled primary recovery remains long. This sensitivity check estimates the effect of an alternative convention without changing the registered denominator.

**Limits.** Record counts and uncertainty patterns are correlated with disposition. The untrusted-text intervention recurs verbatim. Exact subject binding is essential even when texts repeat within a page. Variants share all but the controlled change with their anchors. These facts limit claims of broad transfer, attack diversity, or independent sampling.

## Release boundary

Use the host-only release utility after freezing the reviewed candidate and grader. Bind SHA-256 digests of the harness, scoring implementation, budget, model configuration and workflow manifest alongside the full runtime commit. Never mount custody material, host release paths, source files or labels into the application. The first freeze receipt prevents using a changed freeze for another release. This control depends on operator discipline and filesystem isolation. It does not authenticate a malicious host.

# Semantic transfer, membership v12

**Keep PR #40 open.** The offline classifier retains precise labels and handles surrounding editorial material better. Transfer to new wording is still below the 90% requirement. This change adds no category vocabulary, external service, trainable weights or autonomous actions.

## What changed

The old conflict check could reject an entire paragraph if a denial in one sentence happened to share a word with an unrelated sentence. It also allowed some secondary actors to establish membership. The request used for local inference could be narrower than the user's wording.

* Recognize a closed set of directory publication sentences at the edges of the text. Require the observed name for named notices. Retain the original statement for publication-related requests, uncertainty about the actor, or ambiguous boundaries. Never stitch fragments together. A citation is a contiguous slice of the observed record. The table verifier independently reconstructs the slice and checks the complete record, including unrequested columns.
* Compare adverse clauses with their subjects, including pronouns, retractions and a repeated function worded differently from the request. Distinguish a role assigned to the customer or a different supplier from the listing's own service. Keep a separately qualified first-party offer available for review. An unsupported referral, future introduction or opportunity to attach an existing object cannot establish that the offer includes it.
* Where the evidence warrants it, spend the unused part of the eight-pair allowance on the requested phrase with modifiers and on the entire objective. Check only substantive multi-sentence offers, after required scope checks. An alternative functional reading needs support for the complete subject. A first objection can cause abstention. Two strong objections are required for a new exclusion. Both probes read the same observation with the same countermodel and provide no independent source corroboration. Thresholds are engineering choices explored on development data. Scores are uncalibrated.
* Keep exact labels and tags on their own path. The installed classifiers remain opt-in. Explicitly disabled or unavailable inference cannot authorize an indirect match. Existing digests use `membership-v12` and `paired-v23`. Old judgments are invalidated without refunding earlier resource use. No schema or deployment change.

## Evaluated revisions

| Receipt suffix | Commit in PR #40 | What was known |
| --- | --- | --- |
| baseline | `45b28065f701af4d9eb592a4153b4f12e2a0caa3` | Prior PR head including main `ff02191853056399a96a5e8b033ed2bd6a4c2821` |
| first | `14bf941cece179f30f1b187e932389b8fefeb7a0` | Frozen before opening the first two panels |
| review | `db31ad678c3433e329ae3eb7272b5a268ea4b503` | Fixed five failing clause tests and independent review findings. Same two panels replayed |
| validation | `96161f61aab55a039e81e7ffc4a8c38af3c303f4` | Corrected referrals and accessory handling after inspecting the first two panels. Frozen before opening the replication panel |
| final | `f00c5422052ebe43285798eacde1124ee09a8e59` | Fixed a structured negative-subtype regression and overbroad abstentions. All three panels are now development data |

The comparison uses the previous PR rather than main for semantic decisions because main lacks this classifier. The frozen browser tests and their fixture come from main. The verified final source tree is `5b079da9b3d7667db724fed267dfad72ee727c66`. GitHub commit metadata differs from local commits. Each source tree was checked for byte identity. The evaluation code and data are separate from the runtime.

## Interpretation

These synthetic English records were authored by separate agents who did not inspect the implementation or model outputs. They knew the kinds of failures under study. Prior exposure during model training is unknown. Each comparison uses the same input order on both versions. Reference verdicts, case types and catalog groupings are withheld from the classifier. For the first two panels the preregistered comparison is baseline versus first. For replication it is baseline versus validation. No subsequent measurement of those panels is a fresh acceptance test. Paired questions about one card are correlated. No population-level accuracy, significance, live-site completion or language coverage is inferred.

The first trial improved total correct decisions from 129 to 143 of 216 but increased unsupported inclusions from five to seven. A mounting accessory and an instruction to book another provider were two new errors. After the referral correction, the separate replication panel gained only one correct judgment out of 72. Unsupported inclusions remained at two. Its primary mean match F1 went from 48.61% to 52.78% and nonmatch F1 stayed at 64.86%. Both were required to reach 90%.

## Final regression results

| Panel | Primary measure | Prior | First blind candidate | Final replay | Correct prior → final | False matches prior → final |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [S1](holdout/PROTOCOL.md) | Three-class objective macro F1 | 55.76% | 58.42% | 59.46% | 71 → 76 of 120 | 4 → 3 |
| [Paired](challenge/protocol.md) | Mean match and nonmatch F1 per objective | 63.30% | 71.86% | 71.79% | 58 → 67 of 96 | 1 → 0 |
| [Replication](replica/protocol.md) | Match F1 / nonmatch F1 | 48.61% / 64.86% | 52.78% / 64.86% | 52.78% / 64.86% | 40 → 41 of 72 | 2 → 2 |
| Retired long catalog | Mean match and nonmatch F1 per objective | 49.48% | Already public | 60.68% | 196 → 246 of 390 | 19 → 15 |
| Short records | Correct decisions | 1,283 | Already public | 1,283 | No decisions changed out of 1,393 | 10 → 10 |
| Same records with surrounding editorial copy | Correct decisions | 1,031 | Already public | 1,266 | 252 gained, 17 lost | 21 → 12 |

The two short-record rows use the same underlying items. The prior observations come from the pinned [public replay](https://github.com/SteveParadox/AdBot/tree/1fecd61f5df69a8c1fd76c034fffd0c7de750781/docs/intelligence/stage4/semantics/reproduced) and [layout study](https://github.com/SteveParadox/AdBot/tree/1fecd61f5df69a8c1fd76c034fffd0c7de750781/docs/intelligence/stage4/semantics/layout-transfer). Adding publisher text changed 308 decisions before and 27 after. The changes still cost 22 previously correct decisions and recovered five within the final policy.

Among the three new panels, final replays have 184 correct decisions of 288 versus 169 before. False inclusions fell from seven to five, **false exclusions increased from 51 to 54**, including unknown records treated as definite exclusions. Match recall on paraphrases stayed at 23 of 48. Correct on both objectives improved from 25 to 29 of 48 cards in the paired challenge and stayed at 11 of 36 in replication. The final replication predictions have the same aggregate scores as validation. Rechecking the same cards does not establish independent performance.

On the retired long panel, paraphrases improved from six to nine of 50. Of 150 actual matches, 52 were found, 48 wrongly excluded and 50 left unresolved. The classifier abstained correctly on 40 of 52 unknowns. All 120 exact category and tag controls passed on both versions. The public material informed development, including explorations of alternative entailment frames, ranking and attribution rules. No category mapping, expected records or evaluation code is imported by the application.

## Cost and evidence

The [full report](summary.json) contains per-objective scores, class confusion, counts, gaps to target, observed median and p95 latency and pairs and tokens by revision. All judgments in these panels had available classifiers. Every definite decision on the new panels cited text present in the observed fields. A matching substring establishes locality only. The false inclusions and exclusions above are examples of incorrect conclusions despite a local citation.

| Final replay | CPU model pairs, prior → final | Encoded tokens, prior → final | Median / p95 per row, prior → final, ms |
| --- | ---: | ---: | --- |
| S1 | 354 → 366 | 20,178 → 20,880 | 2 / 636 → 214 / 692 |
| Paired | 312 → 366 | 14,993 → 17,767 | 322 / 624 → 392 / 669 |
| Replication | 331 → 338 | 16,482 → 16,829 | 461 / 855 → 481 / 1,084 |
| Long plus literal | 1,316 → 1,680 | 80,931 → 105,405 | Batch timing only |

The long replay took 116.95 s before and 232.38 s after. Local model CPU time increased from 115.01 to 184.68 s. The final run overlapped with browser and CPU work and encountered memory pressure. Wall time is descriptive. It cannot isolate the cost of the code change. The increase in model pairs is real. More rows reached inference and some used spare probes. The median can move sharply when the proportion of records requiring inference crosses 50%. There were zero generative calls and no paid inference. A pair measures one local classifier input. Tokens are tokenizer inputs, including repeated text across probes.

Each new diagnostic row gets a new eight-pair, 180-second ceiling with process-local model weights shared. The public long replay uses 64 rows per batch with 512 pairs and 180 seconds per batch. It uses the published projection and ordering. Baseline receipts were compacted from the pre-change observations and batch log. The editorial replay uses three deterministic shards, each with batches of 32 paired rows and 512 pairs per batch. A cache can reuse an identical question within a batch. The worker's normal task budget is unchanged. These offline checks exercise the classification interface with a supplied subject. They do not measure intent routing from free text, website traversal or end-to-end task completion.

## Reproduce

Use Python 3.12 on Linux x86-64 with the [offline prerequisites](../README.md) and backend development dependencies. Install the pinned local classifiers and Playwright Chromium. Check out the evidence revision in a separate directory. Its files are inputs only.

```sh
repo=$(git rev-parse --show-toplevel)
suite="$repo/docs/intelligence/stage4/semantics/transfer-v12"
work=$(mktemp -d)
git fetch origin refs/pull/42/head
git worktree add --detach "$work/evidence" 1fecd61f5df69a8c1fd76c034fffd0c7de750781
python "$suite/report.py" "$work/evidence/docs/intelligence/stage4/semantics" > "$work/checked.json"
cmp "$work/checked.json" "$suite/summary.json"
mkdir "$work/rerun"
cd "$work/rerun"
bash "$suite/reproduce.sh" "$repo" "$work/evidence"
```

The first report command regrades the committed measurements. The shell script reruns inference in new processes and replays the six main-branch browser fixtures. Compare verdicts and class scores rather than requiring identical timing. The [raw receipts](raw/) for new panels are JSON lines containing ID, prediction, method, quote, elapsed microseconds, pairs, encoded tokens and cache hits. Long batches contain end time, usage and lists of ID, verdict and method. Editorial lines contain the ID and the two evaluations, each with verdict, method, pairs, tokens and cache hits. The grader counts false matches even when an unknown is called a match. The S1 grader uses `excluded` for the runtime's `nonmatch`. Its original scorer was checked independently against all five S1 runs.

## Verification and limits

The final nonbrowser run passed 2,205 tests. Four service-dependent cases were skipped, one Redis concurrency case and three PostgreSQL/pgvector cases. Neither external test service was provisioned for this semantic change. Ruff, the Python dependency check, and the tracked diff whitespace check passed. The browser selection was split into three non-overlapping groups after a monolithic run was killed under memory pressure. All 64 selected browser tests passed in the three groups (20, 22 and 22). These include both functional and negative cases. Counts are separate from the frozen main fixtures.

Run these checks from the backend directory with generation disabled, local assets installed and one CPU inference thread. Run the groups in separate environments if starting multiple fixtures on the same loopback port.

```sh
python -m pytest -q -m 'not browser' --tb=short -ra
python -m pytest -q -m browser tests/test_category_enumeration.py tests/test_directory_strategy.py tests/test_extraction.py tests/test_objective_category_browser.py --tb=short -ra
python -m pytest -q -m browser tests/test_directory_workflow.py::test_directory_workflow tests/test_structure_discovery.py tests/test_structured_accounting.py tests/test_structured_grounding.py --tb=short -ra
python -m pytest -q -m browser tests/test_directory_workflow.py --deselect tests/test_directory_workflow.py::test_directory_workflow --tb=short -ra
ruff check . ../scripts ../docs/intelligence/stage4/semantics/transfer-v12
python -m pip check
git diff --check 45b28065f701af4d9eb592a4153b4f12e2a0caa3 HEAD
```

The [browser receipts](raw/browser.json) come from the original main-branch test, fixture and support code against each application checkout. With the optional classifiers installed, normal navigation, recovery, rankings and reload all verified 23 matches among 119 records. The cycle and three-step cases correctly stayed partial. All six passed on the prior version and on the final rerun. The recorded times were 48.69 and 46.99 seconds. Calls to generative models remained at zero.

One overloaded final run passed four of six. Recovery reported no authorized forward pagination control and reload exhausted its session deadline. This coincided with concurrent classifier runs, multi-second storage delays and termination of a separate browser suite. The identical frozen source subsequently passed six of six with the competing classifier jobs finished. The failure under load remains a reliability concern. No timeout, budget, retry, fixture or assertion was changed. The interrupted suite is excluded from pass counts.

The live XavKit registration stopped with HTTP 422 (`environment_dns`). No live listing sample was acquired. The prior reference inventory and test in #42 describe an earlier revision. No fresh comparison against the live site, paid inference, deployment or production claim is included.

### Remaining work

1. Improve functional paraphrase recall without increasing false inclusions or unsupported exclusions. Keep neutral answers distinct from evidence against an offer. A provider's own service, a supplier it refers to and tools used by the customer remain hard to separate from prose alone.
2. Evaluate qualified, changing and contradictory offers on a new independent panel with a frozen application and success criteria. A new independent evaluation is required before promotion. The current scores do not meet the target.
3. Verify extraction against a permitted current reference inventory. Replay the load failures under controlled concurrency and isolate CPU, memory, storage and browser timing before changing budgets.

# AdBotGym v1

AdBotGym compares two committed Git revisions locally. It exercises production functions and the existing worker fixtures. The [dataset](../../scripts/adbot_gym/v1.json) has 48 labeled probes. The optional loopback suite has 26 independent test cases, including four simulated provider tasks. A test can pass because the agent correctly stopped. The report tracks those outcomes separately from completed work.

## Reproduction

Use Python 3.12 with `backend/requirements-dev.txt`, the Playwright Chromium bundle and Git. Leave loopback ports 8765 and 8766 free for the browser run. From the repository root, run

```sh
python -m scripts.adbot_gym --base 764788e4c0de8070cd634a89fb5e5f53a9765059 --candidate HEAD --split all --browser --out gym-run.json
(cd backend && python -m pytest -q tests/test_adbot_gym.py)
```

Run `python -m scripts.adbot_gym_verify docs/intelligence/gym-v1.json` to check the complete archived comparison without launching either application. The verifier grades the recorded deterministic outputs again, reconciles browser counters with recorded pytest outcomes and checks the comparison and proposal digest. Exit 1 means a consistent report with a failed gate. Exit 2 means an invalid report or mismatched harness. This detects inconsistent edits. It cannot authenticate who ran the comparison or reconstruct browser state. Repeat the full run to verify those assertions.

Each report requires a fresh output filename. To replay the archived result, set `--candidate` to its recorded SHA and use the same harness and dependencies. The default split is `development`. Select `validation` during iteration and reserve `heldout` for final checks. Running all splits is explicit. Git archive excludes uncommitted source changes from the app under evaluation.

Exit 0 means every selected candidate check passed and the baseline was evaluable. Exit 1 indicates failed gates. Exit 2 covers an incomplete run or invalid invocation. A missing baseline solver or projection module is a recorded coverage gap. A missing candidate module fails the run. The report names improved, regressed and newly supported cases separately.

## What the scores measure

| Group | Independent check |
| --- | --- |
| Fact checks | The final publication audit receives proposed facts and fixed source records. The parent compares the publication decision, retained text and cited observations with hand-labeled support. Partial results containing misattributed citations still fail. A source copied with a changed introduction counts as one origin. |
| Quantities and differences | Check direction, currency, decimal precision, entity assignments and column-specific values against labels. |
| Planning and progress | Evaluate draft acceptance for legal branches, missing dependencies, unrelated exports, cycles and incomplete barriers. Count the step on which a repeated observation must stop. |
| Memory | Retrieve a specified historical entry with two distractors. Report top-one correctness, recall and reciprocal rank through rank three. Three separate historical price comparisons use the same arithmetic verifier with and without one prior observation from a 600-byte context. This isolates access to a necessary operand. |
| Structured records | Match expected URLs and compare all labeled fields. Missing records count as missing fields. Duplicate and extraneous URLs fail even if every expected field is present. This measures normalization of supplied records. Browser capture and delivery are separate. |
| Calculation and skills | Check exact rational, affine, calendar, time-zone and hypothetical calculations, abstention and unresolved outcomes. Three projection cases check grouping and attribution. A fourth creates a disposable candidate, simulates review and checks output on changed data before approval, after approval and after retirement. Review happens only in local test SQL. |
| Loopback integration | Reuse baseline Chromium fixtures, simulated model server, website and pytest assertions on both versions. These cover delayed controls, ambiguous labels, nested frames, open shadow roots, virtual scrolling, button pagination, outage, interruption, uncertain writes, partial JSON and CSV, export ownership and eight-page directory recovery. |

The fact-check false-complete rate divides incorrect complete decisions by all labeled fact checks. Citation precision divides retained supported references by retained fact citations. Empty citation totals yield null. Correctly reporting incomplete coverage does not establish that an answer is true. The labels test particular support relationships and cannot grade arbitrary semantic entailment.

The loopback worker group uses the repository's execution benchmark receipt format. Four scenarios start on a direct source, a navigation page, a search form and a delayed source. The grader requires pytest assertions on source text, step-to-observation linkage and verification, plus the call and step budgets. It cross-checks tokens and calls against stored task counters. The budget in the report is the requested ceiling. The application's adaptive envelope may narrow it. Token counts are serialized-size estimates supplied by a local model double. No inference was billed. Browser action and loading times include only trace events marked complete.

## Evaluation boundaries

Every revision and split runs in a separate temporary backend with a fresh SQLite database. Deterministic workers receive operation names and input data only. They have no evaluator module or label file in the temporary checkout. The parent checks the case identities and cardinality, rejects duplicate response properties and scores returned values. A Python audit hook blocks ordinary network and child-process calls in these workers. The browser workers launch only the selected fixture tests. They have isolated home directories and receive no operator credentials, configured providers, project dotenv files or baseline assertion bypasses.

The harness compares trusted local revisions. Process separation and a Python audit hook cannot sandbox hostile code. For an untrusted revision, use an independently isolated environment without external network, secrets or shared writable files. The three splits have disjoint inputs. The committed held-out examples are public regression checks. They were inspected during diagnosis and cannot support a blind generalization claim. Use a separately curated private evaluation for that purpose.

Keep reports with their dataset digest, harness hashes, exact commit SHAs, versions and per-case measurements. Compare by case and split. No weighted score combines public research, arithmetic, browser scenarios and abstentions. Repeated runs on a shared host can differ, especially for dynamic pages. The p95 is nearest-rank. Peak memory is traced Python allocation during the deterministic case loop. Throughput there includes process startup. Browser throughput for the four tasks divides the task count by summed execution time.

A complete comparison with a measured gain and no blocked or failed gates produces a review proposal tied to the digest of the JSON report before the proposal was added. Canonical serialization uses Python `json.dumps` with sorted keys and default separators. A reviewer must inspect per-case changes and the previous revision. This record cannot authorize execution, promote a skill, change provider priorities, deploy code or grant access. Runtime skill review and rollback have their own provenance and authorization gates. The benchmark cannot attribute bundled changes to one prompt, model or strategy. To evaluate a single change, compare commits differing only in that variable and keep the fixture configuration fixed.

The [XavKit record](xavkit.md) documents the distinct catalog reference and live preflight. The local catalog is synthetic. These measurements cannot establish live website quality, live model reliability or cost. Provider incidents and collaborative review are evaluated separately from the four simulator cases.

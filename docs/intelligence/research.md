# Research verification and recovery

## What changed

The web research worker still owns search requests, public destination checks, retrieval, charging and cancellation. The website worker still owns browser actions and its separate permission checks. Both use the same numerical and literal validation and the same observation index for counterevidence. No graph service, external dependency, reputation lookup or extra inference call is required.

The prior verifier could accept a value from the wrong product or PDF column. It pooled every cited number, including numbers in an observed first row. A second citation could count as independent confirmation without containing the quantity in question. A report republished with a different introduction could count twice. The final audit did not compare findings against contrary evidence in another synthesis batch.

The current path performs these checks.

1. Search ranking uses country and time hints in proportion to lexical relevance. Model relevance, source metadata and provider dates can change ordering. The audit still uses retrieved publication metadata for freshness. Planning deduplicates normalized queries and strips URL parameters before submitting generated search phrases.
2. A deep research coverage judgment reopens when its citations fall outside the requested time window or match a disputed statement. Its next query uses the planned question and a fixed search perspective. Retrieved quotations never become instructions. The stopping test considers potential origins for the actual coverage references. The final coverage test requires each cited observation to appear in a finding other than an excerpt or disagreement.
3. Fact checks pack independent reports together when the request and verification budgets allow. On a two-observation fixture, the candidate used one synthesis and verification pair. Separate batches still apply to larger sets. Publication checks repeat on recovery.
4. Numerical checks bind values to local terms, dates and observed table positions. Paired quotation marks require whole literal text, including a single status word. Each source receives a separate check for whole-claim corroboration. A separate domain with an unrelated measurement cannot corroborate a fact. Shared bylines, publisher declarations and overlapping 12-word excerpts can reduce the number of possible origins. These signals cannot establish editorial independence.
5. An index across retained observations checks for opposite polarity or a different value in matching statements. It retains two different witnesses per statement and returns up to four counterexamples per claim. A disputed fact becomes cited excerpts and the result stays partial. The memory ingestion path already excludes excerpts. Verifier-reported conflicts remain explicitly labeled and also prevent complete status.

## Result contract

The additive `evidence_graph` v1 projection accompanies web results. Its `claims` entries point to zero-based positions in the final claim list. Each includes the relation, evidence IDs, candidate corroborating source IDs, potential origins and up to 12 matched lexical anchors. `observations` maps the referenced evidence IDs to existing source IDs. `conflicts` links the relevant evidence with a reason. The existing owner-scoped evidence endpoint supplies the passages. The projection does not copy page bodies, prior messages or verifier deliberations.

The `evidence_conflicts`, `context_only_citations` and `disputed_claims` counters describe reconciliation. `independent_sources` remains a conservative count of possible origins. A finding assembled from complementary fragments may have no whole-source corroboration. The fact-check gate requires at least two for every fact.

Checkpoint v3 binds new writes to the owner, conversation, effective request and mode. Recovery verifies observed references, content-addressed passage IDs, previously offered text and lineage parent ordering before resuming. The lease-fenced reader retains compatible v2 progress. Both versions rebuild source groups from domains, bounded text fingerprints and publisher declarations before resuming. Two recovery probes previously accepted stale group labels after synthesis. Both now report a partial result for a shared publisher. Invalid state is discarded without refunding durable usage. The final checkpoint holds candidates so restoration can repeat the audit and rebuild evidence relationships.

## Paired development probes

The baseline was `764788e4c0de8070cd634a89fb5e5f53a9765059`. The target after observing six false positives was to block all six while retaining the three valid controls. The same nine deterministic test cases ran against both worktrees. They use synthetic records, the same fact-check budget and no model or network calls.

| Probe | Main result | Candidate result |
| --- | --- | --- |
| Two differently worded measurements of one capacity | Complete | Complete |
| One supporting source plus unrelated text | Complete | Partial |
| Two supporting reports and contrary evidence | Complete | Partial |
| Same release with a new introduction | Complete | Partial |
| Amount from another product | Accepted | Rejected |
| Swapped amounts in a paired claim | Accepted | Rejected |
| Correct paired amounts | Accepted | Accepted |
| Amount from the wrong PDF column | Accepted | Rejected |
| Amount from the matching PDF column | Accepted | Accepted |

From the candidate repository root, with a sibling detached worktree named `baseline` and the environment containing the pinned backend requirements, run the same candidate test module against each package tree.

```bash
cases="$PWD/backend/tests/test_research_graph.py"
(cd ../baseline/backend && PYTHONPATH=. python -m pytest --import-mode=importlib -q "$cases" -k paired)
(cd backend && PYTHONPATH=. python -m pytest --import-mode=importlib -q "$cases" -k paired)
(cd backend && python -m pytest -q tests/test_research_graph.py)
```

The paired outcomes were 3/9 and 9/9. These are development cases selected to reproduce known failures. They provide no estimate of live model accuracy or statistical significance.

## Limits

Lexical names, positional table context and exact sentence frames miss aliases, translated paraphrases, complex negation and indirectly expressed disputes. They can also withhold legitimate findings, especially when evidence uses a different label or omits a subject. First-row context does not certify a table header. Bylines can be misleading. A fresh publication can describe a historical event. The semantic verifier still relies on the configured provider chain and may share a model with synthesis. No external ownership investigation, open-ended inference over entities, OCR or live-provider evaluation was performed.

## Adversarial follow-up

The independent review identified transfers between years in a compressed row and between different products in a list. It also reproduced truncated decimal reads and a restored Quick result that kept a complete verdict after two publishers collapsed into one. The final path checks leading and trailing dates, quoted outcomes, local attribution and the whole numeric token. The synthetic controls include 1.234,56 and 1234,567 with a euro sign, a four-digit fractional percentage, changed years and repeated subjects. A single comma followed by three digits after a one-to-three-digit prefix still uses the grouping convention. Unrecognized groupings can force abstention. Run the full `tests/test_research_graph.py` suite to include these later cases. They are excluded from the original nine-case score.

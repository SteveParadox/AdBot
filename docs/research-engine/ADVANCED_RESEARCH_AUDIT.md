# Advanced research audit (increment 1)

Target: draft PR #32, `feature/adaptive-intelligent-research-orchestration`, based on inspected head 3b88b32764a6590bd339b874d2ffaf979277ff2d. No changes to main or new services. This is a partial implementation, not a completion of the advanced research specification.

## Existing architecture and gaps

| Area | Observed implementation | Remaining work |
| --- | --- | --- |
| Retrieval | ranking.py implements bounded BM25-style scoring, token coverage and phrase proximity. search.py fuses provider rank signals and optionally uses model relevance ratings. | Dense embeddings, batched local embeddings, scoped durable cache, validated hybrid rank fusion, multilingual and entity evaluation. |
| Coverage | gaps.py has bounded GapPlan and coverage checks; service.py plans, searches, assesses and recovers within existing charged budgets. | Better independently verifiable gap types, evidence accessibility reasons, targeted contradiction verification. |
| Independence | ranking.py groups same-domain and near-copy content; supporting_groups also checks copied excerpts. | Original publisher attribution, claim-specific syndication and empirical evaluation. |
| Claim verification | evidence.py validates citation IDs, source provenance, numeric/quoted support; service.py revalidates recovered claims at final answer boundary. | Independent normalized claim extraction and scoped contradiction detection. |
| Confidence | This increment adds a versioned evidence-strength heuristic to audit_final_claims; claim metadata persists through existing ResearchTask.result and API. Frontend adds collapsible diagnostics. | Calibration, configurable factors and weights, independent contradiction detection, high-confidence gating and end-to-end verification. |
| Time/geography | objectives.py resolves relative dates using fixed UTC offsets; schedule.py consumes structured event dates; country and shopping context already exist. | IANA timezones/DST, explicit effective periods, ambiguity and geography hierarchy. |
| Source authority | ranking.py records observable role hints and bounded relevance adjustments. | Claim-specific authority and primary-source discovery, not a static allowlist. |
| Compression | synthesis.py ranks and deduplicates exact excerpts, interleaves domains, and packs against serialized model request size. | Whole-passage context selection, contradiction-preserving summaries, token savings and quality instrumentation. |
| PDF | pdf_worker.py uses isolated bounded pdfplumber text/table extraction; extraction limits currently include 40 pages, 8 MB, 24 rows per table, 160 total rows, 512 MB memory and 8 seconds CPU on Linux. | Layout-aware fallback, scanned pages/OCR, cell provenance, headers and multi-page tables; configurable operator limits without removing hard safety ceilings. |
| Persistence/API/UI | runner.py stores ResearchTask.result; api.py returns claims while paginating evidence; Research.tsx renders source and coverage diagnostics. | Validate migrations only if new persistence is actually necessary; extend existing workspace rather than create another frontend. |

## External research and dependency decisions

Directly reviewed upstream documentation/repository material:

- [Haystack hybrid retrieval](https://github.com/deepset-ai/haystack/blob/main/docs-website/docs/pipeline-components/retrievers/elasticsearchhybridretriever.mdx): combine BM25 and embeddings using RRF; use the pattern inside existing ranking, not a new pipeline or search cluster.
- [Haystack document joiner](https://github.com/deepset-ai/haystack/blob/main/haystack/components/joiners/document_joiner.py): rank fusion as an independent operation.
- [Stanford STORM](https://github.com/stanford-oval/storm): outline-driven research and follow-up questions; reuse GapPlan and the existing charged recovery loop.
- [GPT Researcher](https://github.com/assafelovic/gpt-researcher): subquestion planning, selective context and recursive research; do not replace provider orchestration.
- [AnswerDotAI rerankers](https://github.com/AnswerDotAI/rerankers): optional reranker adapter pattern, but dependency/model/runtime costs must be measured.
- [FlagEmbedding](https://github.com/FlagOpen/FlagEmbedding): local embedding/reranking candidate, MIT code license; verify individual weight licenses, memory and CPU requirements.
- [Docling](https://github.com/docling-project/docling): MIT code license, layout/reading-order/table/OCR features; candidate for isolated opt-in fallback, not unconditional loading.
- [pdfplumber](https://github.com/jsvine/pdfplumber): retain current native extraction and geometry support. Evaluate table improvements before adding another parser.
- [Haystack OpenSearch integration](https://github.com/deepset-ai/haystack/blob/main/docs-website/reference/integrations-api/opensearch.md) and [Qdrant integration](https://github.com/deepset-ai/haystack/blob/main/docs-website/reference/integrations-api/qdrant.md): useful hybrid retrieval patterns, but an external search database is not justified yet.

Further review required before dependency selection: Perplexica, LlamaIndex, LangGraph, SearXNG, Sentence Transformers, FlashRank, GraphRAG, RAGAS, DeepEval, BEIR, HotpotQA, FEVER, MuSiQue, GAIA, PyMuPDF, Unstructured, Apache Tika, Camelot, Trafilatura, Crawl4AI and publicly available OpenAI research/retrieval code. Review exact pinned release licensing, model weights, maintenance, compatibility and resource benchmarks. No third-party code or packages were added by this increment.

## Confidence contract and safeguards

The final audited claims carry optional confidence metadata with version, label, ordinal heuristic score (not a probability), factors, supporting evidence IDs and conflicting evidence IDs. Source roles are recorded rather than treated as verified authority. An unverified excerpt, known conflict, or invalid reference cannot acquire positive confidence. A single source group is low for facts; independent support is capped at moderate pending calibrated evaluation. A freshness mismatch or truncated extraction lowers confidence. Existing claim wording and citation checks remain unchanged. This does not detect previously unknown contradictions. Direct answers without citations receive no research-confidence label. Old task results remain compatible.

## Verification

Run locally from the repository root after checking out the PR branch:

```sh
cd backend
python -m pytest tests/test_research_confidence.py tests/test_research_adaptive.py tests/test_research_objectives.py tests/test_research.py -q
python -m compileall -q app/research
cd ../frontend
npm run build
```

Use the existing project environment and dependency setup; run the project's configured lint/type/migration checks as well. The new fixture tests are authored but not executed in the connector session. No baseline benchmark, latency or token reduction is claimed. The local clone failed with DNS resolution for github.com; CI execution is not confirmed. Do not merge or represent this as the finished research platform.

## Next implementation sequence

1. Establish pinned reproducible baseline and benchmark fixtures before changing ranking or extraction.
2. Add opt-in batched local embeddings with scoped cache and deterministic fallback, and test RRF against lexical baseline.
3. Add normalized scoped facts and contradiction detection; feed material gaps to existing recovery rather than another loop.
4. Add IANA timezone handling and domain/claim-specific primary provenance.
5. Measure context savings and retention against exact evidence, including qualifications and numerical facts.
6. Extend isolated PDF processing with explicit failure statuses and layout/table/OCR fallbacks under existing network and process limits.
7. Review all budgets, update diagnostics and exercise API, UI, persistence, cancellation and retry end to end. Keep draft until verified.


## Increment 1 hardening review

- Confidence contract v2 rejects duplicate IDs, unknown claim kinds and one-group disputes; distinguishes cited provenance from actual support. One-group inferences remain low confidence. Publication freshness and volatile offer expiry are evaluated against one audit timestamp.
- Exact repeated verified claims retain complete citation sets when their union fits the existing four-citation ceiling; case-sensitive distinctions are preserved. Derived confidence is recalculated, not copied from an earlier batch. Evidence beyond the ceiling remains in the evidence store.
- Disputed claims remain visible but do not count as settled findings or resolved subquestions. Stale evidence cannot close a current-information gap. Both can trigger existing budgeted recovery; no new search loops or resources were introduced.
- Interrupted recovery is finalized idempotently, preserving previously checked findings and clearing obsolete layout and queued retrieval state. Final citation and expiry validation happens after optional layout generation.
- Added targeted regression tests for the above. The full checkout remains blocked by GitHub DNS resolution; tests and build have not been executed. Confidence is still heuristic; independent extraction of contradictory claims, calibrated weights, and broader benchmark coverage remain pending. This review does not establish production or merge readiness.

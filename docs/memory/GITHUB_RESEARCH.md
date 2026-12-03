# Upstream research — 2026-11-29

Reviewed upstream README files and repository metadata before implementation. No source code copied, framework imported, or vendor benchmark treated as AdBot results. Licenses below describe library/repository metadata; model and dataset licenses require separate review before distribution.

| Project / primary source | Finding and compatibility decision | License / maintenance observation |
|---|---|---|
| [Mem0](https://github.com/mem0ai/mem0) | Multi-signal keyword/entity/semantic fusion and selective ingestion; adopt patterns, avoid extra service. Managed-platform benchmark numbers do not describe OSS or AdBot. | Apache-2.0; current README |
| [Letta](https://github.com/letta-ai/letta) | Stateful continuity; avoid replacing native agent loop. README points current work to letta-code, V1 server retired. | Apache-2.0 repository metadata |
| [Zep](https://github.com/getzep/zep) | Current repo examples/integrations, Graphiti is temporal framework; do not depend on hosted context service. | Apache-2.0; updated November 2026 |
| [Graphiti](https://github.com/getzep/graphiti) | Provenance and valid/transaction time; use PostgreSQL temporal records instead of adding a graph backend/LLM ingestion stack. | Apache-2.0 |
| [Cognee](https://github.com/topoteretes/cognee) | Explicit data transformation into reusable knowledge; whole platform redundant here. | Apache-2.0; active November 2026 |
| [Memary](https://github.com/kingjulio8238/Memary) | Entity memory stream; avoid capture-everything and graph-service dependencies. | MIT; last push October 2024 |
| [LangMem](https://github.com/langchain-ai/langmem) | Hot-path search / background consolidation split; reference InMemoryStore is not durable. | MIT |
| [LangGraph](https://github.com/langchain-ai/langgraph) | Scoped durable stores and restartable state patterns; native worker already supplies orchestration. | MIT; active |
| [LlamaIndex](https://github.com/run-llama/llama_index) | Retrieval adapters and modular indexes; avoid entire framework. README reports shift toward parsing. | MIT; active |
| [Haystack](https://github.com/deepset-ai/haystack) | Explicit retriever/ranker composition; reuse native ranker. | Apache-2.0; active |
| [GraphRAG](https://github.com/microsoft/graphrag) | Hierarchical provenance/context ideas; offline extraction costly and redundant. | MIT; README says largely maintenance mode |
| [AutoGen](https://github.com/microsoft/autogen) | Shared-agent memory must retain scope/coordination boundaries. No adoption. | Archived; code/docs have distinct license grants |
| [Semantic Kernel](https://github.com/microsoft/semantic-kernel) | Provider abstraction; keep native providers rather than another SDK. | MIT; active |
| [pgvector](https://github.com/pgvector/pgvector) | Exact cosine default; HNSW has no training step but more build memory; IVFFlat needs representative data. Optional expression indexes per model/dimension, operator-created only after workload benchmark. | PostgreSQL license |
| [PostgreSQL FTS](https://www.postgresql.org/docs/current/textsearch.html) | GIN indexed tsvector and websearch query; lexical fallback without extension. | PostgreSQL license |
| [Sentence Transformers](https://github.com/huggingface/sentence-transformers) | Local dense/re-ranker option; transformer/model weights are substantial. Do not add torch to default install. | Apache-2.0; per-model licenses differ |
| [FlashRank](https://github.com/PrithivirajDamodaran/FlashRank) | Small optional rerankers; defer dependency until measured relevance gain. | Apache-2.0; model-dependent resource use |
| [RAGAS](https://github.com/vibrantlabsai/ragas) | Separate retrieval/context quality from answer quality; offline exact-label metrics avoid judge/API cost. | Apache-2.0 README |
| [LongMemEval](https://github.com/xiaowu0162/LongMemEval) | Temporal reasoning, knowledge updates, abstention, multi-session recall. Use original synthetic local fixtures inspired by task categories. | MIT code; dataset terms separate |
| [LoCoMo](https://github.com/snap-research/locomo) | Long conversations / temporal and multi-hop questions; do not claim official benchmark score. | Repository custom/unclassified license; no dataset copied |
| [BEIR](https://github.com/beir-cellar/beir) | Precision/recall/MRR and lexical/dense comparisons. | Apache-2.0 code; per-dataset terms separate |

No new mandatory package, paid API, vector database, graph database or model download. Exact pgvector search is chosen as the correctness baseline; no unmeasured ANN default. Maintenance metadata is a snapshot, not a promise of support.

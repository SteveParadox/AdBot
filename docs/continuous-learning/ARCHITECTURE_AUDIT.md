# Continuous learning: initial architecture audit

PR #28 (scaffold/cognition-learning) already defines FeedbackRecord, EvaluationReport, OfflineEvaluator and paired fixture comparison. Its original manifest digest covers fixture IDs, not fixture or rubric content; its success-only review gate cannot detect citation or security degradation. gym.py extends the paired comparison without replacing the existing contracts.

Main branch inspection (e978edd85e7dee2f33cc6b11418617d2a6c96ee3): app/db.py provides SQLAlchemy Job, AgentTask (prompt/completion counters), AgentStep, AgentMemory, ResearchTask, ResearchConversation, OperationalEvent, ProviderQuota and Dataset (extraction-specific); app/research/api.py includes owner-scoped task lookup, evidence, cancellation and metrics; app/research/runner.py supplies the native research lifecycle; app/config.py has retention and resource budgets; app/privacy.py has log redaction. Logging redaction is not sufficient evidence of safe telemetry persistence. Some main files were unavailable on the PR ref; do not assume cross-branch compatibility.

Related open PRs: #26 memory, #27 collaborative research, #29 skill acquisition and #32 research orchestration. Their complete implementation and merge compatibility have not been audited.

## Delivered boundary

Content-addressed manifest metadata, partition overlap checks by declared provenance/content, matched recorded runs, quality/resource comparisons and conservative review nomination. Pure offline code; no network, task execution, model calls, configuration writes or production access. This is not a sandbox for executing untrusted code. Supplied digests, provenance and verdicts require independent verification by a future trusted adapter.

## Integration requirements not yet implemented

- Dedicated evaluation metadata in native PostgreSQL with immutable published records and transactional global partition validation; use existing authorized artifact references.
- Opt-in, minimized, redacted observation at native task completion; owner checks, retention and deletion; feedback verification separate from learning eligibility.
- Isolated fixture-only evaluation worker, restricted network, separate credentials/database and browser profile, trusted deterministic graders, held-out access controls and audit trail.
- Independently verified run evidence, multiple seeds, category metrics, confidence intervals and persisted baseline comparisons; no release based on self-reported outcomes.
- Owner-scoped API and frontend; reviewed prompt/model registries; no optimizer access to policy, authorization, network rules or production configuration.

The original scaffold review gate is not a production promotion gate. No automatic activation is provided. Do not expose either gate as an externally writable approval endpoint.

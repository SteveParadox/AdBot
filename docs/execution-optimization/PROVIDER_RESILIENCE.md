# Provider resilience and accounting

Existing adapters use a common canonical Pydantic decision/verification schema.
`capabilities.py` centralizes conservative schema, reasoning-parameter, output,
vision, context and supported-parameter metadata for configured adapters.
Unknown tool/streaming support remains unknown. Native Ollama and existing
provider-specific request construction remain in ModelClient. Explicit context
configuration and bounded learned compatibility adaptations stay authoritative.

Strict schemas, JSON mode and prompt-only JSON fallbacks retain local validation.
Complete standalone Markdown JSON fences are formatting-only recovery. Prefix
prose, multiple objects, truncated objects, arbitrary code, missing action targets
and invented fields remain invalid. When another provider is available, invalid
contracts hand off immediately instead of buying a redundant correction call.
Single-provider and legacy cloud-to-local handoffs can request one compact schema
correction within limits, avoiding unnecessary local model startup.

Every provider gets a fraction of the remaining global deadline, in addition to
existing per-provider caps. Compatibility corrections share that deadline.
Retries cannot restart the slice. Existing rate-limit Retry-After handling,
shared SQL cooldowns and per-task authentication rejections remain. Model contract
cooldowns also persist through hashed ProviderQuota identities, avoiding repeated
bad-contract calls in new tasks. Cooldowns expire naturally. This is a bounded
cooldown breaker, not a new probabilistic health-routing engine. Hedging is not
enabled: it would spend duplicate tokens without evidence that this workload
needs it.

Failure categories separate credentials, configuration, context, rate limiting,
response contracts, network/connection/read timeouts and outages. Diagnostics
record categories, provider/model and sizes without raw provider bodies or keys.
Existing resource admission reserves before dispatch and SQL quota settlement
uses provider usage when present. Unknown timeout/cancellation usage retains a
conservative input/output estimate; successful provider usage replaces admission
estimates. Usage telemetry separates reported and estimated tokens, and records
cached/reasoning subsets when supplied. Those subsets are not added twice to
total completion/input usage. Provider health does not alter stored task evidence.

No real cloud-provider smoke test is claimed. Compatibility changes are verified
with mocked transports, strict response fixtures and the existing cloud-chain
regression suite. Latency-weighted learned routing and provider capability
discovery remain integration work for the open AI-infrastructure PR.

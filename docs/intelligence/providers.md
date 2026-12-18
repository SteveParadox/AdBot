# Model dispatch and reviewed routing

The [Stage 4 provider study](stage4/providers/README.md) documents optional per-purpose and private endpoint restrictions, the first eligible review baseline, quota-window changes and the frozen fault comparison.

## Transport audit

A syntactically valid answer could previously survive a content filter, an explicit refusal, a pending tool request or a duplicate JSON field in the response envelope. Oversized usage values could reach accounting. A context rejection removed a dispatched request from the shared minute counter. A 422 response that explicitly rejected a schema stranded otherwise usable endpoints. Strict schema requests also sent the schema as prompt text. A 4,000 character decision fixture could fail before the first dispatch.

The request path still runs through `ModelClient`. The bounded prompt, wire schema, reserved output and image estimate are assembled in `model_context.py` and the transport. Strict schema and native schema paths omit the redundant schema from the user message. Object and prompt modes put it back. `model_contract.py` checks the envelope, completion status and local schema. Acceptance establishes a validated model response only. Action authorization, verification of claims and completion belong to the original callers.

Reported and estimated input and output accumulate separately. Missing dimensions retain the corresponding estimate. Cached and reasoning tokens are subsets. Invalid metadata fails closed. A context rejection charges a dispatched request and refunds rejected tokens. Failures during local accounting stop that request instead of causing another provider dispatch. An explicit refusal in an otherwise valid envelope ends the current request. No new remote tool execution is enabled.

## Optional configuration

Leave both settings empty for the configured provider order and built-in wire defaults. An example for a hypothetical OpenAI-compatible deployment is

```sh
export ADBOT_AI_WIRE_PROFILES='{"groq:example-model":{"response":"object","reasoning":"off","output":"max_tokens","max_output_tokens":1024}}'
```

Keys match an exact configured provider and model. Response modes are `schema`, `object` or `prompt`. Reasoning parameters are `reasoning`, `reasoning_effort` or `off`. Output fields are `max_tokens` or `max_completion_tokens`. A model cap of 256 to 8,000 tokens can only reduce the configured maximum. Context windows use the tighter provider and model limit. Native Ollama retains its protocol and context ceiling. Profiles cannot add endpoints, grant vision access or enable arbitrary request parameters.

`ADBOT_AI_ROUTING_REVIEWS` accepts up to 64 operator-supplied records matching `RoutingReview` in `backend/app/agent/provider_routing.py`. No reviews ship enabled. A release operator should compare each candidate and the configured primary on the same independent held-out cases with identical budgets, preserve the raw report and dataset, and record both SHA-256 digests. To bind a review to the model deployments, prompt, schema, purpose, visual mode and request settings, compute

```python
from app.agent.model_context import request_system
from app.agent.provider_routing import routing_signature

digest = routing_signature(cfg, kind, schema, request_system(kind, payload, system_prompt), visual=visual)
```

Record a new revision, approval, Unix expiry in seconds, mode, complexity, sample count and each provider's verified count, false successes, p95 milliseconds and mean cost per task in micro-USD including retries. Use null for unknown cost. The typed fixture example in `tests/test_reviewed_routing.py` is synthetic. A trusted operator must validate the evaluation and approval before installing it. Runtime checks the configuration digest and record shape. It does not fetch, authenticate or regrade external reports. Roll back by removing the review or restoring a previously evaluated compatible revision and reloading settings.

Only an all-cloud configured chain without a sticky handoff can reorder. A unique approved unexpired review must match purpose, simple or complex stratum, live or fixture mode and configuration. A peer needs at least 20 evaluated cases, zero false successes, at least one verified outcome, no lower verified count, compatible visual handling and p95 within its time slice. For tied quality, resource comparisons must be comparable and no worse. An unchanged result needs a reduction in false successes or an improvement in latency or cost. The sample floor is an admission rule, not a statistical test.

The preferred request retains the shared call, quota, health and deadline checks. Remaining providers keep their relative order. The agent's request record includes the matched revision, report digest, mode and cohort metrics. An evaluated first attempt uses primary admission accounting even when its deployment index is nonzero. Existing fallback and task recovery policies remain in force.

## Reproduction

The target after reproducing the nine transport defects was to pass all nine without changing their inputs or retry policy. [providers.json](providers.json) records each case. The baseline passed 0 of 9 and the upgraded snapshot passed 9 of 9. The deliberately selected defect cases measure transport behavior only. No real model, production latency, quality, cost or statistically significant routing improvement was evaluated. The timings include test harness overhead.

Run this Bash script at the repository root with the backend test environment activated. The baseline is expected to exit with nine test failures.

```bash
set -eu
base=764788e4c0de8070cd634a89fb5e5f53a9765059
upgraded=c7952eb2ca108350f85c158b04f1e1571c26d6f3
tmp=$(mktemp -d)
mkdir "$tmp"/{probe,baseline,upgraded}
git archive "$base:backend" | tar -x -C "$tmp/baseline"
git archive "$upgraded:backend" | tar -x -C "$tmp/upgraded"
cp "$tmp/baseline/tests/conftest.py" "$tmp/upgraded/tests/test_provider_reliability.py" "$tmp/probe/"
for variant in baseline upgraded
do
  (cd "$tmp/$variant" && python -m pytest -q --asyncio-mode=auto --tb=short "$tmp/probe" --junitxml="$tmp/provider-$variant.xml") || { code=$?; test "$variant" = baseline && test "$code" = 1 || exit "$code"; }
done
cd "$tmp/upgraded"
python -m pytest -q -m 'not browser' tests/{test_reviewed_routing,test_provider_reliability,test_model_response_contract,test_verification_incident,test_agent,test_provider_handoff,test_cloud_failover,test_adaptive_research_foundation,test_execution_orchestration,test_policy_resource_efficiency,test_reliability_features,test_planning,test_execution_intelligence,test_concurrency_audit,test_research}.py --tb=short
```

The broader isolated snapshot check passed 393 tests. One real Redis test skipped without an explicitly configured isolated server. The command deselected 26 browser tests. Separate application suites cover those resources.

## Remaining boundaries

Deployment capabilities are declared or adapted to explicit rejection. Availability is checked during dispatch. Complexity is a coarse stratum. External calibration, vendor billing reconciliation, dedicated reranker adapters and asynchronous remote reasoning jobs remain outside this dispatch path. Existing embedding and research ranking components keep separate contracts. Fallible provider accounting cannot prove actual billing or independently prove a correct answer.

## Second review

Three additional fault injections failed after the first comparison. A malformed token count could mask a refusal and a timeout or value error settling shared SQL quota could be misclassified as a failed provider. The client now retains the estimated charge on malformed refusal metadata and treats an uncertain quota update as a terminal local accounting error. The three new cases assert a single dispatched HTTP request apiece. They are separate from the original nine-case comparison.

Run the focused regression command from the current backend directory. It passed 188 tests with mocked providers and local browser fixtures during the second review.

```bash
python -m pytest -q tests/{test_provider_reliability,test_reviewed_routing,test_cloud_failover,test_model_response_contract,test_provider_handoff}.py --tb=short
```

## Test order check

The full suite exposed a fixture leak hidden by the focused test order. Running the truncation case first reproduced two failures among five cases at `0f8eecc349d27e7cc9918030f4a65b4b37159cee`. That test changed the shared cached output ceiling from 800 to 2,200 tokens and left the higher value in place. The cloud verifier correctly reserved 2,048 tokens for an empty criteria list, below the leaked ceiling. The fixture now restores its setting through pytest's monkeypatch. A new regression sets the 2,200 ceiling intentionally and verifies that missing usage retains the actual 2,048 reservation. Production limits and the original nine transport cases are unchanged.

From the backend directory, run the following SQLite check in suite order.

```bash
env -u ADBOT_TEST_DATABASE_URL python -m pytest -q tests/{test_cloud_failover,test_model_response_contract,test_provider_handoff,test_provider_reliability,test_reviewed_routing}.py --tb=short
```

All 189 cases passed after this fixture correction, including local browser fixtures.

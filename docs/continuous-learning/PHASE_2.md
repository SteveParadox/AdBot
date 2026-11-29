# AdBotGym phase 2: restricted offline integration

PR branch scaffold/cognition-learning, no production promotion or automatic changes.
This is a partial implementation of the requested production architecture.

## Native storage and telemetry

Alembic revision 832e00000001 adds native dataset manifests, participation, numeric observations and immutable-by-service review records. PostgreSQL-only publication uses transaction advisory locks to prevent concurrent partition contamination. Native worker finalization captures numeric terminal agent metrics in a separate transaction, only with ADBOT_LEARNING_ENABLED=true and an owner consent row. No raw browser sessions, text, credentials or provider payloads. Consent and internal review services must be exposed through an authenticated operator interface before ordinary users can use them. Do not enable collection without scheduled retention cleanup. Job initialization failure and research task coverage are not implemented.

The learning branch lacks main's 731d00000001_web_research migration. Rebase/resolve the migration graph with the current main and other cognition PRs before merging; never run upgrade heads blindly on production.

## Isolated static grader

From backend, build the dedicated image using an audited base image digest:
    docker build -f Dockerfile.adbotgym -t adbotgym-grader .
Run with fixture input on stdin:
    docker run --rm -i --network none --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit 16 --memory 128m --cpus 0.5 adbotgym-grader < fixture.json
Input is a JSON object with rubric, answer (arrays of id/answer/source strings), and rubric_digest, a SHA-256 of canonical JSON. The grader does exact matching independently of the answer producer. It does not execute browser actions or invoke models. Its output is quality metrics, not a security verdict; do not set safety_passed from this result. The worker needs an externally enforced timeout, trusted fixture inputs and audited image pinning before unattended use. Never mount production volumes, credentials, Docker socket or use production networks.

## Governance

Internal review types and services persist independent reviewer assertions, content-addressed human-authored prompt drafts limited to answer quality, model-review metadata, and candidate drafts linked to accepted feedback and development/validation datasets. They cannot promote prompts or models. Authentication, objective correction verification, independent evaluator provenance, evaluation report persistence and reviewer role enforcement remain integration work. Do not treat different reviewer strings as proof of independent authorization.

Opportunity identification counts distinct accepted task/category pairs; it emits review recommendations, not autonomous optimization. No automatic model training, routing changes or executable candidate generation.

Historical comparisons require identical dataset and configuration identifiers. Repeated seed summary reports variation without claiming independent statistical significance. Resource and latency measures are descriptive only. Actual baseline measurements are still pending.

## Verification status

Tests are authored but not executed against a checkout. Run the learning tests, migration upgrade/downgrade on disposable PostgreSQL, concurrent partition publication, consent revoke/capture race tests, and container isolation tests before enabling. No production deployment or benchmark run occurred.

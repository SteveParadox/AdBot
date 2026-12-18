"""Additional source accounting and history consistency checks under rollback."""
import hashlib
from pathlib import Path
from unittest.mock import patch

import boundaries
import probe


def cases():
    yield "valid", "", "", None
    for source in ("peer", "source"):
        changes = (
            ("job", "completed_at", None),
            ("job", "completed_at", 1),
            ("task", "memory.adaptive_budget", {}),
            ("task", "memory.adaptive_budget.max_steps", 1),
            ("task", "memory.adaptive_budget.max_model_calls", 2),
            ("task", "memory.adaptive_budget.max_tokens", 1),
            ("task", "memory.model_usage", {}),
            ("task", "memory.model_requests.0.request_chars", 0),
            ("task", "memory.model_requests.1.provider", ""),
            ("task", "memory.model_requests.2.estimated_input_tokens", -1),
            ("task", "memory.model_requests.2.model", "different-backend"),
            ("task", "memory.model_requests.0.provider", "unknown"),
            ("task", "prompt_tokens", 0),
            ("task", "completion_tokens", 0),
            ("memory", "properties.tokens", "0"),
            ("memory", "properties.input_tokens", "-1"),
            ("memory", "properties.retries", "23"),
            ("memory", "properties.provider_failures", "1"),
            ("memory", "properties.verification_failures", "1"),
            ("memory", "properties.failure", "verification"),
            ("memory", "properties.worker_receipt", "unconfirmed"),
            ("memory", "properties.model_calls", "4"),
            ("memory", "properties.successful_steps", "1"),
            ("memory", "properties.failed_steps", "1"),
        )
        for table, field, value in changes:
            key = f"{source}_{table}"
            yield f"{key}.{field}={value}", key, field, value


async def run(client, emit, baseline):
    emit(dict(accounting_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
    with patch.object(boundaries, "history_cases", cases), patch.object(boundaries, "live_cases", lambda: ()):
        await boundaries.exercise(client, emit, baseline)


if __name__ == "__main__":
    probe.run = run
    probe.main()

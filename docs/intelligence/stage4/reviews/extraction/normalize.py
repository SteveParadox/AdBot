"""Optional CPU diagnostic. The existing full extraction benchmark stays unchanged."""

import json
import os
from pathlib import Path
import secrets
import sys
from time import thread_time_ns


def measure(tree):
    os.environ.update(
        ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled", ADBOT_DATABASE_URL="sqlite:///:memory:"
    )
    sys.path.insert(0, str(Path(tree).resolve() / "backend"))
    from app.extraction.engine import process_record

    schema = {
        "name": "Timing", "identity_fields": ["url"],
        "fields": {
            "name": {"selector": "h2", "required": True},
            "price": {"type": "currency", "selector": ".price"},
            "url": {"type": "url", "selector": "a", "attribute": "href", "required": True},
        },
    }
    rows = [
        {"name": f"Public item {i}", "price": "$1,234.50",
         "url": f"/item/{i}" + ("?sort=asc&colour=gold#details" if i % 2 else "")}
        for i in range(1000)
    ]

    def one(row):
        return process_record(row, schema, "https://example.test/list")

    for row in rows[:100]:
        one(row)
    elapsed = []
    for _ in range(3):
        identities = set()
        for start in range(0, 1000, 100):
            batch = rows[start:start + 100]
            t0 = thread_time_ns()
            observed = [one(row) for row in batch]
            elapsed.append(thread_time_ns() - t0)
            for source, record in zip(batch, observed, strict=True):
                expected = {"name": source["name"], "price": "1234.50",
                            "url": "https://example.test" + source["url"].split("#")[0]}
                if record["validation_status"] != "valid" or record["data"] != expected:
                    raise ValueError("Incorrect normalized field")
                identities.add(record["identity"])
            del observed
        if len(identities) != len(rows):
            raise ValueError("Unexpected duplicate")
    return {"unique_inputs": len(rows), "repetitions": 3, "batch": 100, "cpu_ns": elapsed}


if __name__ == "__main__":
    print(json.dumps(measure(sys.argv[1])))

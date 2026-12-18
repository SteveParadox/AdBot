"""Only project the previously released 96 development descriptions, without keys."""

import hashlib
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "released-v1" / "development.json"


def rows(panel):
    if panel != "development":
        raise ValueError("Only released development data is supported")
    source = DATA.read_bytes()
    if (
        hashlib.sha256(source).hexdigest()
        != "eb926302846cc2696e501a4d106e58233654482b0e94afcaa8f16c6a2b0f3e0f"
    ):
        raise ValueError("Development source changed")
    items = [r for r in json.loads(source) if r["operation"] == "semantic"]
    if len(items) != 96 or len({r["id"] for r in items}) != len(items):
        raise ValueError("Unexpected membership panel")
    return items


if __name__ == "__main__":
    for item in rows("development"):
        fields = (
            "id",
            "subject",
            "name",
            "description",
            "label",
            "tags",
            "target_type",
            "record_type",
            "objective",
        )
        print(json.dumps({k: item[k] for k in fields if k in item}))

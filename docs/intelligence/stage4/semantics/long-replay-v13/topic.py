"""Hold the sentence and offer fixed while moving the topic of a disagreement."""
import json
import os
from pathlib import Path
import sys


def probe(backend):
    os.environ.update(ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
                      ADBOT_OFFLINE_SEMANTICS="disabled", ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled")
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership

    if Path(membership.__file__).resolve().parents[2] != backend.resolve():
        raise ValueError("incorrect backend")
    rows = []
    for wanted, topic in (
        ("match", "the parking spaces at our premises"),
        ("unknown", "whether we offer electric motor repairs"),
    ):
        for template in (
            "The current reports remain inconsistent about {}.",
            "Regarding {}, the current reports remain inconsistent.",
        ):
            item = {"id": str(len(rows)), "name": "Two Arches", "subject": "electric motor repairs",
                    "objective": "Find electric motor repairs.",
                    "description": "We offer electric motor repairs. " + template.format(topic)}
            result, = membership.evaluate([item], use_installed=False)
            rows.append({"input": item, "wanted": wanted, "result": result})
    return {"policy": membership.POLICY_VERSION, "cases": rows}


if __name__ == "__main__":
    print(json.dumps(probe(Path(sys.argv[1])), indent=2, allow_nan=False))

"""Post-hoc inspection of named-item relevance in available historical hints."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cases import CASES  # noqa: E402
from memory_query_review import review  # noqa: E402
from pair import read  # noqa: E402
from transfer_memory import RECORDS  # noqa: E402


def audit(folder):
    # Scope is narrow in the second task. Both products were legitimate
    # candidates on the original question. Count each name once per pair.
    requests = {case.code: case for case in [*CASES, *RECORDS]}
    decisions = review(folder)["details"]
    per_limit = defaultdict(Counter)
    rows = {**read(folder / "memory.jsonl"), **read(folder / "carryover.jsonl")}
    revision, = {record["revision"] for record in rows.values()}
    assert rows.keys() == decisions.keys()
    for code, row in rows.items():
        case, limit = code.split("-")
        other, target = [x.name.casefold() for x in requests[case].listings]
        assert target in decisions[code]["request"].casefold() and other not in decisions[code]["request"].casefold()
        assert row["context_limit"] == int(limit) and sorted(row["documents"]) == [0, 1]
        received = [item for batch in row["outgoing_history"] for item in batch]
        assert all(item["untrusted"] and item["kind"] == "research" for item in received)
        seen = {item["text"].casefold() for item in received}
        assert seen <= {text.casefold() for text in row["first"]["semantic"]}
        facts = {text.casefold() for kind, text, _ in row["claims"] if kind == "fact"}
        stored = {text.casefold() for text in row["semantic"]}
        per_limit[limit].update({
            "pairs": 1,
            "named_item_in_history": int(any(target in text for text in seen)),
            "other_item_in_history": int(any(other in text for text in seen)),
            "named_item_in_facts": int(any(target in text for text in facts)),
            "other_item_in_facts": int(any(other in text for text in facts)),
            "named_item_in_new_semantic_rows": int(any(target in text for text in stored)),
            "other_item_in_new_semantic_rows": int(any(other in text for text in stored)),
            "named_item_alone_credited": int(decisions[code]["selection"] == "target_only"),
        })
    return {"revision": revision, "by_limit": per_limit}


def paired(before, after):
    return {"before": audit(before), "after": audit(after)}


if __name__ == "__main__":
    print(json.dumps(paired(*map(Path, sys.argv[1:])), indent=2, sort_keys=True))

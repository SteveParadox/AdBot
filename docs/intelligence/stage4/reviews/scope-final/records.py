"""Second provider arm. Propose the displayed product/seller pair for every structured row."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run  # noqa: E402

literal = run.model_reply


def with_records(payload):
    reply = literal(payload)
    if payload["purpose"] == "research_synthesis":
        for row in payload["evidence"]:
            if row["kind"] != "structured":
                continue
            data = json.loads(row["quote"])
            name = data["product"]
            seller = data["offer"]["seller"]
            reply["claims"].append({"text": f"{name} ({seller}).", "kind": "fact", "evidence": [row["id"]]})
        reply["claims"] = reply["claims"][:payload["claim_limit"]]
    return reply


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--only", nargs="+")
    run.model_reply = with_records
    run.main(parser.parse_args())

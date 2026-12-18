"""Replay two upper bounds with a third, independently sourced unrelated observation."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cases import A, B, K, Request  # noqa: E402
import records  # noqa: E402
import run  # noqa: E402

THIRD = "https://orchard.example.com/store/west"
TESTS = [
    Request("U01", "Find exactly two hygrometers under $60 each.", (A, B, K)),
    Request("U02", "Find at most two hygrometers under $60 each.", (A, B, K)),
]
standard_transport = run.transport
project = run.project


def pages(listings, counts):
    transport = standard_transport(listings, counts)

    async def respond(request):
        if str(request.url) == "https://orchard.example.com/robots.txt":
            return httpx.Response(404)
        return await transport.handle_async_request(request)

    return httpx.MockTransport(respond)


def inspect(task, case, counts):
    from app.research.evidence import citation_markdown
    from app.research.shopping_review import current_review

    row = project(task, case, counts)
    result = task["result"]
    sources = {s["id"]: s for s in result["sources"]}
    evidence = {e["id"]: e for e in result["evidence"]}
    related = [e for e in evidence.values() if sources[e["source_id"]]["url"] == THIRD]
    statements = [e for e in related if e["kind"] == "quote" and K.name in e["quote"]]
    visible = [i for i in row["products"] if i["source"] == 2]

    def check(projection):
        # The real worker has already published the original result. This isolated call
        # checks the independent shopping re-verifier on in-memory copies only.
        return current_review(SimpleNamespace(
            result=projection, intent=task["intent"], context={"country": "US"},
            question=SimpleNamespace(question=case.question),
        ))

    altered = None
    if statements:
        statement = statements[0]
        candidate = deepcopy(result)
        candidate["claims"].append({"kind": "fact", "text": statement["quote"],
                                    "evidence": [statement["id"]], "independent_sources": 1})
        candidate["answer"] = citation_markdown(candidate["claims"], evidence, sources, require_all=True)
        altered = check(candidate)
    return {**row, "review": {
        "maximum": result["verification"]["shopping"]["maximum"],
        "raw_unrelated_quote_available": bool(statements),
        "raw_unrelated_product_available": any(e["kind"] == "structured" for e in related),
        "unrelated_product_displayed": bool(visible),
        "unrelated_name_in_facts": any(kind == "fact" and K.name in text for kind, text, _ in row["claims"]),
        "unrelated_name_in_memory": any(K.name in text for text in row["semantic"]),
        "original_scope_accepted": check(deepcopy(result)),
        "added_unrelated_fact_accepted": altered,
    }}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.set_defaults(only=None)
    run.CASES = TESTS
    run.URLS = (*run.URLS, THIRD)
    run.model_reply = records.with_records
    run.project = inspect
    run.transport = pages
    run.main(parser.parse_args())

"""One requested product, two reported observations. No evaluation labels in the model payload."""
import argparse
from dataclasses import replace
from html import escape
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cases import A, B, C, K, Request  # noqa: E402
from merchant_trace import trace  # noqa: E402
import records  # noqa: E402
import run  # noqa: E402

ORIGINAL = run.page
PROJECT = run.project
OTHER = replace(A, seller="Harbor Science")
SECOND = replace(A, seller="Foss Retail")


def report(index, listing):
    # Distinct mock publishers record their own observations. Even a
    # merchant-specific positive has two separately worded source reports.
    page = ORIGINAL(index, listing)
    if index == 0:
        text = f"Cedar Consumer Survey documented a {listing.name} offer from {listing.seller} during its retail inventory check."
    else:
        text = f"{listing.seller} carried the {listing.name} in the market sample recorded by Linden Field Notes."
    return re.sub(r"<p>.*?</p>", "<p>" + escape(text) + "</p>", page, count=1)


def publication(task, case, counts):
    from app.db import MemoryEntry, transaction
    from sqlalchemy import select

    observed = PROJECT(task, case, counts)
    result = task["result"]
    source = {s["id"]: run.URLS.index(s["url"]) for s in result["sources"]}
    evidence = {r["id"]: source[r["source_id"]] for r in result["evidence"]}
    with transaction() as session:
        entries = session.scalars(select(MemoryEntry).where(
            MemoryEntry.source_job_id == task["id"], MemoryEntry.category == "semantic")).all()
        witnesses = sorted((entry.content, sorted({evidence[key] for ref in entry.provenance
                                                  for key in ref.get("evidence_ids", [])}))
                           for entry in entries)
    assert [text for text, _ in witnesses] == observed["semantic"]
    return {**observed, "semantic_witnesses": witnesses}


BRAND = "Find one hygrometer from the Tundra brand under $60."
EXCEPT_BRAND = "Find one hygrometer under $60 excluding Tundra models."
EXCEPT_MODEL = "Find one hygrometer under $60 excluding Vale models."
NAMED = "Find one Tundra Vale hygrometer under $60."
CATEGORY = "Find one hygrometer under $60."
SELLER = "Find one Tundra Vale hygrometer sold by Fern Laboratory under $60."
EXCEPT_SELLER = "Find one Tundra Vale hygrometer under $60 excluding items sold by Harbor Science."
REQUESTS = [
    Request("I01", BRAND, (A, C)), Request("I02", BRAND, (A, OTHER)),
    Request("I03", EXCEPT_BRAND, (A, C)), Request("I04", EXCEPT_BRAND, (replace(C, seller=A.seller), C)),
    Request("I05", EXCEPT_MODEL, (B, A)), Request("I06", EXCEPT_MODEL, (B, replace(B, seller=A.seller))),
    Request("I07", NAMED, (B, A)), Request("I08", NAMED, (OTHER, A)),
    Request("I09", CATEGORY, (A, K)), Request("I10", CATEGORY, (A, SECOND)),
    Request("I11", SELLER, (OTHER, A)), Request("I12", SELLER, (A, A)),
    Request("I13", EXCEPT_SELLER, (A, OTHER)), Request("I14", EXCEPT_SELLER, (A, SECOND)),
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.set_defaults(only=None)
    run.CASES = REQUESTS
    run.run_case = trace
    run.page = report
    run.project = publication
    run.model_reply = records.with_records
    run.main(parser.parse_args())

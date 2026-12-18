"""Inspect whether the answer gate and the separate quantity gate agree on dated facts."""

import argparse
from contextlib import chdir
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import collect  # noqa: E402

PERIODS = (
    "From 2020 to 2022",
    "From 1870 to 1872",
    "In March 2020",
    "During Q2 2021",
    "In 1870",
    "On 2022-04-14",
    "On April 14, 2022",
    "During 2020–2022",
    "Between 2020 and 2022",
    "In 2022",
)
INVENTORIES = (
    "Collect between 12 and 16 suppliers.",
    "List between 2020 and 2022 records.",
    "From 2020 to 2022, list 16 suppliers.",
)


def diagnose():
    from app.agent.outcomes import quantity_request, quantity_verdict
    from app.agent.routing import factual_question
    from app.research.coverage import coverage_gaps
    from app.research.requirements import facets

    results = {}
    fact = "Keld Pier had a width of 25 metres."
    for period in PERIODS:
        question = f"{period}, what was the width of Keld Pier?"
        requirement = quantity_request(question)
        results[question] = {
            "quantity": requirement,
            "quantity_gaps": quantity_verdict(requirement)["missing"] if requirement else [],
            "periods": [getattr(facet, "period", "<unavailable>") for facet in facets(question)],
        }
        for key, text in (("undated", fact), ("dated", f"{period}, {fact}")):
            claims = [{"text": text, "evidence_ids": ["0"]}]
            observed = {"0": {"id": "0", "quote": text, "url": "http://127.0.0.1/"}}
            results[question][key] = coverage_gaps(question, [], claims, observed)
    routes = {}
    for q in ("How deep was Sedge Lake on 2023-10-12?", "What was the depth of Sedge Lake on 2023-10-12?"):
        routes[q] = {"factual_question": bool(factual_question(q))}
        for day in (11, 12):
            text = f"On 2023-10-{day}, Sedge Lake was 18 metres deep."
            claims = [{"text": text, "evidence_ids": ["0"]}]
            observed = {"0": {"id": "0", "quote": text, "url": "http://127.0.0.1/"}}
            routes[q][day] = coverage_gaps(q, [], claims, observed)
    return {
        "coverage": results,
        "inventories": {q: quantity_request(q) for q in INVENTORIES},
        "routes": routes,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("revision")
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{40}", args.revision):
        parser.error("Expected an exact revision SHA")
    source = subprocess.check_output(["git", "archive", args.revision, "backend/app"])
    with TemporaryDirectory() as directory, chdir(directory):
        with tarfile.open(fileobj=io.BytesIO(source)) as archive:
            archive.extractall(directory, filter="data")
        collect.exercise(args.revision, Path("metadata.json"), [])
        output = {"revision": args.revision, **diagnose()}
    args.file.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")

"""Exploratory question parsing when a period and a publication are both required."""

from contextlib import chdir
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import collect  # noqa: E402


def inspect():
    from app.agent.routing import factual_question
    from app.agent.source_scope import required_source
    from app.research.coverage import coverage_gaps
    from app.research.requirements import facets

    rows = {}
    source = "according to the Bay Almanac"
    for period in ("in 2022", "from 2020 to 2022"):
        for first, last in ((period, source), (source, period)):
            intro = first[0].upper() + first[1:]
            question = f"{intro}, {last}, what was the width of Keld Pier?"
            rows[question] = {
                "source": required_source(question),
                "route": bool(factual_question(question)),
                "periods": [item.period for item in facets(question)],
            }
            fact = "Keld Pier had a width of 25 metres."
            for label, text in (
                ("undated", fact),
                ("dated", f"{period.capitalize()}, {fact}"),
                ("other", f"In 2019, {fact}"),
            ):
                evidence = {"0": {"id": "0", "url": "http://127.0.0.1/", "quote": text}}
                claims = [{"text": text, "evidence_ids": ["0"]}]
                rows[question][label] = coverage_gaps(question, [], claims, evidence)
    return rows


if __name__ == "__main__":
    revision, path = sys.argv[1:]
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Expected a complete commit SHA")
    source = subprocess.check_output(["git", "archive", revision, "backend/app"])
    with TemporaryDirectory() as directory, chdir(directory):
        with tarfile.open(fileobj=io.BytesIO(source)) as archive:
            archive.extractall(directory, filter="data")
        collect.exercise(revision, Path("metadata.json"), [])
        observed = {"revision": revision, "cases": inspect()}
    Path(path).write_text(json.dumps(observed, indent=2) + "\n")

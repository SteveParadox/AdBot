"""Identity when an authorized catalog replaces the current record at one URL."""
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from benchmark_stage4_coordination import start  # noqa: E402


def check(name, *, fragment=False, heading=True, short=True):
    from app.agent.research import ranked_chunks, capture_evidence, comparison_coverage

    entities = ["Palm West", "Palm East"]
    objective = "Compare Palm West and Palm East on price."
    evidence, added = [], []
    for step, (owner, amount) in enumerate(zip([*entities, entities[1], entities[1]],
                                             ["45", "45", "32", "32"], strict=True), 1):
        quote = ("Price: €" + amount if short else
                 "Palm costs €" + amount + ". This is a published figure.")
        chunks = [{"quote": quote, "heading": owner if heading else "", "row": False}]
        ranked = ranked_chunks(chunks, objective, owner, entities, ["price"])
        suffix = "#" + owner.replace(" ", "-") if fragment else ""
        page = {"url": "https://catalog.example.org/" + suffix, "title": owner,
                "http_status": 200, "research_chunks": ranked}
        added.append(capture_evidence(page, evidence, step, entities, ["price"]))
    coverage = comparison_coverage(evidence, entities, ["price"])
    return {"name": name, "added": added, "covered": {k: len(v["price"]) for k, v in coverage.items()},
            "owners": [[r["source_title"], r["heading"], r["quote"]] for r in evidence],
            "ok": added == [1, 1, 1, 0] and len({r["id"] for r in evidence}) == 3}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-dynamic-") as directory:
        engine = start(directory)
        try:
            rows = [check("named_field"), check("title_field", heading=False),
                    check("title_fragment", heading=False, fragment=True),
                    check("declared_heading", short=False), check("declared_title", short=False, heading=False)]
            print(json.dumps(rows, indent=2, ensure_ascii=False))
        finally:
            engine.dispose()

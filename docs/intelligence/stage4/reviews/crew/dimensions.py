"""Diagnose the observation and pre-review comparison gates on common metric forms."""
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from benchmark_stage4_coordination import start  # noqa: E402


EXAMPLES = [
    ("price", "Lake", "Moss", "Lake costs £2 more than Moss.", "Lake costs £7.", "Moss costs £5."),
    ("weight", "Lake", "Moss", "Lake weighs 2 kg more than Moss.", "Lake weighs 7 kg.", "Moss weighs 5 kg."),
    ("weight", "Lake", "Moss", "Lake weighs 2 kg more than Moss.",
     "The weight of Lake is 7 kg.", "The weight of Moss is 5 kg."),
    ("height", "Mesa", "Otter", "Mesa is 3 m higher than Otter.", "Mesa is 7 m high.", "Otter is 4 m high."),
    ("height", "Mesa", "Otter", "Mesa is 3 m higher than Otter.",
     "The height of Mesa is 7 m.", "The height of Otter is 4 m."),
    ("price", "Norwich Plus", "Gannet", "Norwich Plus costs €10 more than Gannet.",
     "Norwich Plus costs €90.", "Gannet costs €80."),
    ("price", "Norwich East", "Gannet", "Norwich East costs €10 more than Gannet.",
     "Norwich East costs €90.", "Gannet costs €80."),
]


def diagnose(item):
    from app.agent.research import comparison_entities, comparison_coverage, capture_evidence, ranked_chunks
    from app.research.comparison import comparison_number_supported
    from app.research.coverage import coverage_gaps

    dim, left, right, proposal, a, b = item
    objective = f"Compare {left} and {right} on {dim}."
    entities = comparison_entities(objective)
    chunks = [{"heading": name, "quote": text + " This is a published figure.", "row": False}
              for name, text in ((left, a), (right, b))]
    ranked = ranked_chunks(chunks, objective, "Bulletin", entities, [dim])
    observed = []
    capture_evidence({"url": "https://catalog.example.org/", "http_status": 200, "research_chunks": ranked},
                     observed, 1, entities, [dim])
    coverage = all(v[dim] for v in comparison_coverage(observed, entities, [dim]).values())
    rows = {r["id"]: r for r in observed}
    return {"objective": objective, "stated": [a, b], "proposal": proposal, "seen": len(observed),
            "scope_complete": coverage,
            "arithmetic": comparison_number_supported(proposal, [r["quote"] for r in observed], entities),
            "coverage_gaps": coverage_gaps(objective, (), [{"text": proposal, "evidence_ids": list(rows)}], rows)}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-dimensions-") as directory:
        engine = start(directory)
        try:
            print(json.dumps([diagnose(item) for item in EXAMPLES], ensure_ascii=False, indent=2))
        finally:
            engine.dispose()

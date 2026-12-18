"""Post hoc coverage-only recheck of the field candidate's failed direct cases."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "backend"))
from app.research.coverage import coverage_gaps  # noqa: E402

HERE = Path(__file__).resolve().parent
failed = json.loads((HERE / "after.json").read_text())["groups"]["target_2_direct"]["failures"]
for case in json.loads((HERE / "heldout.json").read_text()):
    if case["id"] not in failed:
        continue
    title = case["subject"]
    quote = f"{case['field']}: {case['answer']}"
    objective = f"What is the {case['field'].lower()} of {title}?"
    source = {"id": "e1", "url": "https://example.invalid/a", "heading": title, "source_title": title,
              "quote": quote, "extraction_method": "rendered_dom"}
    claims = [{"text": quote, "evidence_ids": ["e1"]}]
    gaps = coverage_gaps(objective, (), claims, {"e1": source})
    print(json.dumps({"id": case["id"], "coverage_only": not gaps}, sort_keys=True))

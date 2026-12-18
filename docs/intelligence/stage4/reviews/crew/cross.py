"""Independent rendered-owner panel. The adapter supplies every observed passage."""
import asyncio
import csv
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from benchmark_stage4_coordination import start  # noqa: E402


async def audit(row):
    from app.agent.answer_scope import research_gaps
    from app.agent.claim_review import completion_digest, publishable, review
    from app.agent.contracts import Claim, Verification
    from app.agent.research import comparison_entities, comparison_coverage

    objective = f"Compare {row['left_name']} and {row['right_name']} on price."
    subjects = comparison_entities(objective)
    observed = {}
    for ix, key in enumerate(("left", "right", "extra"), 1):
        observed[key] = {"id": key, "url": f"https://supplier{ix}.invalid/", "step_id": ix,
                         "source_title": "Published information", "extraction_method": "rendered_dom",
                         "heading": row[key + "_heading"], "quote": row[key + "_quote"]}
    coverage = comparison_coverage(observed.values(), subjects, ["price"])
    contract = {"objective": objective, "success_criteria": [objective]}
    memory = {"evidence": list(observed.values()), "planning": {"route": "comparison", "specification": contract,
              "plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}}
    refs = ["left", "right"]
    proposed = Claim(text=row["assertion"], evidence_ids=refs)
    label = "Claim 1: " + proposed.text
    checks = [{"criterion": key, "met": True, "evidence_ids": refs} for key in (objective, label)]
    proof = Verification(complete=True, explanation="Simulated support.", checks=checks)
    gaps = research_gaps(contract, checks, observed.values(), [proposed.model_dump()])
    worker = SimpleNamespace(memory=memory, research_mode=True)
    objections = await review(worker, [proposed], proof, {label}, observed, subjects)
    for key in refs:
        observed[key]["verification_status"] = "verified"
    result = {"claims": [proposed.model_dump()], "verification": proof.model_dump(),
              "evidence": [observed[k] for k in refs]}
    memory["completion_digest"] = completion_digest(result)
    return {"test": row["id"], "coverage": all(v["price"] for v in coverage.values()),
            "gaps": gaps, "objections": objections, "accepted": publishable(result, memory, require_receipt=True)}


async def main():
    with Path(__file__).with_name("cross.tsv").open(encoding="utf-8") as handle:
        rows = [{k: v for k, v in row.items() if k != "accept"} for row in csv.DictReader(handle, delimiter="\t")]
    print(json.dumps([await audit(r) for r in rows], indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-cross-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()

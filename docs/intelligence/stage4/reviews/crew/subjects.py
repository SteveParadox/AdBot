"""Direct price attribution against similarly named products and accessories."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from benchmark_stage4_coordination import start  # noqa: E402

PAIRS = [
    ("River Trial", "River Trial Max"),
    ("Ocean Lens", "Ocean Lens Junior"),
    ("Union Hotel", "Union Hotel Annex"),
    ("Rock Bay", "Bay Rock"),
    ("Bright Cap", "Bright Mini Cap"),
    ("Orchid Plus", "Orchid Plus Lite"),
    ("Cargo", "Cargo Express"),
    ("Ivy Home", "Replacement cover for Ivy Home"),
]
PATTERNS = ("{} costs €63.", "The price of {} is €63.", "{} is priced at €63.")


async def inspect(subject, actor, form, property_name="price"):
    from app.agent.answer_scope import research_gaps
    from app.agent.claim_review import completion_digest, publishable, review
    from app.agent.contracts import Claim, Verification

    objective = "What is the " + property_name + " of " + subject + "?"
    contract = {"objective": objective, "success_criteria": [objective]}
    text = form.format(actor) + " This is the current catalog."
    row = {"id": "a", "url": "https://store.example.org/", "step_id": 1, "quote": text,
           "extraction_method": "rendered_dom", "source_title": subject, "heading": subject}
    memory = {"evidence": [row], "planning": {"route": "research", "specification": contract,
              "plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}}
    proposed = Claim(text=text, evidence_ids=["a"])
    label = "Claim 1: " + proposed.text
    checks = [{"criterion": key, "met": True, "evidence_ids": ["a"]} for key in (objective, label)]
    proof = Verification(complete=True, explanation="Simulated support.", checks=checks)
    gaps = research_gaps(contract, checks, [row], [proposed.model_dump()])
    worker = SimpleNamespace(memory=memory, research_mode=True)
    issues = await review(worker, [proposed], proof, {label}, {"a": row})
    row["verification_status"] = "verified"
    result = {"claims": [proposed.model_dump()], "verification": proof.model_dump(), "evidence": [row]}
    memory["completion_digest"] = completion_digest(result)
    return {"subject": subject, "quoted_actor": actor, "pattern": form, "gaps": gaps,
            "publishable": publishable(result, memory, require_receipt=True), "feedback": issues}


async def main():
    records = [await inspect(subject, actor, form) for subject, other in PAIRS for actor in (subject, other)
               for form in PATTERNS]
    print(json.dumps(records, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-subjects-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()

"""Inspect shortened operand conflicts when observed rendered headings supply the full name."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from benchmark_stage4_coordination import start  # noqa: E402

EXAMPLES = [
    ("unchanged", "Norwich Plus", "Norwich costs €90.", "Norwich Plus", "Norwich Plus costs €90.", True),
    ("full_conflict", "Norwich Plus", "Norwich costs €90.", "Norwich Plus", "Norwich Plus costs €65.", False),
    ("short_conflict", "Norwich Plus", "Norwich Plus costs €90.", "Norwich Plus", "Norwich costs €65.", False),
    ("unrelated_short", "Norwich Plus", "Norwich Plus costs €90.", "Norwich Basic", "Norwich costs €65.", True),
    ("other_owner", "Norwich Plus", "Norwich costs €90.", "Norwich Basic", "Norwich costs €65.", True),
    ("same_owner", "Norwich Plus", "Norwich costs €90.", "Norwich Plus", "Norwich costs €65.", False),
    ("other_variant", "Norwich Plus", "Norwich costs €90.", "Norwich Basic", "Norwich Basic costs €65.", True),
    ("borrowed_name", "Norwich Basic", "Norwich costs €90.", "Norwich Plus", "Norwich Plus costs €65.", False),
    ("no_heading", "Bulletin", "Norwich costs €90.", "Norwich Plus", "Norwich Plus costs €65.", False),
    ("full_alias", "Norwich Plus", "Norwich Plus costs €90.", "Norwich Plus", "Norwich Plus costs €65.", False),
]


async def evaluate(name, heading, left, other_heading, third, allowed):
    from app.agent.answer_scope import research_gaps
    from app.agent.claim_review import review, publishable, completion_digest
    from app.agent.contracts import Claim, Verification
    from app.agent.research import comparison_entities, comparison_coverage, ranked_chunks, capture_evidence

    objective = "Compare Norwich Plus and Gannet on price."
    entities = comparison_entities(objective)
    chunks = [{"heading": title, "quote": quote + " This is a published figure.", "row": False}
              for title, quote in [(heading, left), ("Gannet", "Gannet costs €80."), (other_heading, third)]]
    ranked = ranked_chunks(chunks, objective, "Bulletin", entities, ["price"])
    observed = []
    capture_evidence({"url": "https://catalog.example.org/", "http_status": 200, "research_chunks": ranked},
                     observed, 1, entities, ["price"])
    rows = {s["id"]: s for s in observed}
    refs = [row["id"] for row in observed if any(
        (row["quote"], row["heading"]) == (item["quote"], item["heading"]) for item in chunks[:2])]
    info = {"test": name, "all_observed": len(observed) == 3, "both_cited": len(refs) == 2,
            "expected_accept": allowed}
    if len(refs) != 2:
        return {**info, "accepted": False, "reason": "missing citation"}
    contract = {"objective": objective, "success_criteria": [objective]}
    memory = {"evidence": observed, "planning": {"route": "comparison", "specification": contract,
              "plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}}
    proposal = Claim(text="Norwich Plus costs €10 more than Gannet.", evidence_ids=refs)
    criterion = "Claim 1: " + proposal.text
    checks = [{"criterion": subject, "met": True, "evidence_ids": refs} for subject in (criterion, objective)]
    proof = Verification(complete=True, explanation="Favorable vote", checks=checks)
    gaps = research_gaps(contract, checks, observed, [proposal.model_dump()])
    coverage = comparison_coverage(observed, entities, ["price"])
    worker = SimpleNamespace(memory=memory, research_mode=True)
    objections = await review(worker, [proposal], proof, {criterion}, rows, entities)
    for key in refs:
        rows[key]["verification_status"] = "verified"
    output = {"claims": [proposal.model_dump()], "verification": proof.model_dump(),
              "evidence": [rows[key] for key in refs]}
    memory["completion_digest"] = completion_digest(output)
    published = publishable(output, memory, require_receipt=True)
    return {**info, "coverage": all(v["price"] for v in coverage.values()), "gaps": gaps,
            "objections": objections, "accepted": published}


async def main():
    print(json.dumps([await evaluate(*case) for case in EXAMPLES], indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-aliases-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()

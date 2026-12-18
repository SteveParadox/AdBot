"""Cross-check real public review functions with synthetic table and prose evidence."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from benchmark_stage4_coordination import start  # noqa: E402


def entry(key, layout, amount, owner="River Trial"):
    row = {"id": key, "url": f"https://{key}.example.org/", "step_id": 1 if key == "a" else 2,
           "extraction_method": "rendered_dom", "source_title": owner, "heading": owner}
    if layout == "prose":
        return {**row, "quote": f"{owner} costs {amount}."}
    if layout == "field":
        return {**row, "quote": f"Price: {amount}"}
    horizontal = layout == "horizontal"
    label = owner if horizontal else "Price"
    return {**row, "heading": "Details", "row": True, "quote": f"{label} {amount}",
            "table_owner": "" if horizontal else owner, "table_header": "Price" if horizontal else "",
            "table_value": amount, "table_label": label}


async def inspect(left, right, amount, owner, expected, *, supplied=None, question=None):
    from app.agent.answer_scope import research_gaps
    from app.agent.claim_review import completion_digest, publishable, review
    from app.agent.contracts import Claim, Verification

    objective = question or "What is the price of River Trial?"
    contract = {"objective": objective, "success_criteria": [objective]}
    rows = supplied or {"a": entry("a", left, "€18"), "b": entry("b", right, amount, owner)}
    memory = {"evidence": list(rows.values()), "planning": {"route": "research", "specification": contract,
              "plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}}
    proposed = Claim(text=rows["a"]["quote"], evidence_ids=["a"])
    label = "Claim 1: " + proposed.text
    checks = [{"criterion": key, "met": True, "evidence_ids": ["a"]} for key in (objective, label)]
    proof = Verification(complete=True, explanation="Simulated support.", checks=checks)
    gaps = research_gaps(contract, checks, rows.values(), [proposed.model_dump()])
    worker = SimpleNamespace(memory=memory, research_mode=True)
    problems = await review(worker, [proposed], proof, {label}, rows)
    rows["a"]["verification_status"] = "verified"
    result = {"claims": [proposed.model_dump()], "verification": proof.model_dump(), "evidence": [rows["a"]]}
    memory["completion_digest"] = completion_digest(result)
    return {"offered": left, "additional": right, "same_actor": owner == "River Trial", "value": amount,
            "expected_dispute": expected, "detected": bool(memory["claim_review"].get("disputed")),
            "publishable": publishable(result, memory, require_receipt=True), "gaps": gaps, "feedback": problems}


async def main():
    forms = ("vertical", "horizontal", "prose", "field")
    records = [await inspect(left, right, amount, owner, expected) for left in forms for right in forms
               for amount, owner, expected in (("€18.00", "River Trial", False), ("€63", "River Trial", True),
                                               ("€63", "River Trial Max", False))]
    print(json.dumps(records, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-forms-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()

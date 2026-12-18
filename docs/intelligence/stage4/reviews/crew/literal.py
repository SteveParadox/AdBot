"""A quoted comparison can be contradicted by observed individual values."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from benchmark_stage4_coordination import start  # noqa: E402

CASES = [
    ("signed", "Dove is cheaper than Kestrel.", "Dove costs €19.", "Kestrel costs €10.", False),
    ("agrees", "Dove is cheaper than Kestrel.", "Dove costs €9.", "Kestrel costs €10.", True),
    ("wrong_delta", "Dove costs €7 more than Kestrel.", "Dove costs €19.", "Kestrel costs €10.", False),
    ("exact_delta", "Dove costs €9 more than Kestrel.", "Dove costs €19.", "Kestrel costs €10.", True),
    ("equal", "Dove costs more than Kestrel.", "Dove costs €10.", "Kestrel costs €10.", False),
    ("wrong_base", "Dove costs 25% more than Kestrel.", "Dove costs €25.", "Kestrel costs €10.", False),
    ("scope", "Dove is cheaper than Kestrel.", "Dove costs €19 for members.", "Kestrel costs €10.", True),
    ("cadence", "Dove is cheaper than Kestrel.", "Dove costs €19 per year.", "Kestrel costs €10 per month.", True),
    ("date", "Dove is cheaper than Kestrel.", "Dove cost €19 in 2020.", "Kestrel costs €10.", True),
    ("subject", "Dove is cheaper than Kestrel.", "Dove Plus costs €19.", "Kestrel costs €10.", True),
    ("negated", "Dove is cheaper than Kestrel.", "Dove does not cost €19.", "Kestrel costs €10.", True),
    ("metric", "Dove weighs 3 kg more than Kestrel.", "Dove weighs 4 kg.", "Kestrel weighs 8 kg.", False),
]


async def run(case, include_operands):
    from app.agent.claim_review import completion_digest, publishable, review
    from app.agent.contracts import Claim, Verification
    from app.research.evidence import claim_supported
    from app.research.graph import reconcile

    name, text, first, second, accept = case
    citations = list("abc") if include_operands else ["a"]
    observed = {key: {"id": key, "step_id": i, "url": f"https://{key}.example.org/",
                      "quote": quote, "source_id": key, "kind": "quote"}
                for i, (key, quote) in enumerate(zip("abc", (text, first, second), strict=True), 1)}
    sources = {k: {"url": row["url"], "independence_group": k} for k, row in observed.items()}
    quick = False
    if claim_supported("fact", text, [observed[k]["quote"] for k in citations]):
        claims, _, _, _ = reconcile([{"kind": "fact", "text": text, "evidence": citations}], observed, sources)
        quick = any(c["kind"] == "fact" for c in claims)
    proposed = Claim(text=text, evidence_ids=citations)
    rule = "Claim 1: " + text
    verification = Verification(complete=True, explanation="Favorable simulated vote", checks=[
        {"criterion": c, "met": True, "evidence_ids": citations} for c in ("objective", rule)
    ])
    memory = {"evidence": list(observed.values()),
              "planning": {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}}
    problems = await review(SimpleNamespace(memory=memory, research_mode=True), [proposed],
                            verification, {rule}, observed)
    for key in citations:
        observed[key]["verification_status"] = "verified"
    result = {"claims": [proposed.model_dump()], "verification": verification.model_dump(),
              "evidence": [observed[key] for key in citations]}
    memory["completion_digest"] = completion_digest(result)
    return {"test": name, "all_cited": include_operands, "expected": accept,
            "agent": publishable(result, memory, require_receipt=True), "quick": quick, "feedback": problems}


async def main():
    rows = [await run(case, include) for case in CASES for include in (False, True)]
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-literal-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()

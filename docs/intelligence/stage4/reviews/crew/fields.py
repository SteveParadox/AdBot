"""Reproduce observation deduplication across distinct rendered owners."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from benchmark_stage4_coordination import start  # noqa: E402


async def check(name, candidates, expected_count, *, expected_conflict=False, row=False):
    from app.agent.research import ranked_chunks, capture_evidence, comparison_coverage
    from app.agent.claim_review import review
    from app.agent.contracts import Claim, Verification

    entities = ["Hollow", "Wild"]
    chunks = [{"heading": heading, "quote": ("Price €" if row else "Price: €") + amount, "row": row,
               **({"table_label": "Price", "table_value": "€" + amount, "table_owner": ""} if row else {})}
              for heading, amount in candidates]
    ranked = ranked_chunks(chunks, "Compare Hollow and Wild on price.", "Bulletin", entities, ["price"])
    observation = {"url": "https://catalog.example.org/", "http_status": 200, "research_chunks": ranked}
    observed = []
    captured = capture_evidence(observation, observed, 1, entities, ["price"])
    repeated = capture_evidence(observation, observed, 2, entities, ["price"])
    coverage = comparison_coverage(observed, entities, ["price"])
    mapped = {row["id"]: row for row in observed}
    review_conflict = None
    if not row:
        item = next((s for s in observed if s["heading"] == "Wild" and s["quote"].endswith("32")), None)
        if item:
            worker = SimpleNamespace(memory={"evidence": observed}, research_mode=True)
            proposal = Claim(text=item["quote"], evidence_ids=[item["id"]])
            criterion = "Claim 1: " + proposal.text
            check = {"criterion": criterion, "met": True, "evidence_ids": proposal.evidence_ids}
            verification = Verification(complete=True, explanation="Favorable vote", checks=[check])
            await review(worker, [proposal], verification, {criterion}, mapped)
            review_conflict = bool(worker.memory["claim_review"].get("disputed"))
    complete = all(v["price"] for v in coverage.values())
    ok = (captured == expected_count == len(observed) == len(mapped) and not repeated and complete
          and (review_conflict is None or review_conflict == expected_conflict))
    return {"test": name, "ok": ok, "ranked": len(ranked), "expected_scoped_observations": expected_count,
            "captured": captured, "added_on_repeat": repeated, "unique_refs": len(mapped),
            "all_covered": complete, "disputed": review_conflict, "expected_dispute": expected_conflict,
            "retained": [[s["heading"], s["quote"]] for s in observed]}


async def main():
    same = [("Hollow", "45"), ("Wild", "45")]
    different = [("Hollow", "45"), ("Wild", "32")]
    results = [
        await check("equal_prices", same, 2),
        await check("different_prices", different, 2),
        await check("same_heading_duplicate", different + [("Wild", "32")], 2),
        await check("scope_conflict", same + [("Wild", "32")], 3, expected_conflict=True),
        await check("scope_conflict_reordered", same[::-1] + [("Wild", "32")], 3, expected_conflict=True),
        await check("equal_table_fields", same, 2, row=True),
    ]
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-fields-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()

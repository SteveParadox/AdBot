"""Quick audit of factual comparisons carried under a proposal's optional labels."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from benchmark_stage4_coordination import start  # noqa: E402


def inspect(kind, disputed, corroborated):
    from app.research.contracts import Claim, Mode, Question, Verification, budget_for
    from app.research.evidence import verified_claims
    from app.research.service import Research

    question = Question(question="What is the price of Cedar?", mode=Mode.QUICK)
    service = Research("synthetic", question, Mode.QUICK, "general", budget_for(Mode.QUICK),
                       time.monotonic() + 30, [], None, asyncio.Event(), model=object())
    quotes = {"a": "Cedar costs €50.", "b": "Oak costs €30.",
              "c": "Oak costs €77." if disputed else "Oak costs €30."}
    if corroborated:
        quotes["d"] = "Cedar is priced at €50."
    for key, quote in quotes.items():
        service.sources[key] = {"id": key, "url": f"https://provider{key}.invalid/", "independence_group": key}
        service.evidence[key] = {"id": key, "kind": "quote", "source_id": key, "quote": quote}
    proposed = [Claim(kind="fact", text=quotes["a"], evidence=["a", "d"] if corroborated else ["a"]),
                Claim(kind=kind, text="Cedar costs €20 more than Oak.", evidence=["a", "b"])]
    votes = Verification(checks=[{"claim": i, "status": "supported", "evidence": claim.evidence}
                                 for i, claim in enumerate(proposed)])
    service.claims = verified_claims(proposed, votes, service.evidence, service.sources)
    service.audit_final_claims()
    verdict = service.verify_objective()
    active = any(c["text"] == proposed[1].text for c in service.claims)
    return {"kind": kind, "corroborated": corroborated, "disputed_input": disputed, "comparison_retained": active,
            "conflicts": len(service.evidence_graph["conflicts"]), "outcome": verdict["outcome"],
            "ok": active if not disputed else (not active and not verdict["complete"])}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-label-") as directory:
        engine = start(directory)
        try:
            print(json.dumps([inspect(kind, dispute, corroborated) for kind in ("fact", "inference", "recommendation")
                              for dispute in (False, True) for corroborated in (False, True)], indent=2))
        finally:
            engine.dispose()

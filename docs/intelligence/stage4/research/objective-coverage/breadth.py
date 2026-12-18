"""Open secondary development probes for unparsed objectives in forced Quick mode."""
import asyncio
import hashlib
import json
from pathlib import Path
import runpy
import sys


PANEL = (
    ("Describe the Gannet ferry.", True),
    ("Describe the Seagull shuttle.", False),
    ("Summarize the history of wind energy.", False),
    ("Summarize the Gannet ferry's operations.", True),
    ("Explain why the lighthouse closed.", False),
    ("Is the Seagull shuttle open in winter?", False),
    ("Does the Gannet ferry offer pet transport?", False),
    ("Does the Gannet ferry carry bicycles?", True),
    ("Identify the operator of the Gannet ferry.", False),
    ("Tell me about the Gannet ferry and the Seagull shuttle.", False),
    ("Compare the Gannet ferry and the Seagull shuttle.", False),
    ("What are the ingredients of maple syrup?", False),
    ("Explain the eligibility requirements for a commuter discount.", False),
    ("List 2 facts.", True),
    ("Check whether the greenhouses won awards.", False),
    ("What are the main features of the Gannet ferry?", True),
)


async def run(probe, tree):
    # Reuse the independent panel's isolated configuration and the candidate's
    # synthetic evidence fixture. No expected answer is passed to Research.
    if hashlib.sha256(probe.read_bytes()).hexdigest() != "5d71607519ec79a3cac3cec4844721d985ff30a9de2e758005ea27b4a9de5633":
        raise ValueError("Independent probe changed")
    sys.argv = [str(probe), str(tree)]
    runpy.run_path(str(probe))
    sys.path.insert(0, str(tree / "backend/tests"))
    from test_research_objective import OBSERVED, answer, engine

    rows = []
    for question, expected in PANEL:
        result, saved = await answer(question, [0, 1, 2])
        resumed = engine(question, saved=saved)
        assert resumed.resumed
        restored = await resumed.run()
        rows.append({"objective": question, "expected": expected,
                     "complete": result["quality"] == "complete", "missing": result["verification"]["missing"],
                     "same_on_resume": restored["answer"] == result["answer"]
                     and restored["verification"] == result["verification"] and restored["quality"] == result["quality"]})
    return {"configuration": "Forced Quick mode, three cited facts, simulated proposal and verification",
            "evidence": OBSERVED, "proposed": [0, 1, 2], "rows": rows,
            "correct": sum(r["complete"] == r["expected"] for r in rows),
            "false_complete": sum(r["complete"] and not r["expected"] for r in rows),
            "false_partial": sum(not r["complete"] and r["expected"] for r in rows)}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())), indent=2))

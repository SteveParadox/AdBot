"""Keep a genuine old conflict distinct from an abstention, using archived rows."""

import argparse
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from upgrade import CASES, CHARGED, GOAL, KIND, SOURCE, label, restore  # noqa: E402


def observe(state, batch, step):
    from app.agent.directory import DirectoryCollection, directory_result
    from app.security import Policy

    catalog = DirectoryCollection(KIND, state, objective=GOAL)
    catalog.advance({"url": SOURCE, "directory": batch, "elements": []}, step, Policy(["catalog.example.test"]))
    result = directory_result(state, catalog.blocker())
    conflicts = sorted(r["name"] for r in state["records"].values() if r.get("classification_conflict"))
    return {"conflicts": conflicts, "approved": label(result), "partial": result["partial"],
            "calls": state["classification_calls"], "assessment_policy": state.get("assessment_policy")}


async def run(args):
    sys.path.insert(0, str(args.backend.resolve()))
    os.environ.update(ADBOT_ENVIRONMENT="development", ADBOT_API_KEYS=os.urandom(32).hex(),
                      ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
                      ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled", ADBOT_DATABASE_URL="sqlite+pysqlite:///:memory:",
                      ADBOT_OFFLINE_SEMANTICS="disabled")
    from app.agent.classification import REVIEW_POLICY
    from app.agent.membership import POLICY_VERSION

    saved = json.load(sys.stdin)
    states = saved["states"]
    assert states.keys() == CASES
    prior = saved["runtime"]
    assert prior["review"] == REVIEW_POLICY and prior["policy"] == POLICY_VERSION
    tree = subprocess.check_output(["git", "-C", str(args.backend), "rev-parse", "HEAD:backend"], text=True).strip()
    if args.prepare_conflict:
        assert tree == prior["backend_tree"]
        state = deepcopy(states["12"]["memory"]["directory"])
        before = observe(state, states["11"]["batch"], 2)
        assert before["conflicts"] == ["Pico"] and before["partial"]
        saved.update(conflicted=state, before=before)
        print(json.dumps(saved))
        return

    same_policy = [await restore(key, row, True, True) for key, row in deepcopy(states).items()]
    prior_conflict = observe(saved["conflicted"], states["12"]["batch"], 3)
    changed = observe(states["12"]["memory"]["directory"], states["11"]["batch"], 2)
    expected = {"conflicts": ["Pico"], "approved": ["Vale"], "partial": True,
                "calls": CHARGED, "assessment_policy": REVIEW_POLICY}
    print(json.dumps({"prior": prior, "new_backend_tree": tree, "prior_conflict": saved["before"],
                      "old_conflict_restored": prior_conflict, "change_after_upgrade": changed,
                      "same_policy_replay": same_policy}, indent=2))
    assert prior_conflict == changed == expected
    assert all(all(row["checks"].values()) for row in same_policy)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", type=Path)
    parser.add_argument("--prepare-conflict", action="store_true")
    asyncio.run(run(parser.parse_args()))

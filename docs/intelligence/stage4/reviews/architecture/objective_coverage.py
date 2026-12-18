"""Exercise Research.run after in-memory document capture with a simulated verifier."""

import asyncio
import hashlib
import json
import os
import secrets
from pathlib import Path
import subprocess
import sys
import time

for key in list(os.environ):
    if key.startswith("ADBOT_"):
        del os.environ[key]
os.environ.update(ADBOT_API_KEYS=secrets.token_hex(28), ADBOT_DATABASE_URL="sqlite://", ADBOT_AI_PROVIDER="disabled", ADBOT_MEMORY_ENABLED="false")
repo = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(repo / "backend"))
from app.research.service import Research
from app.research.contracts import Mode, Question, budget_for, route
from app.research.retrieval import Document
from app.research.search import Hit

S = [
    "The Cedar observatory is powered by solar panels.",
    "The Cedar observatory has a bronze sundial.",
    "The Cedar observatory is open on Saturdays.",
    "Aster telescope weighs 15 kg before assembly.",
]
CASES = [
    ("two_supported", "List 2 distinct facts about the Cedar observatory.", [0, 1], True),
    ("three_supported", "List 3 distinct facts about the Cedar observatory.", [0, 1, 2], True),
    ("wrong_count", "List 4 distinct facts about the Cedar observatory.", [0, 1], False),
    ("spelled_count", "Give me five facts about the Cedar observatory.", [0, 1], False),
    ("duplicate", "List 3 distinct facts about the Cedar observatory.", [0, 1, 0], False),
    ("wrong_topic", "List 2 facts about solar panels at the Cedar observatory.", [1, 2], False),
    ("wrong_entity", "List 2 facts about the Cedar observatory.", [1, 3], False),
    ("missing_scope", "What powers the Cedar observatory and what are its opening days?", [0, 1], False),
    ("joint_scope", "What powers the Cedar observatory and what are its opening days?", [0, 2], True),
    ("at_least", "List at least 2 distinct facts about the Cedar observatory.", [0, 1, 2], True),
    ("above_exact", "List exactly 2 distinct facts about the Cedar observatory.", [0, 1, 2], False),
    ("date_mismatch", "Give two facts about the Cedar observatory in 1997.", [0, 1], False),
    ("time_unspecified", "When does the Cedar observatory open?", [0,1], False),
    ("subject_swap", "List 2 facts about Aster telescope.", [0, 1], False),
    ("missing_item", "List 2 facts about the Cedar observatory and one fact about the Aster telescope.", [0,1], False),
    ("all_items", "List 2 facts about the Cedar observatory and one fact about the Aster telescope.", [0,1,3], True),
    ("topic_and_extra", "Give 2 facts about the Cedar observatory. Include a description of its power supply.", [0,1], True),
    ("two_at_most", "List at most 2 facts about the Cedar observatory.", [0,1,2], False),
    ("empty", "List 2 facts about the Cedar observatory.", [], False),
]

async def record(case, query, active, expected):
    sent = []
    async def emit(*args, **kwargs):
        return
    gate = asyncio.Event()
    gate.set()
    q = Question(question=query)
    intent, mode = route(q, [])
    if mode != Mode.QUICK:
        return {"id": case, "mode": mode, "unsupported": True}
    checkpoints = []
    async def save(state):
        checkpoints.append(state)
    def session(saved=None):
        return Research("synth", q, mode, intent, budget_for(mode), time.monotonic() + 25,
                        [], emit, gate, model=object(), checkpoint=save, saved=saved)
    engine = session()
    engine.search_done = True
    # Start at the same hand-off as collected documents. No network is used.
    for i, text in enumerate(S):
        texts = [text]
        url = "https://" + ("north.example.org", "south.example.net", "east.example.com", "west.example.edu")[i] + "/review"
        domain = url.split("/")[2]
        digest = hashlib.sha256(" ".join(texts).encode()).hexdigest()
        title = "Cedar Observatory" if i != 3 else "Aster Telescope"
        doc = Document(url, url, title, None, None, 1735689611.0,
                       digest, list(texts), [], {}, None, None, {})
        hit = Hit(title, url, url, "", "synthetic", domain, None, 1735689611.0, i, "text/html", {},
                  "Cedar observatory Aster telescope")
        engine.collect_source(hit, doc)
    assert len(engine.evidence) == 4
    refs = {row["quote"]: key for key, row in engine.evidence.items()}
    async def ask(kind, instruction, schema, data, **kw):
        sent.append(kind)
        if kind == "research_synthesis":
            assert set(refs.values()) <= {row["id"] for row in data["evidence"]}
            return schema(claims=[{"kind":"fact", "text":S[n], "evidence":[refs[S[n]]]} for n in active])
        if kind == "research_verify":
            return schema(checks=[{"claim": n, "status":"supported", "evidence": row["evidence"]}
                                  for n, row in enumerate(data["candidates"])])
        raise AssertionError(kind)
    engine.ask = ask
    result = await engine.run()
    saved = checkpoints[-1]
    assert saved["synthesis_done"]
    recovered = session(saved)
    assert recovered.resumed and recovered.search_done and recovered.synthesis_done
    replayed = await recovered.run()
    actual = result["quality"] == "complete"
    return {"id":case, "objective": query, "mode": mode,
            "expected_complete": expected, "actual_complete": actual,
            "quality":result["quality"], "verification": result.get("verification"), "pass":expected == actual,
            "proposed_texts":[S[n] for n in active], "returned_texts":[r["text"] for r in result["claims"]],
            "notes":result["notes"],"replayed_quality":replayed["quality"], "replayed_answer_unchanged":replayed["answer"]==result["answer"], "simulated_calls":sent, "citation_coverage":result["metrics"]["citation_coverage"]}

async def main():
    rows=[await record(*case) for case in CASES]
    return {"revision":subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip(),
            "python":sys.version.split()[0], "environment":"in-memory synthetic source documents and optimistic simulated model",
            "browser_actions":0, "provider_calls":0, "rows":rows}
if __name__ == "__main__":
    print(json.dumps(asyncio.run(main()), indent=2))


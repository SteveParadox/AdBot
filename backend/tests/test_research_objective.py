"""Objective adjudication for fresh and resumed synthesis without network calls."""

import asyncio
from copy import deepcopy
import hashlib
import time

import pytest

from app.research.contracts import Mode, Question, budget_for
from app.research.checkpoint import freeze, policy_stamp
from app.research.evidence import quote_record, source_id
from app.research.service import Research


OBSERVED = (
    "The Gannet ferry carries bicycles.",
    "The Gannet ferry runs on Sundays.",
    "The Gannet ferry uses battery power.",
    "The Seagull shuttle operates in winter.",
)


def engine(question, *, mode=Mode.QUICK, saved=None, checkpoint=None, context=None):
    gate = asyncio.Event()
    gate.set()

    async def emit(*args, **kwargs):
        pass

    return Research("reader", Question(question=question, mode=mode), mode, "general", budget_for(mode),
                    time.monotonic() + 45, [], emit, gate, model=object(), saved=saved,
                    checkpoint=checkpoint, context=context)


def add_source(reader, index, quote):
    host = f"publisher{index}.org"
    url = f"https://{host}/bulletin"
    source = {"id": source_id(url), "url": url, "domain": host, "title": "Dispatches",
              "independence_group": host, "retrieved_at": 1_735_689_611., "published_at": None,
              "metadata": {}, "query": "transport", "content_hash": hashlib.sha256(quote.encode()).hexdigest()}
    reader.sources[source["id"]] = source
    record = quote_record(source, quote, "block:1")
    reader.evidence[record["id"]] = record
    return record["id"]


async def answer(question, selected, *, inference=None, passages=OBSERVED):
    saved = []

    async def checkpoint(snapshot):
        saved.append(snapshot)

    reader = engine(question, checkpoint=checkpoint)
    reader.search_done = True
    refs = [add_source(reader, n, text) for n, text in enumerate(passages)]
    calls = []

    async def propose(kind, prompt, schema, payload):
        calls.append(kind)
        if kind == "research_synthesis":
            assert set(refs) <= {item["id"] for item in payload["evidence"]}
            return schema(claims=[{"kind": "inference" if i == inference else "fact",
                                   "text": passages[i], "evidence": [refs[i]]} for i in selected])
        assert kind == "research_verify"
        return schema(checks=[{"claim": i, "status": "supported", "evidence": item["evidence"]}
                              for i, item in enumerate(payload["candidates"])])

    reader.ask = propose
    result = await reader.run()
    assert calls == ["research_synthesis", "research_verify"]
    assert saved[-1]["synthesis_done"]
    return result, saved[-1]


@pytest.mark.parametrize("question,rows,expected", [
    ("Give two facts about the Gannet ferry.", [0, 1], True),
    ("Give exactly two facts about the Gannet ferry.", [0, 1, 2], False),
    ("Give at most 2 facts about the Gannet ferry.", [0, 1, 2], False),
    ("Give at least two facts about the Gannet ferry.", [0, 1, 2], True),
    ("Give four facts about the Gannet ferry.", [0, 1, 2], False),
    ("List 3 distinct facts about the Gannet ferry.", [0, 1, 0], False),
    ("List 3 facts about the Gannet ferry.", [0, 1, 3], False),
    ("List 2 facts about the Gannet ferry and one fact about the Seagull shuttle.", [0, 1, 3], True),
    ("List 2 facts about the Gannet ferry and one fact about the Seagull shuttle.", [0, 1, 2], False),
    ("When does the Gannet ferry run?", [0, 2], False),
    ("When does the Gannet ferry run?", [1, 2], True),
    ("Give two facts about the Gannet ferry with three independent sources.", [0, 1], False),
])
async def test_completion_rechecks_exact_same_objective_after_recovery(question, rows, expected):
    result, snapshot = await answer(question, rows)
    resumed = engine(question, saved=snapshot)
    assert resumed.resumed and resumed.synthesis_done
    restored = await resumed.run()
    assert restored["answer"] == result["answer"]
    for output in (result, restored):
        assert (output["quality"] == "complete") is expected
        assert output["verification"]["complete"] is expected
        assert (output["verification"]["outcome"] == "verified_complete") is expected
        assert output["metrics"]["model_calls"] == 0
        if not expected:
            assert output["notes"]
            assert output["verification"]["missing"]


async def test_inferences_cannot_supply_a_missing_fact_or_an_independent_source():
    result, _ = await answer("Give three facts about the Gannet ferry.", [0, 1, 2], inference=2)
    assert result["quality"] == "partial"
    assert result["verification"]["outcome"] == "verified_partial"
    assert result["verification"]["fact_requirements"][0]["verified"] == 2
    assert len(result["claims"]) == 3  # Keep the clearly labelled inference as context.


async def test_conflicting_excerpts_remain_visible_without_counting_as_verified_facts():
    passages = ("The Gannet ferry costs €8.", OBSERVED[0], OBSERVED[1], "The Gannet ferry costs €9.")
    result, _ = await answer("List 3 facts about the Gannet ferry.", [0, 1, 2], passages=passages)
    assert result["quality"] == "partial"
    assert result["verification"]["outcome"] == "unresolved"
    assert result["verification"]["fact_requirements"][0]["verified"] == 2
    assert sum(item["kind"] == "excerpt" for item in result["claims"]) == 2


@pytest.mark.parametrize("change", ["claim", "quality", "synthesis_done"])
async def test_altered_synthesis_checkpoint_cannot_reuse_the_verifier_decision(change):
    question = "List 2 facts about the Gannet ferry."
    result, saved = await answer(question, [0, 1])
    assert result["quality"] == "complete"
    damaged = deepcopy(saved)
    if change == "claim":
        # This observation is authentic, but was not in the accepted claim set.
        candidate = next(row for row in saved["evidence"].values() if row["quote"] == OBSERVED[2])
        damaged["claims"][1].update(text=candidate["quote"], evidence=[candidate["id"]])
    elif change == "quality":
        damaged["quality"] = "other"
    else:
        damaged["synthesis_done"] = False
    restored = engine(question, saved=damaged)
    assert not restored.resumed and not restored.claims and restored.result_quality == "partial"


@pytest.mark.parametrize("version", [2, 3])
async def test_legacy_complete_label_still_requires_current_objective_coverage(version):
    question = "List four distinct facts about the Gannet ferry."
    _, saved = await answer(question, [0, 1, 2])
    saved.update(version=version, policy=policy_stamp(version), quality="complete")
    saved.pop("synthesis_digest")
    if version == 2:
        saved.pop("scope")
    reader = engine(question, saved=saved)
    assert reader.resumed
    result = await reader.run()
    assert len(result["claims"]) == 3
    assert result["verification"]["outcome"] == "verified_partial"
    assert result["verification"]["missing"] == ["fact_count"]
    assert result["verification"]["fact_requirements"] == [
        {"minimum": 4, "maximum": None, "verified": 3, "gap": "fact_count"}]


@pytest.mark.parametrize("change", ["url", "date", "counterevidence", "context"])
async def test_cannot_reassign_observed_evidence_or_drop_a_dispute_on_resume(change):
    question = "List two facts about the Gannet ferry."
    passages = ("The Gannet ferry costs €8.", OBSERVED[1], "The Gannet ferry costs €9.")
    result, saved = await answer(question, [0, 1], passages=passages)
    assert result["verification"]["outcome"] == "unresolved"
    context = engine(question).context
    record = saved["evidence"][saved["claims"][0]["evidence"][0]]
    source = saved["sources"][record["source_id"]]
    if change == "url":
        source["url"] = record["source_url"] = source["url"] + "/different"
    elif change == "date":
        source["published_at"] = record["published_at"] = "2024-10-01"
    elif change == "counterevidence":
        other = next(key for key, row in saved["evidence"].items() if row["quote"] == passages[-1])
        saved["evidence"].pop(other)
    else:
        context["constraints"] = "Only use observations from the prior quarter."
    recovered = engine(question, saved=saved, context=context)
    assert not recovered.resumed and not recovered.evidence and not recovered.claims


async def test_repeat_recovery_does_not_modify_captured_claims_or_accumulate_notes():
    question = "Give three facts about the Gannet ferry."
    original = engine(question)
    original.search_done = original.synthesis_done = True
    for index, quote in enumerate(OBSERVED[:2]):
        key = add_source(original, index, quote)
        original.claims.append({"text": quote, "kind": "fact", "evidence": [key]})
    saved = freeze(original)
    before = deepcopy(saved)
    for _ in range(2):
        recovered = engine(question, saved=saved)
        assert recovered.resumed
        result = await recovered.run()
        assert result["verification"]["missing"] == ["fact_count"]
        assert saved == before


async def test_answer_after_pause_uses_only_still_valid_citations():
    question = "List two facts about the Gannet ferry."
    _, saved = await answer(question, [0, 1])
    reader = engine(question, saved=saved)

    async def emit(stage, *args, **kwargs):
        if stage == "answering":
            reference = reader.claims[1]["evidence"][0]
            reader.evidence[reference]["quote"] = "The old publication was withdrawn."

    reader.emit = emit
    result = await reader.run()
    assert result["quality"] == "partial"
    assert result["verification"]["fact_requirements"][0]["verified"] == 1
    assert result["metrics"]["invalid_citation_claims"] == 1
    assert OBSERVED[0] in result["answer"]
    assert OBSERVED[1] not in result["answer"]
    assert "withdrawn" not in result["answer"]

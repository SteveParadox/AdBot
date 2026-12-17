"""Observed table pages, quota, interruption and completeness without HTTP."""

import asyncio
from copy import deepcopy
from functools import lru_cache
import time

import pytest

from app.config import settings
from app.research.contracts import Mode, Question, budget_for
from app.research.navigation import table_continuation
from app.research.retrieval import Response, extract
from app.research.search import Hit
from app.research.service import Research
from app.research.tables import coverage


BASE = "https://example.org/archive"
OBJECTIVE = "Verify tide measurements in every row"
AREAS = ["North", "South", "West", "East"]


class Pool:
    names = ["fixture"]

    def __init__(self):
        self.calls = 0

    async def search(self, *args, **kwargs):
        self.calls += 1
        return [Hit("Tide measurements", BASE, BASE, "", "fixture", "example.org", None,
                    time.time(), 1, "web", {}, OBJECTIVE)]


@lru_cache
def page(url, number, links):
    html = (
        "<main><table><tr><th>District</th><th>Tide measurements</th></tr>"
        f"<tr><td>{AREAS[number - 1]}</td><td>{number + 50}</td></tr></table>{links}</main>"
    )
    return extract(Response(url, html.encode(), "text/html", "utf-8", {}), False)


class Documents:
    def __init__(self, last=4):
        self.last = last
        self.visited = []

    async def retrieve(self, hit, *args):
        self.visited.append(hit.url)
        n = int(hit.url[-1]) if hit.url != BASE else 1
        links = f'<a href="?page={n + 1}" rel="next">Next page</a>' if n < self.last else ""
        return deepcopy(page(hit.url, n, links))


def worker(pages=7, **kwargs):
    gate = asyncio.Event()
    gate.set()

    async def emit(*args, **kwargs):
        pass

    mode = Mode.TECHNICAL
    budget = budget_for(mode).model_copy(update={"pages": pages, "rounds": 1})
    return Research("test", Question(question=OBJECTIVE, mode=mode), mode, "technical",
                    budget, time.monotonic() + 60, [], emit, gate, model=object(), **kwargs)


@pytest.mark.parametrize("budget,enabled,expected", [(1, True, 1), (2, True, 2), (3, True, 3),
                                                    (7, True, 3), (7, False, 1)])
async def test_adjacent_pages_use_existing_allowance_and_preserve_pending_gap(monkeypatch, budget, enabled, expected):
    monkeypatch.setattr(settings(), "research_browser_enabled", enabled)
    charged = []

    async def charge(**delta):
        charged.append(delta["pages_attempted"])

    engine = worker(budget, charge=charge)
    docs = Documents()
    await engine.search_round(Pool(), docs, [OBJECTIVE], True)
    assert docs.visited == [BASE, BASE + "?page=2", BASE + "?page=3"][:expected]
    assert engine.page_count == len(engine.evidence) == sum(charged) == expected
    assert engine.metrics["observed_link_attempts"] == expected - 1
    for n, entry in enumerate(engine.sources.values()):
        if n:
            assert entry["metadata"]["discovered_from"] == docs.visited[n - 1]
    engine.claims = [{"kind": "fact", "text": f"{AREAS[n]} tide measurements were {n + 51}.", "evidence": [key]}
                     for n, key in enumerate(engine.evidence)]
    engine.audit_final_claims()
    assert engine.evidence_graph["table_coverage"] == {
        "observed_rows": expected, "cited_rows": expected, "pending_pages": 1, "complete": False,
    }
    assert engine.result_quality == "partial" and any("table pages" in note for note in engine.notes)


async def test_exhaustive_table_gap_distinguishes_read_rows_and_cited_rows(monkeypatch):
    monkeypatch.setattr(settings(), "research_browser_enabled", True)
    engine = worker()
    await engine.search_round(Pool(), Documents(last=2), [OBJECTIVE], True)
    observed = list(engine.evidence)
    assert len(observed) == 2
    assert coverage(OBJECTIVE, engine.sources, engine.evidence, observed)["complete"]
    assert not coverage(OBJECTIVE, engine.sources, engine.evidence, observed[:1])["complete"]
    assert not coverage(OBJECTIVE, engine.sources, engine.evidence, [observed[0]] * 2)["complete"]
    assert coverage("Verify tide measurements", engine.sources, engine.evidence, []) is None
    next(iter(engine.sources.values()))["metadata"]["extraction_truncated"] = True
    assert not coverage(OBJECTIVE, engine.sources, engine.evidence, observed)["complete"]


@pytest.mark.parametrize("checkpoint_after", [1, 2])
async def test_checkpoint_resumes_observed_table_page_without_restarting_search(monkeypatch, checkpoint_after):
    monkeypatch.setattr(settings(), "research_browser_enabled", True)
    states = []

    async def checkpoint(state):
        states.append(state)
        if len(state["sources"]) == checkpoint_after:
            raise InterruptedError

    docs, pool = Documents(), Pool()
    before = worker(checkpoint=checkpoint)
    with pytest.raises(InterruptedError):
        await before.search_round(pool, docs, [OBJECTIVE], True)
    saved = states[-1]
    assert saved["pending_ranked"][0]["url"] == BASE + f"?page={checkpoint_after + 1}"
    usage = {"pages_attempted": before.page_count}
    changed = deepcopy(saved)
    changed["pending_ranked"][0].update(url=BASE + "?page=9", canonical_url=BASE + "?page=9")
    broken = worker(saved=changed, usage=usage)
    assert not broken.resumed and broken.page_count == checkpoint_after
    after = worker(saved=saved, usage=usage)
    assert after.resumed
    await after.search_round(pool, docs, [OBJECTIVE], True)
    assert pool.calls == 1 and docs.visited == [BASE, BASE + "?page=2", BASE + "?page=3"]
    assert after.page_count == len(after.evidence) == 3
    assert after.metrics["observed_link_attempts"] == 2


@pytest.mark.parametrize("links", [
    "", '<a rel="next" href="?page=4">Next</a>', '<a href="?page=2">Previous</a>',
    '<a href="https://other.example.org/archive?page=2">Next</a>',
    '<a rel="next" href="?p=2">Next</a><a rel="next" href="?page=2">Next</a>',
    '<a href="?page=2" rel="next nofollow">Next</a>', '<a href="/delete?page=2">Next</a>',
])
def test_reject_unobserved_ambiguous_unsafe_or_skipped_pages(links):
    assert not table_continuation(page(BASE, 1, links), OBJECTIVE)


def test_does_not_paginate_unrelated_tables_or_change_parameters():
    assert not table_continuation(page(BASE, 1, '<a rel="next" href="?page=2">Next</a>'), "Historic woodlands")
    assert not table_continuation(page(BASE + "?p=2", 2, '<a href="?page=3">Next</a>'), OBJECTIVE)

"""Recover role training annotations and validate disjoint inputs on public data only."""

from pathlib import Path
import sys

import pytest

from scripts.adbot_gym4.adaptive.trial import HERE
from scripts.adbot_gym4.frozen import digest


@pytest.fixture
def fitted(monkeypatch):
    monkeypatch.syspath_prepend(str(HERE.parents[2] / "backend"))
    from scripts.adbot_gym4.adaptive import fit_syntax

    return fit_syntax


def test_alignment_rejects_unanchored_or_invalid_labels(fitted):
    for malformed in (
        "Missing target",
        "[S:unsupported]",
        "[T:two] [T:targets]",
        "[T: a]",
    ):
        with pytest.raises(ValueError):
            fitted.unmark(malformed)
    request, spans = fitted.unmark("Find [Q:all] [T:stone]s.")
    with pytest.raises(ValueError):
        fitted.sequence(request, spans)


def test_assets_are_reproducible_and_queries_distinct(fitted):
    syntax = fitted.syntax
    model = syntax.parameters()
    root = HERE / "syntax"

    def queries(part):
        path = root / part / "requests.txt"
        if part == "train":
            assert model["source"] == [digest(path.read_bytes())]
        else:
            assert (
                digest(path.read_bytes())
                == "89166f42a46bbbc14ad0a77035b536fd018dad3b516243b20c5097f6ec607333"
            )
        return {
            " ".join(text.casefold().split()) for text, _ in fitted.parse_lines(path)
        }

    train, test = queries("train"), queries("validation")
    assert len(train) == model["n"]
    assert len(test) == 200
    assert not train & test
    assert not (
        {
            q.casefold().strip()
            for q in (x["objective"] for x in fitted.prepare("language")[0][0])
        }
        & train
    )
    assert Path(sys.modules["app.agent.adaptive.syntax"].__file__).samefile(
        HERE.parents[2] / "backend/app/agent/adaptive/syntax.py"
    )

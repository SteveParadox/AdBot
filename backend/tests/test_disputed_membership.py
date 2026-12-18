"""Counterevidence must remain binding when a second signal favors relevance."""
import itertools

import pytest

from app.agent import membership
from app.agent.offline_nli import COUNTER, RERANKER
from app.agent.qualifiers import qualified_text


class Model:
    usage = {"unavailable": 0}

    def __init__(self, activity=.05, contradiction=.1, focus=.05):
        self.activity = activity
        self.calls = []
        neutral = 1. - contradiction
        self.relations = iter([(contradiction, neutral * .1, neutral * .9)] * 2 + [(.05, focus, .95 - focus)] * 2)

    def score(self, left, right, asset=None):
        self.calls.append(asset)
        if asset == COUNTER:
            return next(self.relations)
        return 2. if asset == RERANKER else self.activity


def decision(text, model=None, *, subject="electric motor repairs", name="North Works", **options):
    row = {"id": "item", "name": name, "subject": subject, "objective": f"Find {subject}.",
           "description": text, **options}
    answer, = membership.evaluate([row], model=model, use_installed=False)
    if model is not None:
        assert len(model.calls) <= 8
    return answer


@pytest.mark.parametrize(("name", "subject", "base", "comment"), [
    ("North Works", "electric motor repairs", "We sell copper.",
     "A regional committee honoured North Works at the annual festival."),
    ("Green Bay", "evening drawing lessons", "We sell paper.",
     "Residents spoke about Green Bay at a local meeting last week."),
    ("Lake Road", "rental apartments", "We sell paint.",
     "The civic society voted for Lake Road during the last summer parade."),
])
@pytest.mark.parametrize("prepend", [False, True])
def test_unrelated_mentions_cannot_supply_a_rerankers_support(name, subject, base, comment, prepend):
    longer = f"{comment} {base}" if prepend else f"{base} {comment}"
    for args in itertools.product((.05, .1, .2, .4), (.05, .1, .35, .8, .9), (.05, .1, .35, .8)):
        probe = Model(*args)
        prior = decision(base, Model(*args), name=name, subject=subject)
        result = decision(longer, probe, name=name, subject=subject)
        if prior["prediction"] != "match":
            assert result["prediction"] != "match", (args, result["method"])


@pytest.mark.parametrize("objection", [
    "The two accounts have yet to be reconciled.",
    "The supplier has not reconciled these statements.",
    "Neither office has resolved the discrepancy.",
    "The current descriptions contradict each other.",
    "The statements remain inconsistent.",
    "These descriptions are still in conflict.",
    "We have yet to reconcile our claims.",
    "The discrepancy remains unresolved.",
])
def test_direct_or_model_decisions_cannot_settle_an_explicit_open_conflict(objection):
    text = "We offer electric motor repairs. " + objection
    assert qualified_text(text, "electric motor repairs") is None
    assert decision(text, Model(1.))["prediction"] == "unknown"
    literal = decision(text, label="electric motor repairs", operation="exact_label",
                       requested_label="electric motor repairs")
    assert literal["prediction"] == "match"


@pytest.mark.parametrize("statement", [
    "The current descriptions do not contradict each other.",
    "We have resolved the discrepancy.",
    "We reconcile the accounts every Friday.",
    "The committee has yet to reconcile travel payments.",
    "No discrepancy remains unresolved.",
    "The current statements about staffing remain inconsistent.",
    "Both editions are now consistent.",
])
def test_resolved_or_unrelated_sources_do_not_create_spurious_disputes(statement):
    text = "We offer electric motor repairs. " + statement
    assert qualified_text(text, "electric motor repairs") == text

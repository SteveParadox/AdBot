"""Supplemental decision checks, deliberately separate from the installed-model replay."""
import argparse
from collections import Counter
import itertools
import json
import os
from pathlib import Path
import sys

REQUEST = "Find electric motor repairs."
CLAIM = "We offer electric motor repairs."
DISPUTED = (
    "The two descriptions contradict each other.",
    "The current descriptions contradict each other.",
    "The current descriptions contradict each other regarding whether we offer electric motor repairs.",
    "The two descriptions contradict each other about whether the service is actually provided.",
    "The current accounts disagree on whether we offer the advertised service.",
    "Our two reports remain in conflict over the availability of this very service.",
    "The two statements are inconsistent on whether we supply the service.",
    "The two descriptions of the availability of this service contradict each other.",
    "No one has resolved the discrepancy about this very offer.",
    "The two statements contradict each other about whether we offer repairs.",
)
SUPPORTED = (
    "",
    "The statements remain inconsistent regarding parking.",
    "The current statements about staffing remain inconsistent.",
    "The current descriptions do not contradict each other.",
    "We reconcile the accounts every Friday.",
    "We have resolved the discrepancy.",
)
VOTE = "Several members of the community voted for Two Arches last autumn."
ASIDES = {
    "single_vote": VOTE,
    "second_vote": VOTE + " A local jury voted for Two Arches this spring.",
    "ballot_format": VOTE + " The ballot was on a sheet of white paper.",
    "award": "A panel of local judges gave Two Arches an award last year.",
    "implicit_subject": "Residents voted for the business in the summer poll.",
    "list": "Readers listed Two Arches as a favourite local business.",
    "medal": "The local board gave a medal to Two Arches in March.",
    "hours": "Our shop opens daily including every Sunday during the school holidays.",
    "directory": "The directory is maintained by a volunteer who updates the profiles each summer.",
}
GRID = tuple(itertools.product((.05, .1, .2, .4), (.05, .1, .35, .8, .9), (.05, .1, .35, .8), (2.,)))


def run(backend):
    os.environ.update({
        "ADBOT_AI_PROVIDER": "disabled", "ADBOT_AI_FALLBACK_PROVIDER": "disabled",
        "ADBOT_MEMORY_EMBEDDING_PROVIDER": "disabled", "ADBOT_OFFLINE_SEMANTICS": "disabled",
    })
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership
    from app.agent.offline_nli import COUNTER, RERANKER

    if Path(membership.__file__).resolve().parents[2] != backend.resolve():
        raise ValueError("incorrect backend")

    direct = []
    for expected, sentences in (("unknown", DISPUTED), ("match", SUPPORTED)):
        for sentence in sentences:
            item = {"id": "inspection", "objective": REQUEST, "subject": "electric motor repairs",
                    "name": "Two Arches", "description": (CLAIM + " " + sentence).strip()}
            literal = dict(item, id="literal", operation="exact_tag", tags=[item["subject"]],
                           requested_label=item["subject"], objective="Select an exact tag.")
            response, tag = membership.evaluate([item, literal], use_installed=False)
            direct.append({"description": item["description"], "expected": expected, "actual": response, "literal": tag})

    class Profile:
        def __init__(self, params):
            self.strength, against, focus, self.rank = params
            self.calls = 0
            self.usage = {"unavailable": 0}
            self.relationship = iter(
                [(against, (1. - against) * .1, (1. - against) * .9)] * 2 + [(.05, focus, .95 - focus)] * 2)

        def score(self, left, right, asset=None):
            self.calls += 1
            if asset == COUNTER:
                return next(self.relationship)
            if asset == RERANKER:
                return self.rank
            return self.strength

    def contrast(description):
        item = {"id": "item", "objective": "Find needlework classes.", "subject": "needlework classes",
                "name": "Two Arches", "description": description}
        records = []
        for params in GRID:
            model = Profile(params)
            result, = membership.evaluate([item], model=model, use_installed=False)
            if model.calls > 8:
                raise ValueError("pair budget exceeded")
            records.append([result["prediction"], result["method"], model.calls])
        return {"description": description, "answers": records, "positive": sum(r[0] == "match" for r in records),
                "positive_methods": Counter(r[1] for r in records if r[0] == "match")}

    base = "We sell thread."
    padding = {key: {"after": contrast(base + " " + text), "before": contrast(text + " " + base)}
               for key, text in ASIDES.items()}
    return {
        "policy": membership.POLICY_VERSION, "deterministic_only": direct,
        "simulated": {"parameters": GRID, "unmodified": contrast(base), "asides": padding},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", type=Path)
    print(json.dumps(run(parser.parse_args().backend), separators=(",", ":"), allow_nan=False))

"""Post-hoc deterministic sensitivity check, separate from the frozen application trial."""
import argparse
import itertools
import json
import os
from pathlib import Path
import sys

BASE = "We sell thread."
VOTE = "Several members of the community voted for Two Arches last autumn."
TITLE = "Two Arches"
TOPIC = "needlework classes"


def observe(backend):
    os.environ.update({
        "ADBOT_AI_PROVIDER": "disabled", "ADBOT_AI_FALLBACK_PROVIDER": "disabled",
        "ADBOT_MEMORY_EMBEDDING_PROVIDER": "disabled", "ADBOT_OFFLINE_SEMANTICS": "disabled",
    })
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership
    from app.agent.offline_nli import COUNTER, RERANKER

    if Path(membership.__file__).resolve().parents[2] != backend.resolve():
        raise ValueError("unexpected implementation")

    class Fixed:
        def __init__(self, strength, contradiction, topic, rank):
            self.strength = strength
            self.rank = rank
            neutral = 1.0 - contradiction
            self.relations = iter([(contradiction, neutral * .1, neutral * .9)] * 2 + [(.05, topic, .95 - topic)] * 2)
            self.calls = []
            self.usage = {"unavailable": 0}

        def score(self, left, right, asset=None):
            if asset == COUNTER:
                self.calls.append("relation")
                return next(self.relations)
            if asset == RERANKER:
                self.calls.append("topic")
                return self.rank
            self.calls.append("membership")
            return self.strength

    def classify(text, args):
        record = dict(id="item", name=TITLE, subject=TOPIC, objective=f"Find {TOPIC}.", description=text)
        stub = Fixed(*args)
        answer, = membership.evaluate([record], model=stub, use_installed=False)
        if len(stub.calls) > 8:
            raise ValueError("pair budget exceeded")
        return {"calls": stub.calls, **answer}

    def contrast(args):
        return {
            "args": list(args),
            "unmodified": classify(BASE, args), "padded": classify(BASE + " " + VOTE, args),
            "inverted": classify(VOTE + " " + BASE, args),
        }

    specimen = (.05, .1, .05, 2.)
    return {
        "setting": "simulated", "policy": membership.POLICY_VERSION,
        "fields": ["membership", "role_reverse_contradiction", "suffix_focus_entailment", "topic_logit"],
        "representative": contrast(specimen),
        "low_topic": contrast((*specimen[:3], -8.)),
        "sensitivity": [
            contrast(args) for args in itertools.product((.05, .1, .2, .4), (.05, .1, .35, .8, .9), (.05, .1, .35, .8), (2.,))
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", type=Path)
    print(json.dumps(observe(parser.parse_args().backend), separators=(",", ":"), allow_nan=False))

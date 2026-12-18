"""Small, reproducible lexical constraint check, independent of any model.

Words in a gloss are only leads. Require both a participant and a corresponding
predicate in the same observation, along with the other requested function.
No entry is allowed to classify a record or supply evidence by itself.
"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

_DIGEST = "36b7d7499823a59dc5ff63722a107515f5a58ab84b665d619a8ae7ce4dd2159f"
_SIZE = 71812


@lru_cache(maxsize=1)
def _index():
    try:
        with Path(__file__).with_name("actions-v1.json").open("rb") as source:
            blob = source.read(_SIZE + 1)
    except OSError:
        return {}, {}
    if len(blob) != _SIZE or hashlib.sha256(blob).hexdigest() != _DIGEST:
        return {}, {}
    data = json.loads(blob)
    return data["actions"], data["families"]


def related_activity(modifier, text):
    """Corroborate a missing nominal form after independent membership review."""
    if len(text) > 480 or re.search(r"[?!;]|\.\s|\b(?:instead|unless|or|maybe|might|could)\b", text, re.I):
        return False
    terms = re.findall(r"[^\W_]+", text.casefold())
    context = set(modifier[:-1])
    if not context <= set(terms):
        return False
    actions, families = _index()
    # Require one coordination under the same participant. A list of
    # occupations or two sentences about different activities will fail.
    if terms.count("and") != 1:
        return False
    joint = terms.index("and")
    for verb in actions.get(modifier[-1], ()):
        predicates, participants = families[verb]
        actors = {i for i, word in enumerate(terms[:joint]) if word.removesuffix("s") in participants}
        if not actors:
            continue
        for i, word in enumerate(terms):
            if word not in predicates or i == 0 or i + 1 >= len(terms):
                continue
            if not (i == joint + 1 or i < joint - 1 and (terms[i-1] in {"to", "can"} or i-1 in actors)):
                continue
            # A noun phrase followed by its own predicate is not the
            # activity of the preceding actor.
            if {"are", "is", "be", "was", "were", "have", "has", "had", "will"} & set(terms[i+1:]):
                continue
            if any(0 < i - actor <= 12 for actor in actors):
                return True
    return False

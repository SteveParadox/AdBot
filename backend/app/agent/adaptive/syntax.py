"""Role proposals from a linear-chain conditional random field.

No surface feature for a content word. A proposal can identify a disputed
span for clarification. It cannot establish a condition, fact or permission.
"""

from __future__ import annotations

from functools import lru_cache

from .language import (
    AUXILIARY,
    CONDITIONAL,
    DETERMINER,
    LOCATION,
    LOGICAL,
    NEGATIVE,
    RELATIVE,
    TIME,
    UNIVERSAL,
    negative_word,
    soft,
    tags,
    tokenize,
)
from .quantities import cardinal

ROLES = {"T": "target", "R": "property", "Q": "quantity", "F": "field", "P": "preference"}
_MARK = {",": "comma", ".": "period", ":": "colon", ";": "semi", "?": "question", "!": "bang", "\n": "line"}
_PARTICLES = (
    RELATIVE
    | AUXILIARY
    | UNIVERSAL
    | LOGICAL
    | NEGATIVE
    | CONDITIONAL
    | DETERMINER
    | {
        "please",
        "i",
        "we",
        "me",
        "us",
        "my",
        "our",
        "your",
        "you",
        "it",
        "they",
        "there",
        "them",
        "what",
        "how",
        "from",
        "to",
        "as",
        "by",
        "only",
        "or",
        "for",
        "both",
        "either",
        "whether",
        "a",
        "an",
        "all",
        "some",
        "of",
        "between",
        "exactly",
        "least",
        "most",
        "more",
        "less",
        "than",
        "with",
        "such",
        "then",
        "any",
        "on",
    }
)


def _attributes(word):
    value = word.value
    if value in _MARK:
        return (_MARK[value], "break")
    if cardinal(value) is not None:
        return ("num", "digit" if value.isdigit() else "word_num")
    poses = tags(value)
    features = ["main" + (poses[0] if poses else "other"), *("tag" + pos for pos in poses)]
    if value in _PARTICLES:
        features.append("operator" + value)
    flags = {
        "aux": value in AUXILIARY,
        "logical": value in LOGICAL,
        "det": value in DETERMINER,
        "time": value in TIME,
        "place": value in LOCATION,
        "relative": value in RELATIVE,
        "universal": value in UNIVERSAL,
        "negative": negative_word(value),
        "modal": soft([word]),
        "participle": value.endswith(("ed", "ing")),
        "plural": value.endswith("s"),
        "capital": word.raw.istitle(),
        "symbol": not value.isalnum(),
    }
    return (*features, *(k for k, v in flags.items() if v))


def features(tokens):
    """Closed grammatical alphabet. Sentence features include no examples or content text."""
    starts = [0]
    for i, w in enumerate(tokens):
        if w.value in {".", ";", "?", "!", "\n"}:
            starts.append(i + 1)
    if starts[-1] != len(tokens):
        starts.append(len(tokens))
    attributes = [_attributes(t) for t in tokens]
    rows = []
    for n, (a, b) in enumerate(zip(starts, starts[1:])):
        attr = attributes[a:b]
        length = len(attr)
        context = [
            "initial" if n == 0 else "later",
            "ending" + _MARK.get(tokens[b - 1].value, "none"),
            "size" + str(min(length // 3, 6)),
        ]
        context.extend("begins" + x for x in attr[0])
        context.extend(
            "includes" + x
            for x in sorted({f for row in attr for f in row})
            if x in {"aux", "negative", "logical", "universal", "relative", "num", "modal", "tagVB", "tagVBG"}
        )
        for i, row in enumerate(attr):
            inputs = [*context, "position" + str(min(i, 5)), "remaining" + str(min(length - i, 4))]
            for distance in (-2, -1, 0, 1, 2):
                j = i + distance
                if 0 <= j < length:
                    inputs.extend(str(distance) + "_" + f for f in attr[j])
            if i:
                inputs.append("prev_" + attr[i - 1][0] + "_" + row[0])
            if i + 1 < length:
                inputs.append("next_" + row[0] + "_" + attr[i + 1][0])
            if i < 3:
                inputs.extend(context[0] + "_" + str(i) + "_" + f for f in row)
            rows.append(inputs)
    return rows


def decode(model, matrix):
    """Viterbi. The caller supplies versioned, finite, validated parameter tables."""
    states = model["labels"]
    weights = model["weights"]
    steps = model["transitions"]
    back = []
    scores = []
    for vector in matrix:
        emission = [0.0] * len(states)
        for feat in vector:
            for col, weight in weights.get(feat, ()):
                emission[col] += weight
        if scores:
            order = []
            for j, transitions in enumerate(steps):
                best = max(range(len(states)), key=lambda i: scores[i] + transitions[i])
                order.append(best)
                emission[j] += scores[best] + transitions[best]
            back.append(order)
        scores = emission
    if not scores:
        return []
    index = scores.index(max(scores))
    labels = [states[index]]
    for row in reversed(back):
        index = row[index]
        labels.append(states[index])
    return labels[::-1]


def spans(instruction, model):
    words = tokenize(instruction)
    parts = []
    previous = None
    for word, label in zip(words, decode(model, features(words)), strict=True):
        if label == "O":
            previous = None
            continue
        role = label[1]
        if label[0] == "B" or previous != role:
            parts.append((role, word.start, word.end))
        else:
            parts[-1] = (role, parts[-1][1], word.end)
        previous = role
    return parts


REVISION = "2183328cef3d9c56fa112c7d4b7dd07138fd3b5870a5cf60287376f4c763eccd"


@lru_cache(maxsize=1)
def parameters():
    from hashlib import sha256
    import json
    from pathlib import Path

    with Path(__file__).with_name("syntax.json").open("rb") as stream:
        raw = stream.read(256 * 1024)
    if sha256(raw).hexdigest() != REVISION:
        raise ValueError("Unrecognized role tagger")
    return json.loads(raw)


def review(evaluator):
    """Report potential role disagreements, with no change to the user's constraints.

    Do not surface the model's interpretation as an obligation. It never
    produces text. The UI only quotes the corresponding instruction span.
    """
    text = evaluator.instruction
    trace = {"revision": REVISION, "differences": []}
    if len(text) > 1600 or len(tokenize(text)) > 256:
        return dict(**trace, status="length_limit")
    try:
        model = parameters()
    except (OSError, ValueError):
        return dict(**trace, status="unavailable")
    proposed = spans(text, model)
    seen = 0
    disputes = []
    for tag, start, end in proposed:
        if tag not in ROLES or not seen <= start < end <= len(text):
            return dict(**trace, status="invalid")
        seen = end
        other = {"T": "mandatory", "R": "mandatory", "Q": "coverage", "F": "fields", "P": "optional"}[tag]
        for n in evaluator.nodes:
            if (
                n.source
                or n.role not in {"mandatory", "optional", "fields", "coverage"}
                or n.role == other
                or n.end <= start
                or end <= n.start
            ):
                continue
            a, b = max(n.start, start), min(n.end, end)
            if any(x.isalnum() for x in text[a:b]):
                disputes.append(dict(start=a, end=b, role=n.role, alternative=other))
    return dict(status="advisory", revision=REVISION, differences=disputes[:12], omitted=max(0, len(disputes) - 12))

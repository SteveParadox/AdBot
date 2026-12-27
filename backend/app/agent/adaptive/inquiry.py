"""Verify direct polar questions without treating them as enumeration requests."""

from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re

from .language import AUXILIARY, CONDITIONAL, LOGICAL, NEGATIVE, negative_word, prefix, tags, tokenize
from .propositions import hypothesis


def polar(words, interrogative):
    if len(words) < 3:
        return False
    if words[0].value in AUXILIARY | {"did", "had"} and words[1].value != "you" and interrogative:
        return True
    i = prefix(words)
    return bool(
        i
        and i + 2 < len(words)
        and words[i].value in {"whether", "if"}
        and not any(w.value in NEGATIVE | LOGICAL for w in words[:i])
    )


def _parts(node):
    words = tokenize(node.text)
    direct = words[0].value in AUXILIARY | {"did", "had"} and words[1].value != "you"
    if direct:
        return words[0].value, words[1:]
    return None, words[prefix(words) + 1 :]


def _direct(text):
    text = text.strip()
    return text[:-1].strip() if text.endswith(".") else text


def literal(node, entity, item, key):
    """The first reader can only confirm an intact, unmodified statement."""
    from .evidence import Relation, identity

    if identity(item.subject) != identity(entity):
        return ()
    aux, _ = _parts(node)
    if node.bounds or aux in {"do", "does"}:
        return ()
    target = hypothesis(node.text + ("?" if aux else ""))
    if not target or _direct(target) == node.text or _direct(item.text) != _direct(target):
        return ()
    return (
        Relation(
            reference=key,
            start=0,
            end=len(item.text),
            relation="support",
            reason="direct_assertion",
            attribution="speaker",
        ),
    )


def _expand(words):
    """Expand English negative auxiliaries without discarding modality."""
    for term in words:
        if term in {"can't", "cannot", "won't", "shan't"}:
            yield {"can't": "can", "cannot": "can", "won't": "will", "shan't": "shall"}[term]
            yield "not"
        elif term and term.endswith("n't") and term[:-3] in AUXILIARY | {"did", "had"}:
            yield term[:-3]
            yield "not"
        else:
            yield term


@lru_cache(maxsize=1)
def _past():
    """Additional tense-specific morphology. Ambiguous bases give no proof."""
    try:
        with Path(__file__).with_name("past.json").open("rb") as f:
            data = f.read(32 * 1024)
    except OSError:
        return {}
    if sha256(data).hexdigest() != "c0acf9e0f423b3ba47ed53c079d62672741b18843c0f538bef44664e02b225c6":
        return {}
    readings = json.loads(data)["readings"]
    return {
        word: known[0] for word, values in readings.items() if len(known := [v for v in values if "VB" in tags(v)]) == 1
    }


def _tokens(words, quantities):
    quoted = None
    for w in words:
        sensitive = quoted or any(w.start < b.end <= w.end and b.unit for b in quantities)
        if not quoted and w.value in {"'", '"', "“", "‘"}:
            quoted = {"“": "”", "‘": "’"}.get(w.value, w.value)
        elif quoted and w.value == quoted:
            quoted = None
        upper = w.raw.isupper() and len(w.raw) > 1 and w.value not in AUXILIARY
        yield w.raw if sensitive or upper else w.value


def _normalized(words, text, *, event=False):
    """Resolve individual scalar intervals in a known comparison.

    Dates in these questions may describe *when* something happened.
    Preserve them literally. Unsupported comparisons keep units and order.
    """
    from .quantities import bounds

    quantities = bounds(text)
    tokens = list(_tokens(words, quantities))
    exact = tuple(_expand(tokens)), (), False
    if any(w.value in {"'", '"', "“", "‘"} for w in words):
        return tuple(tokens), (), False
    if len(quantities) != 1 or not quantities[0].unit:
        return exact
    (q,) = quantities
    if (
        not words[0].start <= q.start < q.end <= words[-1].end
        or q.unit.startswith("calendar_")
        and not (event and q.comparison == "eq" and q.end == words[-1].end)
        or not q.unit.startswith("calendar_")
        and re.search(r"(?<![.\d])0\d", text[q.start : q.end])
        or any(w.start < q.end < w.end or w.start < q.start < w.end for w in words)
    ):
        return exact
    left = tuple(_expand(tokens[i] for i, w in enumerate(words) if w.end <= q.start))
    right = tuple(_expand(tokens[i] for i, w in enumerate(words) if w.start >= q.end))
    if left[-1:] == ("than",):
        return exact
    denied = left[-1:] == ("not",)
    if denied:
        left = left[:-1]
    return (*left, None, *right), quantities, denied


def _scalar(stated):
    # A size can instead identify which argument is being discussed.
    # Only a quantity serving as the predicate is a scalar assertion.
    i = stated.index(None)
    linking = {"is", "was", "are", "were"}
    return (
        i >= 2
        and stated[i - 1] in linking
        or i >= 3
        and i == len(stated) - 1
        and stated[i - 2] in linking
        and tags(stated[i - 1])[:1] == ["JJ"]
    )


_SUBSET = {"some", "any", "few", "many", "most", "several", "a", "an"}
_COPULA = {"is", "are", "was", "were"}


def _comparison(stated, aux, asked, observed, *, negated, wants_complement, denied):
    """Substitute intervals only in a role whose implication direction is known."""
    from .logic import Status
    from .language import RELATIVE
    from .quantities import entails

    a, b = asked[0], observed[0]
    equivalent = (a.unit, a.value, a.comparison) == (b.unit, b.value, b.comparison)
    pos = stated.index(None)
    connect = [i for i, w in enumerate(stated) if w in CONDITIONAL | RELATIVE | LOGICAL]
    if equivalent and wants_complement == denied:
        return Status.SUPPORTED
    if connect:
        # To prove a conditional guarantee, the requested situations
        # must all be covered by the observed precondition. An uncovered
        # situation shows a missing guarantee, not a denial.
        if (
            len(connect) == 1
            and stated[connect[0]] in {"if", "when"}
            and connect[0] < pos
            and _scalar(stated)
            and "only" not in stated
            and not (negated or wants_complement or denied)
            and not any(negative_word(w) for w in stated if w)
            and entails(observed, asked) == Status.SUPPORTED
        ):
            return Status.SUPPORTED
        return Status.UNKNOWN
    if any(negative_word(w) for w in stated if w):
        return Status.UNKNOWN
    # More than one finite predicate can introduce a different event.
    if sum(v in _COPULA for v in stated) + int(aux in {"does", "did", "do"}) > 1:
        return Status.UNKNOWN
    result = entails(asked, observed, denied=denied)
    if not _scalar(stated):
        # An observed positive event with a particular value can be a
        # witness to a weaker existential, never a denial of another one.
        if (
            result == Status.SUPPORTED
            and aux in {"did", "does", "do"}
            and not (negated or denied or wants_complement)
            and pos == len(stated) - 1
            and a.comparison != "eq"
            and b.comparison == "eq"
            and not set(stated) & {"all", "each", "every", "only", "always", "without"}
        ):
            return result
        return Status.UNKNOWN
    result = result.invert() if wants_complement else result
    if result == Status.CONTRADICTED and _SUBSET.intersection(stated[:pos]):
        return Status.UNKNOWN
    return result


def _reconstruct(aux, query, observed):
    """Recover the question from a declarative subject, auxiliary and predicate.

    The operation must preserve the subject and the entire complement. A
    statement about a different time, participant or exception does not match.
    """
    from .predicates import forms

    if aux in {"do", "does", "did"} and query.count("not") == 1 and "not" not in observed:
        i = query.index("not")
        if (
            0 < i < len(query) - 1
            and not (CONDITIONAL | LOGICAL | _SUBSET).intersection(query[:i])
            and None not in query[:i]
            and query[:i] == observed[:i]
            and _reconstruct(aux, query[:i] + query[i + 1 :], observed) is False
        ):
            return True
    if not aux:
        if query == observed:
            return False
        # Indirect question, including copular or modal negation.
        heads = [i for i, v in enumerate(query) if i and v in AUXILIARY | {"did", "had"}]
        if len(heads) == 1:
            i = heads[0]
            return _reconstruct(query[i], query[:i] + query[i + 1 :], observed)
        return None
    for i in range(1, min(len(query), len(observed))):
        if observed[i - 1] != query[i - 1]:
            break
        head = observed[i]
        rest = observed[i + 1 :]
        target = query[i:]
        if head == aux:
            if target == rest:
                return False
        elif aux in {"do", "does", "did"} and target[0] and head:
            if rest == target[1:] and aux == "did" and target[0] == _past().get(head):
                return False
            if rest != target[1:] or target[0] not in forms(head):
                continue
            if (
                aux == "did"
                and (head.endswith("ed") or "VBD" in tags(head))
                or aux == "does"
                and (head.endswith("s") or "VBZ" in tags(head))
                or aux == "do"
                and head == target[0]
            ):
                return False
            continue
        else:
            continue
        # Local negation cannot be moved across quantifiers or split
        # conditions. More complex negatives need a scoped proof.
        if None in query[:i] or _SUBSET.intersection(query[:i]):
            continue
        if any(
            v in CONDITIONAL | LOGICAL | {"all", "each", "every", "only", "both", "never"} for v in (*query, *observed)
        ):
            continue
        if rest == ("not", *target) or target == ("not", *rest):
            return True
    return None


def readings(node, entity, item, key, sentences):
    """Independent reverse projection, including opposing evidence."""
    from .evidence import identity, Relation
    from .quantities import entails
    from .logic import Status

    if identity(item.subject) != identity(entity):
        return
    aux, words = _parts(node)
    asked, bound, wants_complement = _normalized(words, node.text, event=aux == "did")
    if not asked:
        return
    from .predicates import content

    outside = "?" in item.text
    related = False
    topic = {v for _, group in content(words) for v in group}
    found = {}
    for group in sentences:
        if not group:
            continue
        start, end = group[0].start, group[-1].end
        raw = item.text[start:end]
        stated, amount, denied = _normalized(tokenize(raw), raw, event=aux == "did")
        negated = _reconstruct(aux, asked, stated)
        if negated is None or bool(bound) != bool(amount):
            # A partial overlap cannot establish truth. It flags a
            # possibly material refinement from a different source.
            related |= any(topic.intersection(terms) for _, terms in content(group))
            related |= group[0].value in {"it", "this", "that", "they", "he", "she", "we"}
            outside = True
            continue
        if bound and bound[0].unit.startswith("calendar_"):
            # A dated occurrence can be one of many. Non-overlap is
            # irrelevant and a denial needs to span the whole window.
            if not amount[0].unit.startswith("calendar_") or denied or wants_complement:
                outside = related = True
                continue
            # Direction depends on the source's polarity, even when
            # both question and assertion have negative polarity.
            if any(v in CONDITIONAL | LOGICAL for v in stated) or stated.count("not") > 1:
                outside = related = True
                continue
            state = entails(amount, bound) if "not" in stated else entails(bound, amount)
            if state == Status.CONTRADICTED:
                continue
            if state != Status.SUPPORTED:
                outside = related = True
                continue
        elif bound:
            status = _comparison(
                stated, aux, bound, amount, negated=negated, wants_complement=wants_complement, denied=denied
            )
            if status == Status.UNKNOWN:
                related = True
                outside = True
                continue
            negated = negated != (status == Status.CONTRADICTED)
        side = "opposition" if negated else "support"
        found.setdefault(
            side,
            Relation(
                reference=key, start=start, end=end, relation=side, reason="whole_predicate", attribution="speaker"
            ),
        )
    yield from found.values()
    if outside and (
        found
        or related
        or any(
            negative_word(w.value) or w.value in CONDITIONAL | {"but", "however", "cannot"}
            for s in sentences
            for w in s
        )
    ):
        yield Relation(reference=key, start=0, end=len(item.text), relation="qualification", reason="context")

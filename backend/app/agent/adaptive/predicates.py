"""Language-independent bounds and English grammatical identity.

Inflection enables selection. Matching even every word is insufficient to
attribute a relationship. Keep argument order, polarity, scope and tense.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, replace
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from .language import AUXILIARY, DETERMINER, LOGICAL, NEGATIVE, RELATIVE, Word, tags, tokenize
from .logic import Bound, Node, Status
from .quantities import bounds, entails, interval, is_count_unit


@lru_cache(maxsize=1)
def inflections():
    try:
        with Path(__file__).with_name("inflections.json").open("rb") as f:
            content = f.read(96 * 1024)
    except OSError as exc:
        raise ValueError("Missing English morphology") from exc
    if sha256(content).hexdigest() != "804efb38b9d9862f77bdb2b3cb7963637de70f41bf42ad4a37ca45d5adb38347":
        raise ValueError("Unrecognized English morphology")
    return json.loads(content)["lemmas"]


def lexeme(value):
    return value.removeprefix("non-").removesuffix("'s")


def forms(value):
    """Generate possible inflections, without conflating derivations or senses."""
    value = lexeme(value)
    result = {value}
    if root := inflections().get(value):
        result.add(root)
    elif len(value) > 3:
        if value.endswith("ies"):
            result.add(value[:-3] + "y")
        elif value.endswith(("ches", "shes", "xes", "zzes", "sses")):
            result.add(value[:-2])
        elif value.endswith("s") and not value.endswith(("us", "ss", "is", "ous")):
            result.add(value[:-1])
        elif value.endswith(("ing", "ed")):
            stem = value[: -3 if value.endswith("ing") else -2]
            if len(stem) >= 3:
                result.add(stem)
                result.add(stem + "e")
                if stem[-1] == stem[-2]:
                    result.add(stem[:-1])
    # A sibilant plural can have both a regular nominal parse and a
    # different dictionary lemma. Keep both readings when attested.
    if len(value) > 4 and value.endswith("ses"):
        for noun in (value[:-1], value[:-2]):
            if "NN" in tags(noun):
                result.add(noun)
    return frozenset(result)


FUNCTION = (
    AUXILIARY
    | DETERMINER
    | RELATIVE
    | NEGATIVE
    | LOGICAL
    | {
        "this",
        "those",
        "these",
        "that",
        "both",
        "either",
        "any",
        "had",
        "been",
        "being",
        "it",
        "we",
        "i",
        "our",
        "my",
        "us",
        "them",
        "its",
        "themselves",
        "itself",
        "they",
        "each",
        "currently",
        "now",
        "with",
        "also",
        "of",
        "if",
        "then",
        "unless",
        "cannot",
        "all",
    }
)
PREPOSITION = {
    "from",
    "to",
    "by",
    "for",
    "at",
    "on",
    "of",
    "in",
    "with",
    "into",
    "through",
    "under",
    "over",
    "outside",
    "inside",
    "within",
    "across",
    "among",
    "during",
    "near",
    "as",
    "about",
}
PRESENT = {"are", "is", "am", "be", "has", "have", "can", "do", "does"}
PAST = {
    "was",
    "were",
    "had",
    "previously",
    "former",
    "formerly",
    "once",
    "past",
    "previous",
    "yesterday",
    "historically",
    "then",
    "earlier",
    "ago",
}
UNCERTAIN = {
    "would",
    "might",
    "mightn't",
    "may",
    "could",
    "should",
    "possibly",
    "perhaps",
    "apparently",
    "probably",
    "seemingly",
    "allegedly",
    "likely",
    "reportedly",
    "potentially",
    "hypothetically",
}
FUTURE = {"will", "shall", "tomorrow", "later", "future", "soon", "upcoming", "eventually", "planned", "proposed"}
CONDITIONAL = {"if", "unless", "whenever", "assuming", "provided", "conditionally", "depending", "whether"}
NEGATORS = NEGATIVE | {"cannot"}


def negative(word):
    return word in NEGATORS or word.endswith("n't") or word.startswith("non-")


def content(words, amounts=(), offset=0, *, current=True):
    return tuple(
        (i, forms(w.value))
        for i, w in enumerate(words)
        if any(s.isalnum() for s in w.value)
        and w.value not in FUNCTION
        and not w.value.endswith("n't")
        and not (current and w.value == "today")
        and not any(b.start <= w.start + offset < b.end for b in amounts)
    )


def _provenance(words, amounts):
    """Provenance counts are evidence obligations, never product attributes."""
    for b in amounts:
        if b.unit.casefold() != "independent" or "." in b.value or b.comparison not in ("eq", "ge"):
            continue
        rest = [w for w in words if w.start >= b.end]
        if len(rest) != 1 or "source" not in forms(rest[0].value):
            continue
        keep = [w for w in words if w.start < b.start]
        # An independent source may itself be an argument. Strip only a
        # complete, trailing evidential phrase, never the object or a modifier.
        if len(keep) <= 2 or [w.value for w in keep[-2:]] != ["according", "to"]:
            continue
        return keep[:-2], tuple(x for x in amounts if x != b), max(1, min(int(b.value), 1_000_000))
    return words, amounts, 1


@dataclass(frozen=True, slots=True)
class Question:
    node: Node
    words: tuple[Word, ...]
    wanted: tuple[tuple[int, frozenset[str]], ...]
    amounts: tuple[Bound, ...]
    independent: int
    qualifiers: frozenset[str]
    # Possible right-hand argument sharing. It is sufficient to prove the
    # stronger reading. This must never turn its denial into disproof of
    # an independent intransitive reading.
    parallel: int | None = None

    @classmethod
    def from_node(cls, node):
        words = tokenize(node.text)
        words, amounts, count = _provenance(words, bounds(node.text))
        terms = content(words, amounts)
        if len(terms) > 256:
            raise ValueError("Please decompose this long clause")
        return cls(
            node,
            tuple(words),
            terms,
            amounts,
            count,
            frozenset(w.value for w in words if w.value in PAST | CONDITIONAL | FUTURE | UNCERTAIN | {"today"}),
        )

    def whole_object(self, questions):
        """Use the full argument for alignment and typed fields.

        The independent reader retains the bare form as well, for example
        to recognize denials which apply to every object.
        """
        if self.parallel is None or len(self.wanted) > 1:
            return self
        words = (self.words[-1], *questions[self.parallel].words[1:])
        return replace(self, words=words, wanted=content(words))

    @property
    def target(self):
        return self.node.kind == "target"

    def compare(self, numbers, *, denied=False):
        if not self.amounts:
            return Status.CONTRADICTED if denied else Status.SUPPORTED
        if len(self.amounts) == len(numbers) == 1:
            expected, actual = self.amounts[0].unit, numbers[0].unit
            if (
                is_count_unit(expected)
                and is_count_unit(actual)
                and expected == actual + "s"
                and numbers[0].value == "1"
            ):
                numbers = (numbers[0].model_copy(update={"unit": expected}),)
        return entails(self.amounts, numbers, denied=denied)


def governor(lead):
    """Shared predicate, including the argument preceding a coordinated recipient."""
    first = lead.wanted[0][0]
    links = [i for i in range(first + 1, len(lead.words) - 1) if lead.words[i].value in PREPOSITION]
    end = links[0] + 1 if len(links) == 1 else first + 1
    return lead.words[first:end]


def _joint_argument(first, second, target, sources):
    """Resolve a bare predicate coordinated with a transitive predicate.

    A full assertion on the same object satisfies either reading. Standalone
    evidence for a bare verb does not eliminate the stronger interpretation.
    Retain the original atom spans and the provenance of the complement.
    """
    a, b = first.node, second.node
    if (
        a.source != b.source
        or a.source != target.source
        or not target.predicate
        or target.kind != "target"
        or sources[a.source][target.end : a.start].strip().casefold() not in {"", "that", "which", "who"}
        or sources[a.source][a.end : b.start].strip().casefold() != "and"
        or any(
            q.node.kind != "property"
            or q.node.negative
            or q.node.governed_by is not None
            or q.qualifiers
            or q.independent != 1
            or q.amounts
            or not q.wanted
            for q in (first, second)
        )
        or len(first.wanted) != 1
        or len(first.words) != 1 + (first.words[0].value == "both")
        or len(second.wanted) < 2
        or second.wanted[0][0] != 0
        or second.wanted[-1][0] + 1 != len(second.words)
    ):
        return None
    verb, partner = first.words[-1], second.words[0]
    if (
        not {"VB", "VBP", "VBZ"} & set(tags(verb.value))
        or tags(partner.value)
        and not {"VB", "VBP", "VBZ"} & set(tags(partner.value))
        or any(w.raw != w.value or not w.value.isalpha() or w.value in PREPOSITION | PRESENT for w in (verb, partner))
        or any(
            not w.value.isalpha() or negative(w.value) or w.value in RELATIVE | LOGICAL | AUXILIARY
            for w in second.words[1:]
        )
        or second.words[1].value in PREPOSITION
    ):
        return None
    return True


def questions(spec):
    """A coordinated scalar limit may share an explicit measurement predicate.

    Inherit it only across an immediate connector under one logical parent,
    within a single user statement. No borrowing of values or units.
    """
    parts = {n: Question.from_node(spec.nodes[n]) for n in spec.atoms}
    sources = (spec.instruction, *spec.criteria)
    for n, part in parts.items():
        if part.node.governed_by is not None:
            original = parts[part.node.governed_by]
            if part.amounts:
                parts[n] = replace(part, words=(original.words[0], *part.words), wanted=original.wanted)
                continue
            extended = (*governor(original), *part.words)
            parts[n] = replace(part, words=extended, wanted=content(extended))
    for parent in spec.nodes:
        if parent.op not in {"all", "any"}:
            continue
        for a, b in zip(parent.children, parent.children[1:]):
            first, second = parts.get(a), parts.get(b)
            if not first or not second or not first.wanted:
                continue
            if second.wanted:
                if parent.op == "all" and _joint_argument(first, second, spec.nodes[parent.children[0]], sources):
                    parts[a] = replace(first, parallel=b)
                    parts[b] = replace(second, parallel=a)
                continue
            x, y = first.node, second.node
            if (
                x.source != y.source
                or x.kind != "measure"
                or y.kind != "measure"
                or len(first.amounts) != 1
                or len(second.amounts) != 1
                or first.qualifiers
                or second.qualifiers
                or x.negative
                or y.negative
                or first.independent != 1
                or second.independent != 1
                or sources[x.source][x.end : y.start].strip().casefold() not in {"and", "or"}
                or interval(first.amounts[0])[0] != interval(second.amounts[0])[0]
                or interval(second.amounts[0])[0].startswith("literal:")
            ):
                continue
            parts[b] = replace(second, words=first.words, wanted=first.wanted)
    return parts


@dataclass(frozen=True, slots=True)
class Span:
    words: tuple[Word, ...]
    numbers: tuple[Bound, ...]
    terms: tuple[tuple[int, frozenset[str]], ...]
    values: tuple[str, ...]

    @classmethod
    def parse(cls, words, text):
        start, end = words[0].start, words[-1].end
        numbers = bounds(text[start:end], start)
        return cls(tuple(words), numbers, content(words, numbers), tuple(w.value for w in words))

    def align(self, question):
        """Cover each content argument once, before checking who did what."""
        if len(question.wanted) > len(self.terms):
            return None
        positions = defaultdict(deque)
        for i, values in self.terms:
            for v in values:
                positions[v].append(i)
        used = set()
        ordered = []
        for _, terms in question.wanted:
            found = None
            for v in terms:
                queue = positions[v]
                while queue and queue[0] in used:
                    queue.popleft()
                if queue and (found is None or queue[0] < found):
                    found = queue[0]
            if found is None:
                return None
            used.add(found)
            ordered.append(found)
        return tuple(ordered)


def finite(value):
    readings = tags(value)
    return value in PRESENT | {"had", "was", "were", "will"} or bool(readings and readings[0] in {"VBZ", "VBP", "VBD"})


def _ownership_head(span, entity, target):
    if not span.numbers:
        return False
    before = tuple(w.value for w in span.words if w.start < span.numbers[0].start)
    if not before or before[-1] not in {"has", "have", "with"}:
        return False
    subject = before[:-1]
    if subject == entity or subject in (("it",), ("we",), ("i",)):
        return before[-1] != "with"
    nominal = subject[1:]
    return (
        subject[:1] in (("this",), ("these",), ("a",), ("an",), ("the",))
        and target
        and len(nominal) == len(target)
        and all(not negative(v) and forms(v) & t for v, t in zip(nominal, target))
    )


def count_assertion(question, span, previous, entity, target):
    """Bind the noun consumed as the unit of a count to a possession.

    The numeric phrase must be the entire object. Adjacent coordinated
    objects may share the original owner, never a property or quantity.
    """
    if (
        question.target
        or question.wanted
        or not question.amounts
        or not span.numbers
        or any(not is_count_unit(b.unit) or not b.value.isdigit() for b in (*question.amounts, *span.numbers))
        or span.numbers[-1].end != span.words[-1].end
    ):
        return None
    start = span.words[0].start
    if not _ownership_head(span, entity, target):
        if (
            not previous
            or span.numbers[0].start != start
            or not _ownership_head(previous, entity, target)
            or previous.numbers[-1].end != previous.words[-1].end
        ):
            return None
        start = previous.words[0].start
    unit = question.amounts[0].unit
    if any(not forms(b.unit) & forms(unit) for b in span.numbers):
        return None
    actual = tuple(b.model_copy(update={"unit": unit}) for b in span.numbers)
    status = question.compare(actual)
    if status not in (Status.SUPPORTED, Status.CONTRADICTED):
        return None
    if question.node.negative:
        status = status.invert()
    return ("support" if status == Status.SUPPORTED else "opposition", "count"), start

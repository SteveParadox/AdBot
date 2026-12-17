"""Task-local evidence relationships. These checks can veto model judgments.

The public projection references stored observation IDs. It contains no
private reasoning, model confidence, raw source pages or additional URLs.
"""

from collections import defaultdict
import re

from .comparison import comparison_number_supported
from .integrity import NUMBER, quantities, quoted_support
from .ranking import supporting_lineages, tokens

# Keep context and word order. Only compare one explicit measure in a
# sentence, with the same units, subject, predicate and time qualifiers.
NEGATION = re.compile(r"\bnot\b(?!\s+(?:only|less|more|necessarily)\b)", re.I)
COUNT = re.compile(r"\b(?:is|was|were|are|costs?|has|had|reached|totalled|totaled)\s*$", re.I)


OUTCOMES = {
    "passed": ("test", True),
    "failed": ("test", False),
    "approved": ("approval", True),
    "rejected": ("approval", False),
    "enabled": ("enabled", True),
    "disabled": ("enabled", False),
    "available": ("available", True),
    "unavailable": ("available", False),
}


def _statements(text):
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if "?" in sentence or not sentence.strip():
            continue
        words = tuple(re.findall(r"\w+|[%$£₦€]", NEGATION.sub("", sentence).casefold()))
        if 2 <= len(words) <= 48:
            negated = bool(NEGATION.search(sentence))
            yield ("opposite_polarity", words), negated
            status = [word for word in words if word in OUTCOMES]
            if len(status) == 1:
                family, positive = OUTCOMES[status[0]]
                # Match status opposites on the same ordered subject,
                # preserving time and location qualifiers.
                frame = tuple("#" if word in OUTCOMES else word for word in words if word not in {"a", "an", "the"})
                yield ("opposite_polarity", family, frame), positive != negated
        matches = list(NUMBER.finditer(sentence))
        if len(matches) != 1 or NEGATION.search(sentence):
            continue
        match = matches[0]
        values = quantities(sentence)
        if len(values) != 1:
            continue
        unit, value = next(iter(values))
        prefix = sentence[: match.start()]
        if unit in {"version", "date", "ambiguous_currency"} or not unit and not COUNT.search(prefix):
            continue
        frame = tuple(re.findall(r"\w+|#", (prefix + " # " + sentence[match.end() :]).casefold()))
        if 3 <= len(frame) <= 48:
            yield ("different_value", frame, unit), value


class Observations:
    """Index bounded quotes once, including observations outside a synthesis batch."""

    def __init__(self, evidence):
        self.index = defaultdict(dict)
        for identifier, row in evidence.items():
            if row.get("kind") == "structured":
                continue
            for key, value in _statements(row["quote"]):
                # Two distinct observations suffice to find a counterexample
                # to any single value, even with many repeated source copies.
                values = self.index[key]
                if len(values) < 2:
                    values.setdefault(value, identifier)

    def contrary(self, text):
        contrary = {}
        for key, value in _statements(text):
            for observed, identifier in self.index.get(key, {}).items():
                if observed != value:
                    contrary[identifier] = key[0]
                    if len(contrary) == 4:
                        return contrary
        return contrary


def _anchors(text):
    return {w for w in tokens(NUMBER.sub(" ", text)) if len(w) > 2 and w.isalpha()}


def _named(text):
    return {word.casefold() for word in re.findall(r"\b[A-Z][\w-]+", text)} & _anchors(text)


def _outcomes(text):
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        states = [OUTCOMES[word] for word in tokens(sentence) if word in OUTCOMES]
        if len(states) == 1:
            family, positive = states[0]
            yield family, positive != bool(NEGATION.search(sentence))


def subject_supported(text, quotes):
    """Reject direct subject swaps and outcomes contradicted by every cited status."""
    expected = set(_outcomes(text))
    if expected:
        observed_states = {state for quote in quotes for state in _outcomes(quote)}
        if any(
            (family, not value) in observed_states and (family, value) not in observed_states
            for family, value in expected
        ):
            return False
    named = _named(text)
    if not named:
        return True
    observed = _anchors(" ".join(quotes))
    missing = named - observed
    if not missing:
        return True
    # An article or sentence-initial noun need not be a proper name. Veto
    # only a direct swap, not a paraphrase with an implicit subject.
    words = tuple(tokens(text))
    for quote in quotes:
        for sentence in re.split(r"(?<=[.!?])\s+", quote):
            other = tuple(tokens(sentence))
            if len(words) == len(other) and len(words) > 1:
                differences = [(a, b) for a, b in zip(words, other) if a != b]
                if len(differences) == 1 and differences[0][0] in missing:
                    return False
    return True


def claim_links(claim, evidence, sources):
    """Whole-claim corroboration must be assessed per source before grouping.

    A group of syndicated articles cannot pool partial observations to earn
    credit. Shared vocabulary is only a necessary condition, never a proof.
    The verifier must already have checked the proposed citations.
    """
    text, ids = claim["text"], claim["evidence"]
    links = supporting_lineages(ids, evidence, sources)
    by_source = defaultdict(list)
    for identifier in ids:
        by_source[evidence[identifier]["source_id"]].append(identifier)
    anchors = _anchors(text)
    names = _named(text) & _anchors(" ".join(evidence[i]["quote"] for i in ids))
    numeric = bool(quantities(text))
    # Direct numerical attribution can survive a changed verb.
    matched = set()
    corroborating, origins = [], set()
    for source, identifiers in by_source.items():
        quotes = [evidence[i]["quote"] for i in identifiers]
        common = anchors & _anchors(" ".join(quotes))
        matched.update(common)
        if claim["kind"] in {"excerpt", "conflict"}:
            origins.add(links[identifiers[0]])
        elif (
            names <= common
            and len(common) >= min(1 if numeric else 2, len(anchors))
            and (common or numeric)
            and subject_supported(text, quotes)
            and comparison_number_supported(text, quotes)
            and quoted_support(text, quotes)
        ):
            corroborating.append(source)
            origins.add(links[identifiers[0]])
    return {
        "relation": claim["kind"],
        "evidence": list(ids),
        "corroborating_sources": corroborating,
        "potential_origins": sorted(origins),
        "anchors": sorted(matched)[:12],
    }


def reconcile(claims, evidence, sources):
    """Recheck conflicts across batches, keep disputed observations out of memory."""
    observations = Observations(evidence)
    conflicts = {}
    resolved, nodes, seen = [], [], set()
    disputed = context_only = 0

    def append(claim):
        nonlocal context_only
        key = (claim["kind"], claim["text"], tuple(claim["evidence"]))
        if key in seen:
            return
        seen.add(key)
        links = claim_links(claim, evidence, sources)
        if claim["kind"] == "fact" and links["corroborating_sources"]:
            # Only trim when the retained source(s) establish the full
            # claim. A composite claim may legitimately need all fragments.
            whole = [i for i in claim["evidence"] if evidence[i]["source_id"] in links["corroborating_sources"]]
            literal_sources = {
                evidence[i]["source_id"] for i in whole if evidence[i]["quote"].strip() == claim["text"].strip()
            }
            if literal_sources:
                # When one passage in a source is an exact witness, other
                # passages from that source must justify their own inclusion.
                whole = [
                    i
                    for i in whole
                    if evidence[i]["source_id"] not in literal_sources
                    or claim_links({**claim, "evidence": [i]}, evidence, sources)["corroborating_sources"]
                ]
            if whole != claim["evidence"]:
                context_only += len(claim["evidence"]) - len(whole)
                claim = {**claim, "evidence": whole}
                links = claim_links(claim, evidence, sources)
        claim["independent_sources"] = len(links["potential_origins"])
        nodes.append({"claim": len(resolved), **links})
        resolved.append(claim)

    for claim in claims:
        ids = claim["evidence"]
        if claim["kind"] == "conflict":
            conflicts[tuple(ids)] = "reported_disagreement"
        opposing = {}
        if claim["kind"] == "fact":
            opposing = observations.contrary(claim["text"])
            # The model may paraphrase a disputed measurement. If the cited
            # observation is a single sentence with that exact quantity, also
            # check its own wording against the rest of the corpus.
            expected = quantities(claim["text"])
            if expected and not opposing:
                for i in ids:
                    row = evidence[i]
                    if (
                        row.get("kind") != "structured"
                        and not re.search(r"(?<=[.!?])\s+", row["quote"])
                        and expected == quantities(row["quote"])
                    ):
                        opposing = observations.contrary(row["quote"])
                        if opposing:
                            break
        if opposing:
            disputed += 1
            for identifier, reason in opposing.items():
                conflicts[tuple(dict.fromkeys([*ids, identifier]))] = reason
            # Report what was observed on each side without converting
            # a potentially disputed value into a fact for future tasks.
            for i in dict.fromkeys([*ids, *opposing]):
                row = evidence[i]
                if row.get("kind") != "structured":
                    append({"kind": "excerpt", "text": row["quote"], "evidence": [i]})
            continue
        append(claim)
    referenced = dict.fromkeys(i for node in nodes for i in node["evidence"])
    referenced.update(dict.fromkeys(i for ids in conflicts for i in ids))
    graph = {
        "version": 1,
        "claims": nodes,
        "observations": {i: evidence[i]["source_id"] for i in referenced},
        "conflicts": [{"evidence": list(ids), "reason": reason} for ids, reason in conflicts.items()],
    }
    return resolved, graph, disputed, context_only

"""Task-local evidence relationships. These checks can veto model judgments.

The public projection references stored observation IDs. It contains no
private reasoning, model confidence, raw source pages or additional URLs.
"""

from collections import defaultdict
import re

from .comparison import comparison_number_supported, quoted_dispute, stated_order
from .integrity import MONEY, NUMBER, PERIOD, quantities, quoted_support, table_statements
from .measurement_frame import (
    Frame, canonical_quantity, denied_frame, frame as measurement_frame, numbered_amount, observed_subject, price_label,
)
from .operands import depends_on_operands, disputed_inputs
from .periods import observation_window
from .ranking import supporting_lineages
from .requirements import join_initials
from .statements import NEGATION, OUTCOMES, anchors, canonical_status, named, property_value, statements, subject_supported

COUNT = re.compile(r"\b(?:is|was|were|are|equals?|costs?|has|had|reached|totalled|totaled)\s*$", re.I)
_TIME_PREFIX = re.compile(r"\b(?:in|on|during|for|as of)\s+$", re.I)
_WORDS = re.compile(r"\w+|[%$£₦€+#&/-]|\.(?=\w)")


def _period_frame(sentence):
    """Permit equivalent date positions while keeping periods distinct."""
    period, body = observation_window(sentence)
    if period and NUMBER.search(body):
        return period, body
    periods = list(PERIOD.finditer(sentence))
    if len(periods) == 1:
        date = periods[0]
        left = _TIME_PREFIX.sub("", sentence[:date.start()])
        body = left + " " + sentence[date.end():]
        if NUMBER.search(body):
            return date.group(), body
    return "", sentence


def _measured(identity, unit, value, period="", negative=False):
    yield ("opposite_polarity", "amount", identity, unit, period, value), negative
    if not negative:
        yield ("different_value", "measurement", identity, unit, period), value


def _statements(text):
    for sentence in statements(join_initials(text)):
        if "?" in sentence or not sentence.strip():
            continue
        if field := property_value(sentence):
            yield ("different_value", "property", field[0]), field[1]
        if order := stated_order(sentence):
            yield ("opposite_polarity", "order", order[0]), order[1]
        assertion = canonical_status(sentence)
        words = tuple("every" if word == "any" else word
                      for word in _WORDS.findall(NEGATION.sub("", assertion).casefold())
                      if word != "currently")
        if 2 <= len(words) <= 48:
            negated = bool(NEGATION.search(assertion))
            yield ("opposite_polarity", words), negated
            status = [word for word in words if word in OUTCOMES]
            if len(status) == 1:
                family, positive = OUTCOMES[status[0]]
                # Match status opposites on the same ordered subject,
                # preserving time and location qualifiers.
                frame = tuple("#" if word in OUTCOMES else word for word in words if word not in {"a", "an", "the"})
                yield ("opposite_polarity", family, frame), positive != negated
        period, dated = _period_frame(sentence)
        yield from _numeric_statements(dated, period)
        # Preserve temporal matching above. A four-digit year within an
        # explicit product name also needs a key for that exact edition.
        if len(period) == 4 and (date := PERIOD.search(sentence)) and date.start():
            if not _TIME_PREFIX.search(sentence[:date.start()]):
                yield from _numeric_statements(sentence, "", edition=True)


def _numeric_statements(sentence, period, *, edition=False):
    """An edition may add only a fully bound actor key, never a lexical alias."""
    matches = list(NUMBER.finditer(sentence))
    if not matches or edition and len(matches) < 2:
        return
    match = matches[-1]
    values = quantities(sentence)
    if len(matches) > 1:
        # Verify every omitted numeric token against the parsed owner
        # below. Two true measurements still require separate clauses.
        values = {(unit, value) for unit, value in values if unit}
    if len(values) != 1:
        return
    unit, value = canonical_quantity(*next(iter(values)))
    prefix = sentence[: match.start()]
    if unit in {"version", "date"} or unit.startswith("ambiguous_") or not unit and not COUNT.search(prefix):
        return
    # Removing a leading time clause can leave a comma. The date
    # remains mandatory in both the polarity and the measurement key.
    lead = prefix.lstrip(" ,") if period else prefix
    negative = bool(NEGATION.search(sentence))
    identify = denied_frame if negative else measurement_frame
    identity = identify(lead, sentence[match.end():], unit)
    if len(matches) > 1 and not (identity and numbered_amount(matches, identity.subject)):
        return
    if identity:
        yield from _measured(identity, unit, value, period, negative)
    if negative or edition:
        return
    frame = tuple("is" if word in {"equals", "equal"} else word for word in
                  _WORDS.findall((prefix + " # " + sentence[match.end() :]).casefold()))
    if 3 <= len(frame) <= 48:
        yield ("different_value", frame, unit, period), value
        if unit.partition("/")[0] in MONEY:
            if labels := price_label(frame):
                yield ("different_value", "price", labels, unit, period), value


def _bound_measurement(key, heading):
    if len(key) > 2 and isinstance(key[2], Frame):
        identity = key[2]
        owner = observed_subject(identity.subject, heading)
        return (key[0], "operand", key[1], identity._replace(subject=owner), *key[3:])


class Observations:
    """Index bounded quotes once, including observations outside a synthesis batch."""

    def __init__(self, evidence, *, checkpoint=None, headings=None, field_measurement=None):
        self.index = defaultdict(dict)
        self.headings = headings
        self.quoted = set()
        self.readings = None
        for identifier, row in evidence.items():
            if checkpoint:
                checkpoint()
            if "than" in row["quote"].casefold():
                self.quoted.add(" ".join(row["quote"].split()).rstrip("."))
            extract = table_statements if row.get("kind") == "structured" else _statements
            if field_measurement and (amount := field_measurement(identifier)):
                for key, value in _measured(*amount):
                    self._index(key, value, identifier)
                    if headings:
                        self._index(_bound_measurement(key, ""), value, identifier)
            for key, value in extract(row["quote"]):
                self._index(key, value, identifier)
                if headings and (scoped := _bound_measurement(key, headings[identifier])):
                    self._index(scoped, value, identifier)

    def _index(self, key, value, identifier):
        # Two distinct observations suffice to find a counterexample
        # to any single value, even with many repeated source copies.
        values = self.index[key]
        if len(values) < 2:
            values.setdefault(value, identifier)

    def quoted_conflict(self, text, checkpoint=None):
        if not self.quoted or " ".join(text.split()).rstrip(".") not in self.quoted:
            return ()
        # Build this secondary lookup only for direct quotations. A keyed
        # comparison uses at most two distinct observations on each side.
        if self.readings is None:
            readings = defaultdict(dict)
            prefix = (("different_value", "operand", "measurement") if self.headings
                      else ("different_value", "measurement"))
            for i, (key, values) in enumerate(self.index.items()):
                if checkpoint and not i % 64:
                    checkpoint()
                if key[:len(prefix)] != prefix:
                    continue
                identity, unit, period = key[-3:]
                if not period and not identity.scope:
                    readings[identity.subject][identity.attribute, identity.past, unit] = values
            self.readings = readings
        # First establish the entire copied passage, then check every
        # comparison under its own predicate, subjects and qualifiers.
        for statement in statements(text):
            if checkpoint:
                checkpoint()
            if pair := quoted_dispute(statement, self.readings):
                return pair
        return ()

    def contrary(self, text, *, table=False, claim=None, reference=None):
        candidates = table_statements(text, claim) if table else _statements(text)
        if self.headings and reference is not None:
            # A short name can appear under several different product headings.
            # Do not also compare unscoped text after resolving the owner.
            candidates = list(candidates)
            candidates = [(bound, value) for key, value in candidates
                          if (bound := _bound_measurement(key, self.headings[reference]))] or candidates
        return self._opposition(candidates)

    def contrary_measurement(self, amount):
        return self._opposition(_measured(*amount))

    def _opposition(self, candidates):
        contrary = {}
        for key, value in candidates:
            for observed, identifier in self.index.get(key, {}).items():
                if observed != value:
                    contrary[identifier] = key[0]
                    if len(contrary) == 4:
                        return contrary
        return contrary


def _supports(text, quotes):
    return (subject_supported(text, quotes) and comparison_number_supported(text, quotes)
            and quoted_support(text, quotes))


def _measurement_scope(text):
    """A year shared by two measured statements is not a shared measurement."""
    values = quantities(text)
    dates = set(PERIOD.findall(text)) if values else set()
    if dates and len(values) > 1:
        values = {(u, v) for u, v in values if u not in ("", "date") or str(v) not in dates} or values
    return values, dates


def cited_measurements(text, citations, cache, checkpoint=None):
    """Find alternate wording worth checking against all observations.

    Use each source sentence separately. Other entities and unrelated
    periods in the same passage must not lend their disputes to this claim.
    The parse cache belongs only to this frozen set of observations.
    """
    values, dates = _measurement_scope(text)
    if not values:
        return
    entities = named(text)
    dated, direct = [], set()
    for identifier, quote in citations:
        if quote == text:
            direct.update(values)
            continue  # The whole assertion is already checked verbatim.
        if identifier not in cache:
            parts = []
            for part in statements(quote):
                if checkpoint:
                    checkpoint()
                amounts, periods = _measurement_scope(part)
                if amounts:
                    parts.append((part, amounts, periods))
            cache[identifier] = parts
        for part, amounts, periods in cache[identifier]:
            overlap = values.intersection(amounts)
            if not overlap or (dates and dates.isdisjoint(periods)):
                continue
            if entities and not entities.intersection(anchors(part)) and named(part):
                continue
            if checkpoint:
                checkpoint()
            if periods and not dates:
                dated.append((part, overlap))
            else:
                direct.update(overlap)
                if part != text:
                    yield part
    # A dated observation can be the sole basis for a paraphrase. When
    # an undated witness exists, do not also use a historic price match.
    for part, overlap in dated:
        if overlap - direct:
            yield part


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
    expected = anchors(text)
    names = named(text) & anchors(" ".join(evidence[i]["quote"] for i in ids))
    numeric = bool(quantities(text))
    # Direct numerical attribution can survive a changed verb.
    matched = set()
    corroborating, origins = [], set()
    for source, identifiers in by_source.items():
        quotes = [evidence[i]["quote"] for i in identifiers]
        common = expected & anchors(" ".join(quotes))
        matched.update(common)
        if claim["kind"] in {"excerpt", "conflict"}:
            origins.add(links[identifiers[0]])
        elif (
            names <= common
            and len(common) >= min(1 if numeric else 2, len(expected))
            and (common or numeric)
            and _supports(text, quotes)
        ):
            corroborating.append(source)
            origins.add(links[identifiers[0]])
    return {
        "relation": claim["kind"],
        "evidence": list(ids),
        "corroborating_sources": corroborating,
        "potential_origins": sorted(origins),
        "anchors": sorted(matched)[:12],
        "named_anchors": sorted(names)[:12],
        "stated_periods": sorted(set(PERIOD.findall(text)))[:8],
    }


def reconcile(claims, evidence, sources):
    """Recheck conflicts across batches, keep disputed observations out of memory."""
    observations = Observations(evidence)
    conflicts = {}
    parsed = {}
    operand_cache = {}
    excerpts = {key: row["quote"] for key, row in evidence.items() if row.get("kind") != "structured"}
    resolved, nodes, seen = [], [], set()
    disputed = context_only = 0

    def append(claim):
        nonlocal context_only
        key = (claim["kind"], claim["text"], tuple(claim["evidence"]))
        if key in seen:
            return
        seen.add(key)
        links = claim_links(claim, evidence, sources)
        if claim["kind"] == "fact" and not links["corroborating_sources"] and len(claim["evidence"]) > 2:
            # Each observation can contribute a different sentence of a
            # composite finding. Remove unrelated references only if every
            # sentence and the whole claim remain supported after pruning.
            parts = list(statements(claim["text"]))
            if len(parts) > 1:
                kept = [i for i in claim["evidence"] if any(_supports(part, [evidence[i]["quote"]]) for part in parts)]
                if kept != claim["evidence"] and _supports(claim["text"], [evidence[i]["quote"] for i in kept]):
                    context_only += len(claim["evidence"]) - len(kept)
                    claim = {**claim, "evidence": kept}
                    links = claim_links(claim, evidence, sources)
        if claim["kind"] == "fact" and links["corroborating_sources"]:
            # Only trim when the retained source(s) establish the full
            # claim. A composite claim may legitimately need all fragments.
            whole = [i for i in claim["evidence"] if evidence[i]["source_id"] in links["corroborating_sources"]]
            # A paraphrased but self-contained witness also makes an
            # unrelated same-source passage unnecessary.
            if len(whole) > len(links["corroborating_sources"]):
                sufficient = {i for i in whole if claim_links({**claim, "evidence": [i]}, evidence, sources)[
                    "corroborating_sources"]}
                covered = {evidence[i]["source_id"] for i in sufficient}
                whole = [i for i in whole if i in sufficient or evidence[i]["source_id"] not in covered]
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
        pair = ()
        # An inference or recommendation can contain a factual measurement.
        # Relabeling cannot remove a contradiction from the final answer.
        if claim["kind"] in {"fact", "inference", "recommendation"}:
            pair = observations.quoted_conflict(claim["text"])
            opposing = dict.fromkeys(pair, "different_value") if pair else observations.contrary(claim["text"])
            if (not opposing and len(evidence) > 2 and all(key in excerpts for key in ids)
                    and depends_on_operands(claim["text"], ids, excerpts)):
                opposing = disputed_inputs(ids, excerpts, observations.contrary, operand_cache)
            if not opposing:
                citations = ((i, evidence[i]["quote"]) for i in ids if evidence[i].get("kind") != "structured")
                for part in cited_measurements(claim["text"], citations, parsed):
                    opposing = observations.contrary(part)
                    if opposing:
                        break
            if not opposing:
                for i in ids:
                    row = evidence[i]
                    if row.get("kind") == "structured" and quantities(claim["text"]):
                        opposing = observations.contrary(row["quote"], table=True, claim=claim["text"])
                    if opposing:
                        break
        if opposing:
            disputed += 1
            if pair:
                conflicts[tuple(dict.fromkeys([*ids, *pair]))] = "different_value"
            else:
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
        "publications": {key: sources[key].get("published_at")
                         for key in sorted({evidence[i]["source_id"] for i in referenced})},
        "conflicts": [{"evidence": list(ids), "reason": reason} for ids, reason in conflicts.items()],
    }
    return resolved, graph, disputed, context_only

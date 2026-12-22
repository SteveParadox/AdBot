"""Bounded, statement-local vetoes for already reviewed claims.

Adapters validate source provenance and citations before calling these checks.
Only selected statements may discharge the immutable objective. A covered
topic is necessary for completion, never sufficient evidence of entailment.
"""
from collections import defaultdict
from dataclasses import dataclass, replace
from functools import cached_property
import re

from . import rosters
from .comparison import RELATION, supported_dimensions
from .event_scope import event_bound
from .field_values import (
    RULE_NOUNS, answer_values, counted, event_time, measured_clauses, measured_field, measurement,
    price_terms, priced, stated_policy, supplied_by,
)
from .integrity import MONEY, NUMBER, event_precision, quantities, rate_periods
from .measurement_frame import _PHYSICAL, canonical_quantity, scalar_units
from .ordering import order_request, ordered
from .periods import observation_window
from .ranking import TOKEN, domain_group, supporting_lineages
from .requirements import (
    comparison_facets, fact_limits, facets, join_initials, normalized, ordered_subject, proposition, source_limit, terms,
)
from .statements import DENIAL, NEGATION, declared_status, record_supported, statements
from .table_fields import TableField


_CONDITION = re.compile(r"\b(?:if|once|upon|after|before|during|whenever|when|until)\b", re.I)
_REASON = re.compile(r"\b(?:because|due to|owing to|caused by|as a result of|on account of)\s+\w", re.I)
_TENTATIVE = re.compile(r"\b(?:if|unless|might|could|subject to|possibly|potentially|pending|proposed|scheduled|"
                        r"may(?= [a-z])|plans? to|planned to|expected to|hopes? to|used to|formerly|previously)\b", re.I)
_WHERE = re.compile(r"(?i:\b(?:at|in|near|from|on|inside|within|outside|across)\s+(?:the\s+)?)"
                    r"([A-Z][^\W\d_]+(?:[- ][A-Z][^\W\d_]+){0,4}|"
                    r"(?i:(?:north|south|east|west)(?:east|west)?(?:ern)?\s+[^\W\d_]+))")
_FIELD = re.compile(r"^[^:]{1,60}:\s+\S")
_UNKNOWN = re.compile(r"\b(?:unknown|unconfirmed|unspecified|undisclosed|not (?:yet )?(?:known|confirmed|stated|given|specified))\b"
                      r"|:\s*(?:n/?a|tb[da]|pending|unavailable|not applicable)[.!]?\s*$", re.I)
_PRICE = terms("price cost")
_DIMENSIONS = terms(" ".join(_PHYSICAL))
_FREE = terms("free")
_ACTIVITIES = terms("function activity purpose operations capability")
_WEAK = terms("only also both latest current currently use used very all some now report according here")
_PRESENTATION = terms("offer provide charge include state feature list")
_MAX_REQUIREMENTS = 32
_MAX_COMPARISONS = 100_000


@dataclass(frozen=True)
class Part:
    text: str
    words: frozenset[str]
    identity: tuple[str, ...]
    temporal: bool
    condition: bool
    values: frozenset
    currency_label: frozenset[str] | None
    negative: bool
    reason: bool
    tentative: bool
    location: bool
    field: TableField | None = None
    record_subject: str = ""
    field_owner: tuple[str, ...] = ()
    current_read: bool = False

    @cached_property
    def measures(self):
        if self.field:
            # Only TableField.read can attest this boundary in a rendered
            # quote. An identifier ending in digits must not be joined to
            # the next cell as a thousands group or strip its integer part.
            value = self.field.value
            return answer_values(value, quantities(value))
        if self.window[0]:
            return answer_values(self.window[1], quantities(self.window[1]))
        return answer_values(self.text, self.values)

    @cached_property
    def magnitudes(self):
        return frozenset(canonical_quantity(unit, amount) for unit, amount in self.measures if unit)

    @cached_property
    def field_label(self):
        return terms(self.text.partition(":")[0]) if _FIELD.match(self.text) else frozenset()

    @cached_property
    def literal(self):
        """Preserve the actual owner, full property name and scalar compatibility."""
        if self.field:
            owner = ordered_subject(self.field.owner or self.field.label)
            label = self.field.label if self.field.owner else self.field.header
            value = self.field.value
        elif self.field_owner and self.field_label:
            owner = self.field_owner
            label, _, value = self.text.partition(":")
        else:
            return None
        label = normalized(label)
        compatible = None
        if units := scalar_units(label):
            value = value.strip().removesuffix(".")
            amounts = quantities(value) if NUMBER.fullmatch(value) else set()
            compatible = len(amounts) == 1 and next(iter(amounts))[0] in units
        return owner, ordered_subject(label), compatible

    def exact_property(self, facet):
        if self.literal is None or not facet.property_order or self.literal[0] != facet.subject_order:
            return False
        label = self.literal[1]
        if label == facet.property_order:
            return True
        # A live named document can supply the freshness qualifier only
        # for an exact, unqualified physical scalar with matching units.
        return (self.current_read and self.literal[2] is True and not facet.period
                and facet.auxiliary == "is" and len(label) == 1 and label[0] in _PHYSICAL
                and facet.property_order == ("current", *label))

    @cached_property
    def status(self):
        return declared_status(self.text)

    @cached_property
    def window(self):
        return observation_window(self.text)

    @cached_property
    def measured(self):
        if self.field:
            owner = ordered_subject(self.field.owner or self.field.label)
            label = self.field.label if self.field.owner else self.field.header
            return measured_field(owner, label, self.field.value)
        return measurement(self.window[1], self.measures, self.field_owner)

    @cached_property
    def rates(self):
        return rate_periods(self.text)

    def denies(self, facet):
        if facet.status and self.status:
            return self.status[1] != facet.status[1]
        return self.negative

    def about(self, facet, context):
        if facet.kind == "unresolved" or not facet.subject <= self.words | context:
            return False
        if facet.temporal:
            if not event_bound(self, facet):
                return False
        elif facet.subject_order and facet.kind == "detail" and facet.predicate:
            if facet.period is None or (facet.period and facet.period != self.window[0]):
                return False
            if facet.predicate & _DIMENSIONS:
                if self.window[0] != facet.period:
                    return False
                if facet.auxiliary or not facet.period:
                    if self.measured.past != (facet.auxiliary in {"did", "was", "were"}):
                        return False
            owner, requested = self.measured.owner, facet.subject_order
            if self.exact_property(facet) and not facet.predicate & _PRICE:
                # A multi-word label can also parse as an independent noun
                # phrase. Only the exact requested property of the exact
                # rendered owner may use the shorter label/value syntax.
                if self.literal[2] is False:
                    return False
                owner = requested
            if owner != requested:
                if facet.predicate & (_PRICE | _DIMENSIONS):
                    return False
                # A copula can follow a literal property ("plan rate is").
                # Only the requested field may follow the exact actor.
                if owner and (owner[:len(requested)] != requested
                              or terms(" ".join(owner[len(requested):])) != facet.predicate):
                    return False
        if not facet.subject <= self.words and self.field_label:
            # A field label can name a different entity under a page heading.
            # The parser keeps calendar precision separately from the
            # event predicate. That part of the label belongs to the field.
            extra = self.field_label - facet.predicate - facet.subject
            if facet.kind == "policy":
                extra -= RULE_NOUNS
            if extra and not (facet.temporal and extra <= terms(facet.kind)):
                return False
        if facet.kind == "proposition":
            return self.asserts(facet)
        if facet.kind == "policy":
            return True  # An explicit prohibition can also answer a request for the rule.
        requested_denial = "not" in facet.subject or "not" in facet.predicate
        return self.negative == requested_denial

    def answers(self, facet, context):
        if not self.about(facet, context):
            return False
        if facet.kind == "policy":
            return stated_policy(self.text, facet.subject, facet.predicate, context)
        if self.exact_property(facet) and self.literal[2] is True:
            return not (self.tentative or self.negative or facet.temporal)
        if self.field and not self.negative and not self.tentative:
            if facet.kind == "output":
                return self.field.output(facet)
            if facet.kind == "count" and self.field.instances(facet):
                return True
            if facet.predicate & _PRICE:
                return self.field.price(facet)
        required = facet.predicate - _PRICE
        if facet.predicate & _PRICE:
            required = price_terms(required, self.rates)
            if required is None:
                return False
        if facet.kind == "detail" and facet.subject_order and (dimensions := required & _DIMENSIONS):
            if self.tentative or facet.temporal or dimensions != terms(self.measured.dimension):
                return False
            required -= dimensions
        # event_bound has checked the complete predicate of a named
        # event, including past-tense forms that differ from the question.
        if not required <= self.words and not (facet.temporal and facet.subject and facet.predicate):
            return (facet.kind == "detail" and not (facet.temporal or facet.numeric or self.tentative)
                    and supplied_by(self.text, facet.subject, facet.predicate, context))
        if facet.kind == "reason" and (not self.reason or self.tentative):
            return False
        if facet.kind == "activity" and not self.activity(facet.subject):
            return False
        if facet.kind == "definition" and not (self.activity(facet.subject) or {"is", "are"} & set(self.identity)):
            return False
        if facet.kind == "location" and not self.location:
            return False
        if facet.temporal:
            if not (self.temporal or facet.conditional and self.condition):
                return False
            if not event_precision(self.text, facet.kind):
                return False
        if facet.kind == "count":
            return counted(self.text, self.measures, facet.predicate)
        if facet.predicate & _PRICE:
            # Currency elsewhere in a sentence could be an ancillary fee.
            # Accept a bare amount only if its label is the requested subject.
            bare = self.currency_label is not None and self.currency_label <= facet.subject
            return _FREE <= self.words or bool(
                (bare or self.words & _PRICE) and priced(self.text, self.measures, facet.subject, facet.subject_order))
        return not facet.numeric or bool(self.measures)

    @cached_property
    def ordered(self):
        return proposition(self.identity)

    def asserts(self, facet):
        """Reject altered units, tense, actors and merely hypothetical answers."""
        if self.tentative or not facet.amounts <= self.values:
            return False
        words = set(self.identity)
        if facet.auxiliary in {"is", "are", "do", "does", "can", "has", "have"} and words & {"will", "was", "were"}:
            return False
        if facet.auxiliary in {"is", "are", "was", "were", "will"} and facet.auxiliary not in words:
            if not (facet.status and facet.auxiliary in {"is", "are"} and words & {"remains", "remain", "stay", "stays"}):
                return False
        if facet.status or facet.auxiliary in {"did", "do", "does"}:
            # An intervening predicate can turn an action into a noun phrase.
            order = self.ordered
            if facet.status:
                if not self.status or self.status[0] != facet.status[0]:
                    return False
                order = proposition(facet.status[2] if w == self.status[2] else w for w in self.identity
                                    if w not in {"remains", "remain", "stay", "stays"})
            content = " ".join(w for w in order if w not in _WEAK or w in facet.subject)
            return " " + " ".join(facet.order) + " " in " " + content + " "
        observed = iter(self.ordered)
        return all(word in observed for word in facet.order)

    def activity(self, subject):
        """Require an action, not a bare description of the subject's appearance."""
        if self.words & _ACTIVITIES:
            return True
        pending = set(subject)
        for word in self.identity:
            if pending:
                pending.difference_update(terms(word))
            elif not word.endswith("ly"):
                return word == "can" or (word.endswith("s") and word not in {"is", "was", "has", "s"})
        return False


def attributed_event(text, events, destination, owners):
    """Resolve an omitted pronoun subject without rewriting the quoted text."""
    for facet in events:
        if not facet.predicate or not facet.predicate <= terms(text):
            continue
        for part in _parts(text):
            if not any(event_bound(part, replace(facet, subject=terms(destination),
                                                  subject_order=ordered_subject(owner)))
                       for owner in owners):
                return False
    return True


def _parts(text, field=None, record_subject="", field_owner=(), *, current_read=False):
    # Do not split at a period inside a parenthesized field qualifier.
    # The exact two-cell shape still has to pass the field-specific guard.
    clauses = [text] if field else (part for s in statements(join_initials(text)) for part in measured_clauses(s))
    for part in clauses:
        owner, record_subject = record_subject, ""
        if "?" in part or _UNKNOWN.search(part):
            continue
        values = frozenset(quantities(part)) if NUMBER.search(part) else frozenset()
        money = any(unit.split("/")[0] in MONEY for unit, _ in values)
        words = terms(part)
        if words:
            yield Part(part, words, tuple(TOKEN.findall(normalized(part))), event_time(part),
                       bool(_CONDITION.search(part)), values, terms(NUMBER.sub(" ", part)) if money else None,
                       bool(DENIAL.search(part) or NEGATION.search(part) or re.search(r"\b(?:never|no longer)\b", part, re.I)),
                       bool(_REASON.search(part)), bool(_TENTATIVE.search(part)),
                       any(not event_time(m[1]) for m in _WHERE.finditer(part)), field, owner,
                       field_owner if _FIELD.match(part) else (), current_read and text == part)


def _context(row):
    # A short visible label/value pair can omit its subject. The label
    # and answer still have to occur in the body. Never transfer a title
    # to unrelated prose, or infer a subject from a URL or query hint.
    if "table_header" in row or "table_owner" in row:
        # An absent or rejected table owner must not regain authority
        # through a neighboring heading or the page title.
        return frozenset()
    if (row.get("extraction_method") == "rendered_dom" and len(row["quote"]) <= 320
            and (row.get("row") or _FIELD.match(row["quote"]))):
        return terms(row.get("heading") or row.get("source_title") or "")
    return frozenset()


def passages(evidence, *, current=None):
    """Parse once per bounded evidence window, independent of the number of criteria."""
    result = {}
    for key, row in evidence.items():
        field = TableField.read(row)
        context = terms(field.owner) if field and field.owner else _context(row)
        subject = row.get("record_subject", "")
        owned = (subject and row.get("extraction_method") == "rendered_dom"
                 and subject == row.get("heading") and not row.get("row"))
        heading = ordered_subject(row.get("heading") or row.get("source_title") or "") if context else ()
        result[key] = context, tuple(_parts(row["quote"], field, subject if owned else "", heading,
                                            current_read=current is not None and current == key))
    return result


def facet_hits(facet, excerpts):
    required = rosters.expand(facet, (parts for _, parts in excerpts.values()), _MAX_REQUIREMENTS)
    covered = set()
    for need in required or ():
        hits = {key for key, (context, parts) in excerpts.items() if any(p.answers(need, context) for p in parts)}
        if not hits:
            return set()
        covered.update(hits)
    return covered


def answers_time(objective, claims):
    """Compatibility check for plain-text answers without observation context."""
    needed = [facet for facet in facets(objective) if facet.temporal]
    if not needed:
        return True
    parts = [part for item in claims for part in _parts(item["text"])]
    return all(any(part.answers(facet, frozenset()) for part in parts) for facet in needed)


def _pairs(claims, evidence, *, current=None):
    """Group each answer with only its approved citations, with no placeholder IDs."""
    cited = {key for claim in claims for key in claim.get("evidence_ids", []) if key in evidence}
    excerpts = passages({key: evidence[key] for key in cited}, current=current)
    for claim in claims:
        refs = set(claim.get("evidence_ids", []))
        if not refs or not refs <= excerpts.keys():
            continue
        direct = next((key for key in refs if evidence[key]["quote"] == claim["text"]), None)
        answers = excerpts[direct][1] if direct else tuple(_parts(claim["text"]))
        if answers:
            yield answers, [(key, *excerpts[key]) for key in sorted(refs)]


def _within_budget(pairs, obligations):
    comparisons = sum(len(answers) * sum(len(parts) for _, _, parts in citations)
                      for answers, citations in pairs)
    return comparisons * obligations <= _MAX_COMPARISONS


def _signature(part, subject):
    """Avoid counting another rendering of one stated value or benefit."""
    words = part.words - _WEAK
    core = words - _PRESENTATION
    if len(core - subject) >= 2:
        words = core
    return words, part.values


def _facts(subject, pairs):
    """At most one fact per claim and one use per supporting statement.

    Match within the same assertion, not across unrelated sentences in one
    quote. Prefer the strongest match before deduplication, so a repeated
    claim cannot switch to a weaker citation to increment the counter.
    """
    used, accepted, matches = set(), set(), set()
    for index, (answers, citations) in enumerate(pairs):
        best = None
        for _, context, parts in citations:
            for answer in answers:
                if not subject <= answer.words | context:
                    continue
                for part in parts:
                    if not subject <= part.words | context:
                        continue
                    overlap = (part.words & answer.words) - subject - _WEAK
                    if overlap:
                        score = (len(overlap), part.identity, answer.identity)
                        if best is None or score > best[0]:
                            best = (score, _signature(part, subject), _signature(answer, subject))
        if best:
            _, source, assertion = best
            if source not in used and assertion not in accepted:
                used.add(source)
                accepted.add(assertion)
                matches.add(index)
    return matches


def count_distinct(claims, evidence):
    pairs = list(_pairs(claims, evidence))
    return len(_facts(frozenset(), pairs)) if _within_budget(pairs, 1) else 0


def _separate(groups):
    """Match each minimum to its own claim without greedy topic-order errors."""
    owners = {}

    def assign(topic, seen):
        # Every slot within a topic has the same options. Visit that
        # group once per augmentation, bounding depth by the topic cap.
        if topic in seen:
            return False
        seen.add(topic)
        for claim in groups[topic][1]:
            if claim not in owners or assign(owners[claim], seen):
                owners[claim] = topic
                return True
        return False

    # Never loop over or allocate an array from an unbounded requested count.
    if sum(n for n, _ in groups) > len(set().union(*(matches for _, matches in groups))):
        return False
    return all(assign(topic, set()) for topic, (minimum, _) in enumerate(groups) for _ in range(minimum))


def _audit(limits, pairs):
    matches = [(item, _facts(terms(item.topic), pairs)) for item in limits]
    groups = [(item.minimum, ids) for item, ids in matches if item.topic]
    disjoint = len(groups) < 2 or any(n > len(ids) for n, ids in groups) or _separate(groups)
    for item, ids in matches:
        count = len(ids)
        gap = None
        if item.unresolved or (item.topic and not terms(item.topic)):
            gap = "unresolved_fact_scope"
        elif count < item.minimum:
            gap = "fact_count"
        elif item.maximum is not None and count > item.maximum:
            gap = "maximum_fact_count"
        elif item.topic and not disjoint:
            gap = "fact_allocation"
        yield {"topic": item.topic, "minimum": item.minimum, "maximum": item.maximum,
               "verified": count, "gap": gap}


def fact_audit(objective, criteria, claims, evidence):
    limits = fact_limits(dict.fromkeys((objective, *criteria)))
    if not limits:
        return []
    pairs = list(_pairs(claims, evidence))
    if len(limits) > _MAX_REQUIREMENTS or not _within_budget(pairs, len(limits)):
        return [{"topic": "", "minimum": 1, "maximum": None, "verified": 0, "gap": "coverage_limit"}]
    return list(_audit(limits, pairs))


def _origins(cited, evidence):
    """Group by real URL, registrable domain and reused text or declared links."""
    rows, sources = {}, {}
    for key in cited:
        row = evidence[key]
        url = row.get("url", "").split("#", 1)[0]
        if url and (group := domain_group(url)):
            rows[key] = {"quote": row["quote"], "source_id": url}
            sources[url] = {"url": url, "independence_group": group}
    return supporting_lineages(rows, rows, sources)


def _witnesses(facet, pairs, *, corroborate):
    """Match each claim to its own source. Topic words cannot corroborate themselves."""
    primary, answers = set(), defaultdict(set)
    for proposals, citations in pairs:
        for key, context, parts in citations:
            for proposal in proposals:
                if not proposal.about(facet, context):
                    continue
                direct = proposal.answers(facet, context)
                if not direct and not corroborate:
                    continue
                for part in parts:
                    if not part.about(facet, context):
                        continue
                    if (facet.kind == "detail" and facet.subject_order and facet.predicate & _DIMENSIONS
                            and not proposal.magnitudes & part.magnitudes):
                        continue
                    if facet.kind == "policy" and proposal.negative != part.negative:
                        continue
                    overlap = (proposal.words & part.words) - facet.subject - facet.predicate - _WEAK
                    if facet.kind == "proposition":
                        if part.denies(facet) != proposal.denies(facet):
                            continue
                    elif facet.kind == "output" and proposal.field and part.field == proposal.field:
                        # The name can share every word with the result
                        # ("center() Center..."). Agreement must include
                        # the entire signature and its literal description.
                        overlap = {proposal.field.label}
                    elif (not overlap and part.record_subject and facet.kind == "detail"
                          and not (facet.predicate or facet.numeric or facet.temporal or part.tentative)
                          and record_supported(proposal.text, [part.text], [part.record_subject])):
                        # The missing answer is the owner of this specific description.
                        # Never add a free-standing page heading to the evidence body.
                        overlap = {part.record_subject}
                    elif not overlap:
                        continue
                    if direct and part.answers(facet, context):
                        primary.add(key)
                        if not corroborate:
                            return primary, answers
                    if corroborate:
                        # Matching the unit alone cannot corroborate a different value.
                        if facet.kind == "proposition":
                            answers[("polarity", proposal.denies(facet))].add(key)
                        elif proposal.values or part.values:
                            if direct and part.answers(facet, context):
                                for value in ((proposal.values & part.values) if facet.temporal
                                              else (proposal.measures & part.measures)):
                                    answers[value].add(key)
                        else:
                            for term in overlap:
                                if len(term) >= 4:
                                    answers[term].add(key)
    return primary, answers


def _comparison_witness(facet, distinctive, part, context, row):
    """A shortened subject can only use its own observed label."""
    if part.field and part.field.owner and not facet.subject <= part.words and facet.subject != context:
        return False
    if not facet.subject <= part.words | context:
        if "table_header" in row or "table_owner" in row:
            return False
        if row.get("extraction_method") != "rendered_dom":
            return False
        # A leading noun may repeat the heading's head without its modifiers.
        # A conflicting modifier in the sentence cannot borrow that heading.
        words = part.ordered
        if not words or words[0] not in distinctive:
            return False
        context = terms(row.get("heading") or row.get("source_title") or "")
    return part.answers(facet, context)


def _compared(cells, pairs, evidence):
    """Require a joint assertion citing each requested subject and dimension."""
    subjects = {cell.subject for cell in cells}
    labels = {s: s.difference(*(other for other in subjects if other != s)) for s in subjects}
    if len(subjects) < 2 or not all(labels.values()):
        return False
    pending = set(cells)
    for proposals, citations in pairs:
        wording = set().union(*(p.words for p in proposals))
        mentioned = {subject for subject, label in labels.items() if label & wording}
        if len(mentioned) < 2:
            continue
        # An amount difference can convey a dimension without the literal
        # field label. Require two attributable values and the exact result.
        if len(citations) == 2 and any(cell.predicate - _PRICE for cell in pending):
            rows = [evidence[key] for key, _, _ in citations]
            if all(row.get("kind") != "structured" and "table_header" not in row
                   and "table_owner" not in row for row in rows):
                quotes = [row["quote"] for row in rows]
                measured = {(terms(item.subject), terms(item.dimension)) for proposal in proposals
                            for item in supported_dimensions(proposal.text, quotes)}
                pending = {cell for cell in pending if cell.temporal or cell.conditional
                           or (cell.subject, cell.predicate) not in measured}
        for cell in tuple(pending):
            label = labels[cell.subject]
            # A relative clause can state both sides without repeating
            # either operand. Direction and amount are checked separately.
            addressed = any(label & p.words and (p.answers(cell, cell.subject) or (
                cell.predicate and cell.predicate <= _PRICE and RELATION.search(p.text)
                and any(labels[s] & p.words for s in mentioned - {cell.subject})
            )) for p in proposals)
            if not addressed:
                continue
            for key, context, parts in citations:
                if any((part.words - cell.subject - cell.predicate - _WEAK)
                       and (cell.predicate or (part.words & wording) - cell.subject - _WEAK)
                       and _comparison_witness(cell, labels[cell.subject], part, context, evidence[key])
                       for part in parts):
                    pending.remove(cell)
                    break
        if not pending:
            return True
    return False


def coverage_gaps(objective, criteria, claims, evidence, *, lineages=None, audit=None, observations=None,
                  current=None):
    """Return stable missing-requirement codes without exposing user or source text."""
    instructions = dict.fromkeys((objective, *criteria))
    requirements = facets(objective)
    for criterion in criteria:
        if criterion != objective:
            requirements.extend(facets(criterion, context=requirements))
    requirements = list(dict.fromkeys(requirements))
    comparisons = comparison_facets(objective, criteria)
    ranking = order_request(objective)
    counts = fact_limits(instructions)
    sources = source_limit(instructions)
    if not (requirements or counts or sources or comparisons or ranking):
        return []
    obligations = len(requirements) + len(counts) + len(comparisons) + (len(ranking.subjects) if ranking else 0)
    if obligations > _MAX_REQUIREMENTS:
        return ["coverage_limit"]
    pairs = list(_pairs(claims, evidence, current=current))
    if not _within_budget(pairs, obligations):
        return ["coverage_limit"]
    if any(map(rosters.quantified, requirements)):
        excerpts = {key: parts for _, citations in pairs for key, _, parts in citations
                    if evidence[key].get("extraction_method") != "metadata"}
        # Uncited observations can invalidate a shorter list, never supply
        # a missing entry or stand in for the cited inventory.
        all_rows = observations if observations is not None else evidence
        if len(all_rows) > 200 or sum(len(row["quote"]) for row in all_rows.values()) > 1_000_000:
            return ["coverage_limit"]
        extra = {key: row for key, row in all_rows.items() if key not in excerpts and ":" in row["quote"]}
        complete = [*excerpts.values(), *(parts for _, parts in passages(extra).values())]
        resolved = []
        for requirement in requirements:
            expanded = rosters.expand(requirement, excerpts.values(), _MAX_REQUIREMENTS)
            if expanded is None:
                return ["coverage_limit"]
            if not expanded or extra and expanded != rosters.expand(requirement, complete, _MAX_REQUIREMENTS):
                return ["roster_scope"]
            obligations += len(expanded) - 1
            if obligations > _MAX_REQUIREMENTS or not _within_budget(pairs, obligations):
                return ["coverage_limit"]
            resolved.extend(expanded)
        requirements = resolved
    assessed = list(_audit(counts, pairs))
    if audit is not None:
        audit.extend(assessed)
    gaps = [item["gap"] for item in assessed if item["gap"]]
    if comparisons and not _compared(comparisons, pairs, evidence):
        gaps.append("comparison_scope")
    if ranking and not ordered(ranking, pairs, evidence):
        gaps.append("ranking_scope")
    if sources:
        cited = {key for _, citations in pairs for key, _, _ in citations}
        if lineages is None:
            lineages = _origins(cited, evidence)
        groups = {lineages[key] for key in cited if lineages.get(key)}
        if sources.unresolved or len(groups) < sources.minimum:
            gaps.append("source_count")
        if sources.maximum is not None and len(groups) > sources.maximum:
            gaps.append("maximum_source_count")
    corroborate = bool(sources and sources.minimum > 1)
    for facet in requirements:
        primary, answers = _witnesses(facet, pairs, corroborate=corroborate)
        if not primary:
            gaps.append("event_time" if facet.temporal else "question_focus")
        elif corroborate and not any(
                primary & keys and len({lineages[k] for k in keys if lineages.get(k)}) >= sources.minimum
                for keys in answers.values()):
            gaps.append("corroboration")
    return list(dict.fromkeys(gaps))

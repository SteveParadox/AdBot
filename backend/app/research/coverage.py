"""Bounded, statement-local vetoes for already reviewed claims.

Adapters validate source provenance and citations before calling these checks.
Only selected statements may discharge the immutable objective. A covered
topic is necessary for completion, never sufficient evidence of entailment.
"""
from collections import defaultdict
from dataclasses import dataclass
import re

from .integrity import MONEY, NUMBER, quantities
from .ranking import TOKEN, domain_group, supporting_lineages
from .requirements import fact_limits, facets, normalized, source_limit, terms
from .statements import statements


_TIME = re.compile(
    r"\b(?:[12]\d{3}|[01]?\d[.:][0-5]\d|2[0-3]:[0-5]\d|\d{1,2}\s*[ap]\.?m\.?|"
    r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|"
    r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?|weekdays?|weekends?|"
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may(?= \d)|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"tomorrow|today|yesterday|noon|midnight|daily|monthly|annually|weekly|"
    r"every (?:day|week|year|hour)|(?:next|this|last) (?:year|month|week))\b", re.I,
)
_CONDITION = re.compile(r"\b(?:if|once|upon|after|before|during|whenever|when|until)\b", re.I)
_FIELD = re.compile(r"^[^:]{1,60}:\s+\S")
_UNKNOWN = re.compile(r"\b(?:unknown|unconfirmed|unspecified|not (?:yet )?(?:available|known|confirmed|stated|given|specified))\b", re.I)
_PRICE = terms("price")
_WEAK = terms("only also both latest current currently use used very all some now report according here")


@dataclass(frozen=True)
class Part:
    words: frozenset[str]
    identity: tuple[str, ...]
    temporal: bool
    condition: bool
    numeric: bool
    money: bool

    def answers(self, facet, context):
        if not facet.subject <= (self.words | context) or not facet.predicate <= self.words:
            return False
        if facet.temporal and not (self.temporal or facet.conditional and self.condition):
            return False
        if facet.numeric and not self.numeric:
            return False
        if _PRICE <= facet.predicate and not (self.numeric or "fre" in self.words):
            return False
        return True


def _parts(text):
    for part in statements(text):
        if "?" in part or _UNKNOWN.search(part):
            continue
        numeric = bool(NUMBER.search(part))
        money = numeric and any(unit.split("/")[0] in MONEY for unit, _ in quantities(part))
        words = terms(part) | (_PRICE if money else set())
        if words:
            yield Part(words, tuple(TOKEN.findall(normalized(part))), bool(_TIME.search(part)),
                       bool(_CONDITION.search(part)), numeric, money)


def _context(row):
    # A short visible label/value pair can omit its subject. The label
    # and answer still have to occur in the body. Never transfer a title
    # to unrelated prose, or infer a subject from a URL or query hint.
    if (row.get("extraction_method") == "rendered_dom" and len(row["quote"]) <= 320
            and (row.get("row") or _FIELD.match(row["quote"]))):
        return terms(row.get("heading") or row.get("source_title") or "")
    return frozenset()


def passages(evidence):
    """Parse once per bounded evidence window, independent of the number of criteria."""
    return {key: (_context(row), tuple(_parts(row["quote"]))) for key, row in evidence.items()}


def facet_hits(facet, excerpts):
    return {key for key, (context, parts) in excerpts.items() if any(p.answers(facet, context) for p in parts)}


def _pairs(claims, evidence):
    """Group each answer with only its approved citations, with no placeholder IDs."""
    cited = {key for claim in claims for key in claim.get("evidence_ids", []) if key in evidence}
    excerpts = passages({key: evidence[key] for key in cited})
    for claim in claims:
        refs = set(claim.get("evidence_ids", []))
        if not refs or not refs <= excerpts.keys():
            continue
        answers = tuple(_parts(claim["text"]))
        if answers:
            yield answers, [(key, *excerpts[key]) for key in sorted(refs)]


def _count(subject, pairs):
    """At most one fact per claim and one use per supporting statement.

    Match within the same assertion, not across unrelated sentences in one
    quote. Prefer the strongest match before deduplication, so a repeated
    claim cannot switch to a weaker citation to increment the counter.
    """
    used, accepted = set(), set()
    for answers, citations in pairs:
        candidates = []
        for _, context, parts in citations:
            for answer in answers:
                if not subject <= answer.words | context:
                    continue
                for part in parts:
                    if not subject <= part.words | context:
                        continue
                    overlap = (part.words & answer.words) - subject - _WEAK
                    if overlap:
                        candidates.append((len(overlap), part.identity, answer.identity))
        if candidates:
            _, source, assertion = max(candidates)
            if source not in used and assertion not in accepted:
                used.add(source)
                accepted.add(assertion)
    return len(accepted)


def count_distinct(claims, evidence):
    return _count(frozenset(), _pairs(claims, evidence))


def _audit(limits, pairs):
    for item in limits:
        topic = terms(item.topic)
        count = _count(topic, pairs)
        gap = None
        if item.unresolved or (item.topic and not topic):
            gap = "unresolved_fact_scope"
        elif count < item.minimum:
            gap = "fact_count"
        elif item.maximum is not None and count > item.maximum:
            gap = "maximum_fact_count"
        yield {"topic": item.topic, "minimum": item.minimum, "maximum": item.maximum,
               "verified": count, "gap": gap}


def fact_audit(objective, criteria, claims, evidence):
    limits = fact_limits(dict.fromkeys((objective, *criteria)))
    return list(_audit(limits, list(_pairs(claims, evidence)))) if limits else []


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
                if not facet.subject <= proposal.words | context:
                    continue
                direct = proposal.answers(facet, context)
                if not direct and not corroborate:
                    continue
                for part in parts:
                    if not facet.subject <= part.words | context:
                        continue
                    overlap = (proposal.words & part.words) - facet.subject - facet.predicate - _WEAK
                    if not overlap:
                        continue
                    if direct and part.answers(facet, context):
                        primary.add(key)
                        if not corroborate:
                            return primary, answers
                    if corroborate:
                        for term in overlap:
                            if len(term) >= 4 or term.isdigit():
                                answers[term].add(key)
    return primary, answers


def coverage_gaps(objective, criteria, claims, evidence, *, lineages=None):
    """Return stable missing-requirement codes without exposing user or source text."""
    instructions = dict.fromkeys((objective, *criteria))
    requirements = facets(objective)
    for criterion in criteria:
        if criterion != objective:
            requirements.extend(facets(criterion, context=requirements))
    requirements = list(dict.fromkeys(requirements))
    counts = fact_limits(instructions)
    sources = source_limit(instructions)
    if not (requirements or counts or sources):
        return []
    if len(requirements) + len(counts) > 32:
        return ["coverage_limit"]
    pairs = list(_pairs(claims, evidence))
    gaps = [item["gap"] for item in _audit(counts, pairs) if item["gap"]]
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

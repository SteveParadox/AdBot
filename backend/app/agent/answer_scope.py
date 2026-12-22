"""Bind research observations and selected citations to the immutable objective.

Shared question and count checks operate on already reviewed statements.
The agent additionally requires named verification checks and durable steps.
"""

from ..research.coverage import answers_time, count_distinct, coverage_gaps, facet_hits, fact_audit, passages
from ..research.requirements import answer_required, fact_limits, facets, source_limit
from .source_scope import current_field
from .research import STOP, coverage, ranking_gap, research_terms


_FORMAT_WORDS = STOP | frozenset(
    "detail specific result answer provide information requested relevant stated requirement verify "
    "must include identify explain determine report evidence cite source link supported visible "
    "public correct complete clear accurately separately available official factual objective".split()
)


def answers_question(objective, claims):
    """Retain timing checks for answers outside the research adapter."""
    return answers_time(objective, claims)


def question_gaps(spec, checks, evidence, claims, *, records=None, memory=None):
    """Keep factual requests binding even outside the preferred research route.

    Workflow actions may have additional non-factual success checks. Only
    their question clauses are independently assessed here. A verifier's
    positive vote on the enclosing workflow cannot substitute for an answer.
    """
    from .deliverables import field_answer, projection_clauses

    objective = spec.get("objective", "")
    instructions = dict.fromkeys([objective, *spec.get("success_criteria", ())])
    projections = {}
    if records and (memory or {}).get("structured_capture"):
        for text in instructions:
            requests, remaining = projection_clauses(text)
            if requests:
                projections[text] = requests, remaining
    questions = [text for text in instructions if text in projections or answer_required(text)]
    if not questions:
        return [] if answers_question(objective, claims) else ["event_time"]
    cited = {key for claim in claims for key in claim.get("evidence_ids", ())}
    observations = {row["id"]: row for row in evidence}
    assigned = {check["criterion"]: set(check["evidence_ids"]) for check in checks
                if check.get("met") and check.get("criterion")}
    missing = []
    for question in questions:
        eligible = assigned.get(question, cited) & cited
        rows = {key: row for key, row in observations.items() if key in eligible}
        gaps = coverage_gaps(question, (), claims, rows, observations=observations)
        if question in projections:
            requests, remaining = projections[question]
            if not all(field_answer(request, rows, records, memory) for request in requests):
                gaps.append("field_scope")
            else:
                # Remove a field-only focus gap, keeping global time, quantity
                # and source checks. Prove the remaining facts separately.
                if "question_focus" in gaps:
                    gaps.remove("question_focus")
                if remaining:
                    gaps.extend(coverage_gaps(remaining, (), claims, rows, observations=observations))
        missing.extend(gaps)
    return list(dict.fromkeys(missing))


def _topics(text):
    return research_terms(text) - _FORMAT_WORDS


def distinguishing_terms(spec, criterion):
    """Separate explicit objectives without converting a rubric to a query."""
    rules = spec.get("success_criteria", ())
    if len(rules) < 2 or criterion not in rules:
        return set()
    focus = _topics(criterion) & _topics(spec["objective"])
    if not focus:
        return set()
    others = [_topics(rule) for rule in rules if rule != criterion]
    peers = [topic for topic in others if topic - focus]
    return focus.difference(*peers) if peers else set()


def _requested(spec, criterion):
    if criterion not in spec.get("success_criteria", ()):
        return []
    objective = spec.get("objective", "")
    return facets(criterion, context=facets(objective) if criterion != objective else ())


def _matching(requested, excerpts):
    groups = [facet_hits(facet, excerpts) for facet in requested]
    return set.union(*groups) if groups and all(groups) else set()


def _bounded(spec, criterion, rows, claims=None):
    """Test count and origin requirements on their own evidence subset."""
    if criterion not in spec.get("success_criteria", ()) or not (source_limit([criterion]) or fact_limits([criterion])):
        return None
    if claims is None:
        # Check only whether these observed excerpts can supply the requested
        # evidence. This discovery hint never grants a positive verdict, and
        # additional alternatives on the page need not appear in the answer.
        excerpts = [{"text": row["quote"], "evidence_ids": [key]} for key, row in rows.items()]
        gaps = coverage_gaps(criterion, (), excerpts, rows)
        return not set(gaps) - {"maximum_fact_count", "maximum_source_count"}
    return not coverage_gaps(criterion, (), claims, rows)


def observed_coverage(spec, evidence, entities, criteria):
    """Re-derive branch progress from present observations, including after resume."""
    progress = coverage(evidence, entities, criteria)
    rows = {row["id"]: row for row in evidence}
    topics, excerpts = {}, None
    for rule, candidates in progress["criteria"].items():
        requested = _requested(spec, rule)
        bounded = _bounded(spec, rule, rows)
        if bounded is not None:
            progress["criteria"][rule] = list(rows) if bounded else []
            continue
        if requested:
            # Morphological variants can answer the question even if the
            # discovery ranker missed them. A topical page alone cannot.
            if excerpts is None:
                excerpts = passages(rows)
            matching = _matching(requested, excerpts)
            progress["criteria"][rule] = [key for key in rows if key in matching]
            continue
        focus = distinguishing_terms(spec, rule)
        if not focus:
            continue
        for key in candidates:
            if key not in topics:
                topics[key] = _topics(rows[key]["quote"])
        progress["criteria"][rule] = [key for key in candidates if focus & topics[key]]
    return progress


def requirement_supported(spec, criterion, citations, evidence, claims=None, *, memory=None):
    """Check the criterion's own citations before any aggregate decision."""
    requested = _requested(spec, criterion)
    rows = {row["id"]: row for row in evidence if row["id"] in citations}
    bounded = _bounded(spec, criterion, rows, claims)
    if bounded is not None:
        return bounded
    if requested:
        return bool(_matching(requested, passages(rows, current=current_field(spec, memory, rows))))
    distinct = distinguishing_terms(spec, criterion)
    if not distinct:
        return True
    relevant = {key for key, row in rows.items() if distinct & _topics(row["quote"])}
    if not relevant:
        return False
    if claims is None:
        return True
    return any(relevant.intersection(claim["evidence_ids"]) and distinct & _topics(claim["text"]) for claim in claims)


def approved_claims(claims, checks, claim_checks):
    """Use exactly the citation subset accepted in the per-claim review."""
    approved = {c.criterion: set(c.evidence_ids) for c in checks if c.met}
    answer = []
    for number, claim in enumerate(claims, 1):
        row = claim.model_dump()
        label = f"Claim {number}: {claim.text}"
        if label in claim_checks:
            row["evidence_ids"] = [key for key in claim.evidence_ids if key in approved.get(label, ())]
        answer.append(row)
    return answer


def research_gaps(spec, checks, evidence, claims, *, memory=None):
    """Enforce both the whole objective and each named criterion.

    Only a selected assertion can fill a gap. A real but unselected quote
    cited by an optimistic objective check alone cannot count.
    """
    by_criterion = {check["criterion"]: set(check["evidence_ids"]) for check in checks if check.get("met") is True}
    rules = spec.get("success_criteria", ())
    citations = {key for item in claims for key in item.get("evidence_ids", [])}
    observations = {row["id"]: row for row in evidence}
    rows = {key: row for key, row in observations.items() if key in citations}
    objective = spec.get("objective", "")
    if len(rules) == 1 and rules[0] == objective:
        assigned = by_criterion.get(objective, set())
        if not assigned:
            return [objective]
        # The sole criterion is the full request. Evaluate once and report
        # the exact gap, using only the verified citation intersection.
        return coverage_gaps(objective, (), claims, {key: row for key, row in rows.items() if key in assigned},
                             observations=observations, current=current_field(spec, memory, rows))
    missing = [key for key in rules if key not in by_criterion
               or not requirement_supported(spec, key, by_criterion[key], rows.values(), claims)]
    if missing:
        return missing
    if ranking_gap(objective, rows.values()):
        return ["Rankings require cited descriptions of each alternative and support for the requested use"]
    return coverage_gaps(objective, rules, claims, rows, observations=observations)


def _observations(evidence, supported):
    rows = [row for row in evidence if row.get("id") in supported and row.get("step_id")]
    by_id = {row["id"]: row for row in rows}
    return by_id if len(by_id) == len(rows) else {}


def _fact_counts(objective, criteria, claims, evidence, supported):
    observations = _observations(evidence, supported)
    items = list(claims)
    audit = fact_audit(objective, criteria, items, observations)
    if len(audit) == 1:
        return audit[0]["verified"], audit
    distinct = count_distinct(items, observations)
    verified = min(distinct, sum(row["verified"] for row in audit)) if audit else distinct
    return verified, audit


def count_facts(objective, claims, evidence, supported):
    return _fact_counts(objective, (), claims, evidence, supported)[0]


def fact_verdict(quantity, objective, criteria, claims, evidence, supported):
    """Use the same per-topic and aggregate checks at completion and worker handoff."""
    from .outcomes import quantity_verdict

    count, audit = _fact_counts(objective, criteria, claims, evidence, supported)
    checked = quantity_verdict(quantity, dataset_size=count)
    checked["missing"].extend(dict.fromkeys(row["gap"] for row in audit if row["gap"]))
    if checked["missing"] and checked["outcome"] == "verified_complete":
        checked["outcome"] = "verified_partial"
    return checked

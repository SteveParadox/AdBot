"""Independent, read-only checks at the agent's publication boundary.

Only a frozen projection crosses into the local specialists. They cannot
delegate, dispatch a tool, see prompts or issue a positive completion verdict.
"""
import hashlib
import json
from dataclasses import asdict
from functools import partial
from threading import Lock
from types import MappingProxyType

from ..config import settings
from ..research.graph import Observations, cited_measurements, subject_supported
from ..research.integrity import quoted_support
from ..research.measurement_frame import name as subject_name, observed_heading
from ..research.operands import depends_on_operands, disputed_inputs
from ..research.statements import record_supported
from .coordination import VERSION, dispatch, reserve as reserve
from .field_review import FieldReview
from .research import comparison_number_supported
from .review_protocol import Assertion, Finding, Review, digest, publication, provenance


def analyze(assertions, excerpts, subjects, factual=True, checkpoint=None):
    """The analyst sees only the final cited subset, never unrelated numbers."""
    findings = []
    for item in assertions:
        if checkpoint:
            checkpoint()
        quotes = [excerpts[key] for key in item.references]
        supported = comparison_number_supported(item.text, quotes, subjects, headings=item.headings or None)
        if (not supported or not quoted_support(item.text, quotes)
                or not (subject_supported(item.text, quotes, factual=factual, subjects=subjects)
                        or (factual and record_supported(item.text, quotes, item.record_subjects)))):
            findings.append(Finding("analyst", item.number, "unsupported_detail", item.references))
    return findings


class _Counterevidence:
    """Build the deterministic index once, after admission, even for concurrent readers."""

    def __init__(self, observations, evidence=None, assertions=(), headings=None):
        self._rows = observations
        self._lock = Lock()
        self._index = None
        self._headings = headings
        self._fields = FieldReview(evidence or {}, assertions)

    def contrary(self, text, checkpoint, *, reference=None):
        with self._lock:
            if self._index is None:
                self._index = Observations({key: {"quote": quote} for key, quote in self._rows},
                                           checkpoint=checkpoint, headings=self._headings,
                                           field_measurement=self._fields.measurement)
        return self._index.contrary(text, reference=reference)

    def scoped(self, number, text, checkpoint):
        opposing = self.contrary(text, checkpoint)
        if not opposing and self._index.quoted:
            with self._lock:
                opposing.update(dict.fromkeys(self._index.quoted_conflict(text, checkpoint), "different_value"))
        opposing = self._fields.reconcile(number, text, opposing, checkpoint)
        if not opposing:
            # Keep full source identity when comparing a selected short
            # field to an explicit predicate elsewhere in the evidence.
            for key in self._fields.references.get(number, ()):
                if amount := self._fields.measurement(key):
                    opposing.update(self._index.contrary_measurement(amount))
                    if opposing:
                        break
        return opposing


def challenge(statements, observations, checkpoint=None):
    """The critic sees counterevidence even when the answer omitted it."""
    index = observations if isinstance(observations, _Counterevidence) else _Counterevidence(tuple(observations))
    findings = []
    for number, text in statements:
        if checkpoint:
            checkpoint()
        contrary = index.scoped(number, text, checkpoint)
        if contrary:
            findings.append(Finding("critic", number, "conflicting_observation", tuple(contrary)))
    return findings


def investigate(assertions, excerpts, index, checkpoint=None):
    """Search for disputes phrased like the source instead of the answer."""
    findings = []
    # Reuse the split and measurement parse across claims. Keep this cache
    # strictly within the frozen, bounded observation set for this review.
    sources = {}
    for item in assertions:
        if checkpoint:
            checkpoint()
        contrary = {}
        citations = ((ref, excerpts[ref]) for ref in item.references)
        for part in cited_measurements(item.text, citations, sources, checkpoint):
            # Standalone textual indexes have no rendered field context.
            contrary.update(index.scoped(item.number, part, checkpoint) if isinstance(index, _Counterevidence)
                            else index.contrary(part, checkpoint))
            if len(contrary) >= 20:
                break
        if contrary:
            # One bounded finding per claim even with duplicate citations.
            findings.append(Finding("researcher", item.number, "disputed_attribution", tuple(contrary)[:20]))
    return findings


def reconcile_operands(dependencies, excerpts, contrary, checkpoint=None):
    """The original operands and an index query suffice, without a proposed conclusion."""
    findings, cache = [], {}
    query = partial(contrary, checkpoint=checkpoint)
    for number, references in dependencies:
        conflicts = disputed_inputs(references, excerpts, query, cache, checkpoint)
        if conflicts:
            findings.append(Finding("reconciler", number, "disputed_operand", tuple(conflicts)))
    return findings


def _feedback(findings):
    # Keep every specialist report in the receipt. A second view of the
    # same opposing observation gives the planner no additional evidence.
    specific = {(issue.claim, frozenset(issue.evidence)) for issue in findings
                if issue.role in {"researcher", "reconciler"}}
    return [f"{issue.problem} for claim {issue.claim}" for issue in findings
            if issue.role != "critic" or (issue.claim, frozenset(issue.evidence)) not in specific]


def delegate_review(assertions, observations, enabled=True):
    # Small submissions pay more for coordination than for both checks.
    # Retain the same checks in either path. No child can authorize execution.
    return enabled and bool(assertions) and (len(assertions) > 1 or len(observations) > 2
                                 or sum(len(text) for _, text in observations) > 4096)


def _current(rows, evidence):
    return len(rows) == len(evidence) and {row["id"]: row for row in rows} == evidence


async def review(runner, claims, verification, claim_checks, evidence, subjects=()):
    """Reconcile the verifier with objective citations and independent vetoes."""
    runner.memory["claim_review"] = {"version": VERSION, "mode": "pending", "vetoes": 1}
    runner.memory["review_stamp"] = "pending"
    if (len(claims) > 30 or len(evidence) > 200 or sum(len(row["quote"]) for row in evidence.values()) > 1_000_000
            or any(type(key) is not str or row.get("id", key) != key for key, row in evidence.items())):
        raise ValueError("Evidence exceeds bounded review capacity or has an invalid identity")
    checked = {row.criterion: row for row in verification.checks if row.met}
    supported = {key for row in checked.values() for key in row.evidence_ids}
    names = frozenset(subject_name(item) for item in subjects)
    headings = {key: observed_heading(row, names) for key, row in evidence.items()} if names else {}
    assertions, findings = [], []
    for number, claim in enumerate(claims, 1):
        name = f"Claim {number}: {claim.text}"
        if name in claim_checks:
            if name not in checked:
                continue  # Standard verifier contract already records this failure.
            refs = tuple(dict.fromkeys(checked[name].evidence_ids))
        else:
            # Only verbatim excerpts may use an objective check as their proof.
            refs = tuple(key for key in dict.fromkeys(claim.evidence_ids) if key in supported and key in evidence
                         and " ".join(evidence[key]["quote"].split()) == " ".join(claim.text.split()))
        if not refs or not set(refs) <= set(claim.evidence_ids) & evidence.keys():
            findings.append(Finding("verifier", number, "unverified_citation", ()))
            continue
        records = tuple(evidence[key].get("record_subject") or "" for key in refs)
        if any(value and (type(value) is not str or len(value) > 160 or value != evidence[key].get("heading")
                          or evidence[key].get("extraction_method") != "rendered_dom")
               for key, value in zip(refs, records, strict=True)):
            raise ValueError("Record subject is inconsistent with its observed heading")
        owners = tuple(headings[key] for key in refs) if headings else ()
        assertions.append(Assertion(number, claim.text, refs, records if any(records) else (), owners))

    assertions = tuple(assertions)
    observations = tuple((key, row["quote"]) for key, row in evidence.items())
    parallel = hasattr(runner, "token") and delegate_review(assertions, observations, settings().agent_parallel_review)
    factual = bool(getattr(runner, "research_mode", False))
    receipt = {"version": VERSION, "mode": "paired" if parallel else "inline",
               "assertions": len(assertions), "observations": len(observations)}
    if assertions:
        attached = bool(runner.memory.get("evidence"))
        if attached and not _current(runner.memory["evidence"], evidence):
            raise ValueError("Review evidence changed before verification")
        assignment = Review(assertions, observations, tuple(subjects), factual)
        binding = assignment.binding(claims, verification, evidence)
        excerpts = MappingProxyType({key: evidence[key]["quote"] for item in assertions for key in item.references})
        statements = tuple((item.number, item.text) for item in assertions)
        counterevidence = _Counterevidence(observations, evidence, assertions,
                                          headings if any(headings.values()) else None)
        calls = {"analyst": partial(analyze, assertions, excerpts, tuple(subjects), factual),
                 "critic": partial(challenge, statements, counterevidence)}
        dependent = dict(assignment.operands)
        if "researcher" in assignment.roles:
            ordinary = tuple(item for item in assertions if item.number not in dependent)
            selected = MappingProxyType({k: excerpts[k] for item in ordinary for k in item.references})
            calls["researcher"] = partial(investigate, ordinary, selected, counterevidence)
        if dependent:
            inputs = MappingProxyType({key: excerpts[key] for refs in dependent.values() for key in refs})
            calls["reconciler"] = partial(reconcile_operands, assignment.operands, inputs, counterevidence.contrary)
        reports, usage = await dispatch(runner, assignment, binding, calls, parallel=parallel)
        if (assignment.binding(claims, verification, evidence) != binding
                or (attached and not _current(runner.memory.get("evidence", []), evidence))):
            raise ValueError("Review inputs changed during verification")
        receipt.update(usage)
        receipt["roles"] = list(assignment.roles)
        for role in assignment.roles:
            findings.extend(assignment.decode(role, reports[role]))
    receipt["publication"] = publication(((item.text, item.references) for item in assertions), evidence)
    receipt["verifier"] = digest(verification.model_dump())
    # A fabricated assertion contradicting its sole citation does not make
    # the source disputed. Require two different observed statements.
    unsupported = {item.claim for item in findings if item.role == "analyst"}
    if any(item.role in {"critic", "researcher", "reconciler"} and item.claim not in unsupported for item in findings):
        # A general objective verdict cannot overrule a specific contradiction.
        # Invalidate earlier positive summaries, keeping the original observations.
        runner.memory.pop("research_partial", None)
        for row in verification.checks:
            row.met = False
        receipt["disputed"] = True
    receipt["findings"] = [asdict(item) for item in findings][:12]
    receipt["vetoes"] = len(findings)
    runner.memory["claim_review"] = receipt
    runner.memory["review_stamp"] = digest(receipt)
    for issue in findings:
        name = f"Claim {issue.claim}: {claims[issue.claim - 1].text}"
        if name in checked:
            checked[name].met = False
    return _feedback(findings)


def completion_digest(result):
    """Bind only authoritative output, excluding display traces and later skill projections."""
    payload = {key: result.get(key) for key in (
        "claims", "evidence", "verification", "artifact", "structured_records", "partial", "directory"
    )}
    if "report" in result:
        payload["report"] = result["report"]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def publishable(result, memory, *, require_receipt=False, assisted_projection=False):
    """Reconcile worker completion with the latest durable task snapshot."""
    try:
        if require_receipt or "completion_digest" in memory:
            if memory.get("completion_digest") != completion_digest(result):
                return False
        return _confirmed(result, memory, assisted_projection=assisted_projection and not require_receipt)
    except (TypeError, ValueError, KeyError, AttributeError, IndexError):
        # Incomplete and incompatible legacy snapshots cannot promote skills.
        return False


def _recheck_legacy(claims, stored, *, verbatim_only):
    """Old receipts have no input digest. Check their present evidence anew."""
    if (len(claims) > 30 or len(stored) > 200 or sum(len(row["quote"]) for row in stored.values()) > 1_000_000):
        return False
    assertions = []
    for number, item in enumerate(claims, 1):
        refs = tuple(item["evidence_ids"])
        if not 1 <= len(refs) <= 20 or not set(refs) <= stored.keys() or not 1 <= len(item["text"]) <= 2000:
            return False
        if verbatim_only and (len(refs) != 1
                              or " ".join(item["text"].split()) != " ".join(stored[refs[0]]["quote"].split())):
            return False
        assertions.append(Assertion(number, item["text"], refs))
    observations = tuple((key, row["quote"]) for key, row in stored.items())
    counterevidence = _Counterevidence(observations, stored, assertions)
    excerpts = {ref: stored[ref]["quote"] for item in assertions for ref in item.references}
    assignment = Review(tuple(assertions), observations, (), True)
    return (not analyze(assertions, excerpts, ())
            and not challenge(((item.number, item.text) for item in assertions), counterevidence)
            and not investigate(assertions, excerpts, counterevidence)
            and not reconcile_operands(assignment.operands, excerpts, counterevidence.contrary))


def _reviewed(claims, memory, stored, verification):
    review = memory.get("claim_review")
    if "review_stamp" not in memory and "claim_review" not in memory:
        return not claims or _recheck_legacy(claims, stored, verbatim_only=True)
    if (not isinstance(review, dict) or review.get("assertions") != len(claims) or review.get("vetoes") != 0
            or review.get("findings") != [] or review.get("disputed") or review.get("mode") not in {"paired", "inline"}):
        return False
    if type(review.get("version")) is not int:
        return False
    if review["version"] == 1 and "review_stamp" not in memory:
        return (review.get("observations") == len(stored)
                and _recheck_legacy(claims, stored, verbatim_only=False))
    if len(stored) > 2 and "reconciler" not in review.get("roles", []):
        quotes = {key: row["quote"] for key, row in stored.items()}
        if any(depends_on_operands(c["text"], tuple(dict.fromkeys(c["evidence_ids"])), quotes) for c in claims):
            return False
    return (review.get("version") == VERSION and memory.get("review_stamp") == digest(review)
            and review.get("verifier") == digest(verification)
            and review.get("publication") == publication(
                ((claim["text"], claim["evidence_ids"]) for claim in claims), stored))


def _confirmed(result, memory, *, assisted_projection=False):
    if not isinstance(result, dict) or result.get("partial"):
        return False
    verification = result.get("verification") or {}
    if verification.get("complete") is not True:
        return False
    planning = memory.get("planning") or {}
    nodes = planning.get("plan", {}).get("subtasks", [])
    if (not nodes or not any(node.get("kind") == "verify" for node in nodes)
            or any(node.get("status") != "completed" for node in nodes)):
        return False
    claims, evidence = result.get("claims"), result.get("evidence")
    if not isinstance(claims, list) or not isinstance(evidence, list):
        return False
    observed = {row["id"] for row in evidence if row.get("id") and row.get("url") and row.get("quote")}
    if len(observed) != len(evidence):
        return False
    questions = planning.get("specification", {})
    if ("report" in result or "report_capture" in memory or planning.get("route") == "report"):
        from .report_language import after_verified_rows
        from .report_review import publishable as reviewed_report

        if not reviewed_report(result, memory):
            return False
        # Reconstructed row conditions and requested links have their own
        # proofs. Preserve separate questions and all other checks.
        questions = after_verified_rows(questions)
    if "directory" in result:
        from .directory import directory_result

        # Rebuild the coverage decision from the checkpointed inventory.
        inventory = memory.get("directory") or {}
        expected = (memory.get("execution_route") or {}).get("entity")
        if expected and inventory.get("entity") != expected:
            return False
        objective = questions.get("objective")
        if inventory.get("entity", "").startswith(("semantic:", "literal:")):
            if not objective or inventory.get("objective") != objective:
                return False
        current = directory_result(inventory)
        return (current["verification"]["complete"] and claims == current["claims"]
                and evidence == current["evidence"] and result["directory"] == current["directory"])
    if not claims and not result.get("structured_records"):
        return False
    if result.get("structured_records"):
        from .qualification import consistent

        if not consistent(planning.get("specification", {}).get("objective", ""), memory, result):
            return False
    stored = {row["id"]: row for row in memory.get("evidence", [])}
    if len(stored) != len(memory.get("evidence", [])):
        return False
    if any(not row.get("step_id") or row["id"] not in stored or
           provenance(stored[row["id"]]) != provenance(row) for row in evidence):
        return False
    if not _reviewed(claims, memory, stored, verification):
        return False
    from .answer_scope import question_gaps, research_gaps
    from .source_scope import supported as source_supported

    if not source_supported(planning.get("specification", {}), memory, evidence):
        return False

    checks = verification.get("checks") or []
    if not checks or any(c.get("met") is not True or not c.get("evidence_ids")
                         or not set(c["evidence_ids"]) <= observed for c in checks):
        return False
    # Some older assisted captures stored the plan but had no explicit
    # acceptance criteria. One unnamed check can support presentation of
    # their existing rows only, never a new publication or a learned action.
    legacy_rows = (assisted_projection and not claims and result.get("structured_records")
                   and planning.get("route") == "enumeration"
                   and planning.get("specification", {}).get("success_criteria") == []
                   and not {"claim_review", "review_stamp", "completion_digest"}.intersection(memory))
    if (len(checks) != 1 or "criterion" in checks[0] or "review_stamp" in memory
            or "specification" in planning and not legacy_rows) and (
            len({c["criterion"] for c in checks}) != len(checks) or any(not c["criterion"].strip() for c in checks)):
        return False
    if "research_requirements" in planning or planning.get("route") in {"research", "informational", "comparison"}:
        if research_gaps(planning["specification"], checks, stored.values(), claims, memory=memory):
            return False
    elif planning.get("route") != "enumeration" and question_gaps(
            questions, checks, stored.values(), claims,
            records=result.get("structured_records"), memory=memory):
        return False
    supported = {key for c in checks for key in c["evidence_ids"]}
    for index, claim in enumerate(claims, 1):
        refs = set(claim["evidence_ids"])
        if not refs or not refs <= supported:
            return False
        if len(refs) == 1 and " ".join(claim["text"].split()) == " ".join(stored[next(iter(refs))]["quote"].split()):
            continue
        label = f"Claim {index}: {claim['text']}"
        if not any(check.get("criterion") == label and set(check["evidence_ids"]) == refs for check in checks):
            return False
    return (all(stored[key].get("verification_status") == "verified" for key in supported)
            and not (memory.get("claim_review") or {}).get("vetoes"))

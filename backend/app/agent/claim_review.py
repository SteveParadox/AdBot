"""Independent, read-only checks at the agent's publication boundary.

Only a frozen projection crosses into the two local specialists. They cannot
delegate, dispatch a tool, see prompts or issue a positive completion verdict.
"""
import asyncio
import hashlib
import json
from dataclasses import asdict, dataclass
import time

from ..concurrency import database_call
from ..db import AgentTask, transaction
from ..jobs import owned_job
from ..research.graph import Observations, subject_supported
from ..research.integrity import quoted_support
from .research import comparison_number_supported


@dataclass(frozen=True, slots=True)
class Assertion:
    number: int
    text: str
    references: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Finding:
    role: str
    claim: int
    problem: str
    evidence: tuple[str, ...]


def analyze(assertions, excerpts, subjects):
    """The analyst sees only the final cited subset, never unrelated numbers."""
    findings = []
    for item in assertions:
        quotes = [excerpts[key] for key in item.references]
        supported = comparison_number_supported(item.text, quotes, subjects)
        if not supported or not quoted_support(item.text, quotes) or not subject_supported(item.text, quotes):
            findings.append(Finding("analyst", item.number, "unsupported_detail", item.references))
    return findings


def challenge(statements, observations):
    """The critic sees counterevidence even when the answer omitted it."""
    index = Observations({key: {"quote": quote} for key, quote in observations})
    findings = []
    for number, text in statements:
        contrary = index.contrary(text)
        if contrary:
            findings.append(Finding("critic", number, "conflicting_observation", tuple(contrary)))
    return findings


def reserve(job_id, token):
    """Debit both specialists in one fenced transaction, even on interruption."""
    with transaction() as session:
        job = owned_job(session, job_id, token, write=True)
        if job.cancel_requested:
            raise asyncio.CancelledError
        task = session.get(AgentTask, job.id)
        budget = task.memory["adaptive_budget"]
        if budget["deadline"] <= time.time():
            raise TimeoutError("Independent review deadline exhausted")
        if job.status == "paused" or job.pause_requested or task.pending_step_id is not None:
            return None
        if job.status not in {"running", "waiting_user"}:
            raise ValueError("Review requires an active task")
        maximum = 2 * min(20, budget["max_steps"], task.options["max_steps"])
        used = job.execution_state.get("review_units", 0)
        if type(used) is not int or used < 0 or used + 2 > maximum:
            raise ValueError("Independent review budget exhausted")
        job.execution_state = {**job.execution_state, "review_units": used + 2}
        return used + 2, maximum


def delegate_review(assertions, observations):
    # Small submissions pay more for coordination than for both checks.
    # Retain the same checks in either path. No child can authorize execution.
    return bool(assertions) and (len(assertions) > 1 or len(observations) > 2
                                 or sum(len(text) for _, text in observations) > 4096)


async def review(runner, claims, verification, claim_checks, evidence, subjects=()):
    """Reconcile the verifier with objective citations and independent vetoes."""
    checked = {row.criterion: row for row in verification.checks if row.met}
    supported = {key for row in checked.values() for key in row.evidence_ids}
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
        assertions.append(Assertion(number, claim.text, refs))

    # Task limits are 30 claims and up to 200 evidence rows. Reject overflow
    # instead of silently losing possible contradictions during compaction.
    if len(evidence) > 200 or sum(len(row["quote"]) for row in evidence.values()) > 1_000_000:
        raise ValueError("Evidence exceeds bounded review capacity")
    assertions = tuple(assertions)
    excerpts = {key: evidence[key]["quote"] for item in assertions for key in item.references}
    statements = tuple((item.number, item.text) for item in assertions)
    observations = tuple((key, row["quote"]) for key, row in evidence.items())
    parallel = hasattr(runner, "token") and delegate_review(assertions, observations)
    receipt = {"version": 1, "mode": "paired" if parallel else "inline",
               "assertions": len(assertions), "observations": len(observations)}
    if parallel:
        async with asyncio.timeout(max(0, runner.deadline - time.time())):
            while True:
                await runner.gate.wait()
                if admission := await database_call(reserve, runner.id, runner.token):
                    break
                await asyncio.sleep(0.25)
        receipt.update(used=admission[0], maximum=admission[1])
        # Reuse the worker's bounded pool. No clients or mutable task state cross threads.
        results = await asyncio.gather(
            database_call(analyze, assertions, excerpts, tuple(subjects)),
            database_call(challenge, statements, observations),
        )
        for group in results:
            findings.extend(group)
    elif assertions:
        findings.extend(analyze(assertions, excerpts, tuple(subjects)))
        findings.extend(challenge(statements, observations))
    # A fabricated assertion contradicting its sole citation does not make
    # the source disputed. Require two different observed statements.
    unsupported = {item.claim for item in findings if item.role == "analyst"}
    if any(item.problem == "conflicting_observation" and item.claim not in unsupported for item in findings):
        # A general objective verdict cannot overrule a specific contradiction.
        # Invalidate earlier positive summaries, keeping the original observations.
        runner.memory.pop("research_partial", None)
        for row in verification.checks:
            row.met = False
        receipt["disputed"] = True
    receipt["findings"] = [asdict(item) for item in findings][:12]
    receipt["vetoes"] = len(findings)
    runner.memory["claim_review"] = receipt
    for issue in findings:
        name = f"Claim {issue.claim}: {claims[issue.claim - 1].text}"
        if name in checked:
            checked[name].met = False
    return [f"{issue.problem} for claim {issue.claim}" for issue in findings]


def completion_digest(result):
    """Bind only authoritative output, excluding display traces and later skill projections."""
    payload = {key: result.get(key) for key in (
        "claims", "evidence", "verification", "artifact", "structured_records", "partial", "directory"
    )}
    if "report" in result:
        payload["report"] = result["report"]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def publishable(result, memory, *, require_receipt=False):
    """Reconcile worker completion with the latest durable task snapshot."""
    try:
        if require_receipt or "completion_digest" in memory:
            if memory.get("completion_digest") != completion_digest(result):
                return False
        return _confirmed(result, memory)
    except (TypeError, ValueError, KeyError, AttributeError, IndexError):
        # Incomplete and incompatible legacy snapshots cannot promote skills.
        return False


def _confirmed(result, memory):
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
    if ("report" in result or "report_capture" in memory or planning.get("route") == "report"):
        from .report_review import publishable as reviewed_report

        if not reviewed_report(result, memory):
            return False
    if "directory" in result:
        from .directory import directory_result

        # Rebuild the coverage decision from the checkpointed inventory.
        current = directory_result(memory.get("directory") or {})
        return (current["verification"]["complete"] and claims == current["claims"]
                and evidence == current["evidence"] and result["directory"] == current["directory"])
    if not claims and not result.get("structured_records"):
        return False
    stored = {row["id"]: row for row in memory.get("evidence", [])}
    if len(stored) != len(memory.get("evidence", [])):
        return False
    if any(not row.get("step_id") or row["id"] not in stored or any(
        stored[row["id"]].get(key) != row.get(key) for key in ("step_id", "url", "quote")
    ) for row in evidence):
        return False
    checks = verification.get("checks") or []
    if not checks or any(c.get("met") is not True or not c.get("evidence_ids")
                         or not set(c["evidence_ids"]) <= observed for c in checks):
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

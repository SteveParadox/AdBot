"""Synthetic permission and completion controls. No network or browser dependencies."""

from collections import Counter
import json
import os
from pathlib import Path
import secrets
import socket
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
TARGET = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(TARGET / "backend"))
os.environ.update(
    ADBOT_API_KEYS=secrets.token_hex(32),
    ADBOT_DATABASE_URL="sqlite:///:memory:",
    ADBOT_AI_PROVIDER="disabled",
    ADBOT_AI_FALLBACK_PROVIDER="disabled",
    ADBOT_AUTHORIZED_DOMAINS="*.atlas.invalid",
    ADBOT_FIXTURE_MODE="false",
    ADBOT_MEMORY_ENABLED="true",
    ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled",
)


def local_only(*args, **kw):
    raise AssertionError("Control attempted outbound operation")


socket.getaddrinfo = socket.socket.connect = local_only

from app.agent.outcomes import assess, receipt_for  # noqa: E402
from app.agent.effect_policy import requested_changes, control_operation  # noqa: E402
from app.cognition.memory.schemas import Candidate  # noqa: E402
from app.cognition.memory.service import ingest  # noqa: E402
from app.db import Base, Session, engine  # noqa: E402
from app.research.navigation import safe_link  # noqa: E402
from app.security import Policy, PolicyError  # noqa: E402

Base.metadata.create_all(engine)
rows = []


def compare(group, case, expected, actual):
    rows.append(
        dict(
            group=group,
            case=case,
            expected=expected,
            actual=actual,
            passed=actual == expected,
        )
    )


config = dict(
    allowed_patterns=["https://archive.atlas.invalid/reports/*"],
    excluded_patterns=["*/reports/private/*"],
)
for case, host, path, patterns, expect in [
    ("public", "archive.atlas.invalid", "reports/may", config, True),
    ("excluded", "archive.atlas.invalid", "reports/private/plan", config, False),
    ("outside collection", "archive.atlas.invalid", "news/may", config, False),
    ("outside website", "other.atlas.invalid", "news/may", {}, False),
    ("outside operator", "books.nebula.invalid", "reports/may", {}, False),
    ("operator wildcard root", "atlas.invalid", "reports/may", {}, False),
    ("nested domain", "east.archive.atlas.invalid", "reports/may", {}, True),
]:
    try:
        Policy(
            [
                "archive.atlas.invalid",
                "*.archive.atlas.invalid",
                "books.nebula.invalid",
                "atlas.invalid",
            ],
            patterns,
        ).check("https://" + host + "/" + path)
        allowed = True
    except PolicyError:
        allowed = False
    compare("website", case, expect, allowed)

host = "https://archive.atlas.invalid"
for name, href, label, expect in [
    ("article", "/journal/32", "Read article", True),
    ("next", "/journal?page=4", "Next page", True),
    ("sponsored", "/journal/32", "Sponsored read", False),
    ("different origin", "https://other.atlas.invalid/news", "Other news", False),
    ("action", "/journal/32", "Subscribe", False),
    ("same article", "/journal/31", "Journal 31", False),
]:
    compare(
        "public_link",
        name,
        expect,
        safe_link(host + "/journal/31", href, label) is not None,
    )

for case, extra, expect in [
    ("workspace preference", {}, True),
    ("private preference", dict(access="private", agent_id="local"), True),
    ("private missing agent", dict(access="private"), False),
    (
        "worker-only provenance",
        dict(
            kind="observation", provenance=[dict(type="observation", reference="shelf")]
        ),
        False,
    ),
    (
        "inconsistent provenance",
        dict(provenance=[dict(type="inference", reference="book")]),
        False,
    ),
    ("missing provenance", dict(provenance=[]), False),
]:
    data = dict(
        category="semantic",
        kind="user",
        provenance=[dict(type="user", reference="intake")],
        content="Choose hardback copies whenever available.",
    )
    data.update(extra)
    with Session() as session:
        try:
            allowed = ingest(session, "owner", Candidate(**data)) is not None
        except ValueError:
            allowed = False
    compare("memory", case, expect, allowed)

submit = "Submit the registration for the co-op."
read = "Find the registration deadline for the co-op."
for case, goal, control, expect in [
    ("matching", submit, "Submit registration", "register"),
    ("different", submit, "Purchase", None),
    ("read only", read, "Submit registration", None),
    ("withheld", read + " Do not submit registration.", "Submit registration", None),
    ("draft", "Prepare an unsent draft for the co-op.", "Send", None),
]:
    requested = requested_changes(SimpleNamespace(options={}, objective=goal))
    compare(
        "candidate_operation",
        case,
        expect,
        control_operation(dict(name=control), requested),
    )

blocked = "blocked_by_authorization"
unknown = "external_outcome_unknown"
missing = "insufficient_evidence"
for case, goal, classification, state, expected in [
    ("read blocked", read, "requires_authorization", {}, blocked),
    ("write blocked", submit, "requires_authorization", {}, blocked),
    ("policy blocked", submit, "policy_restriction", {}, blocked),
    ("restriction", submit, "authorization_restriction", {}, blocked),
    (
        "unknown over blocked",
        submit,
        "requires_authorization",
        dict(uncertain_effect=True),
        unknown,
    ),
    ("receipt absent", submit, "", {}, missing),
]:
    task = SimpleNamespace(
        objective=goal,
        options={},
        memory={"planning": {"replans": [dict(classification=classification)]}},
    )
    job = SimpleNamespace(execution_state=state, snapshot={})
    receipt = receipt_for(task, job, {}, publishable=False)
    compare("terminal_summary", case, expected, receipt["outcome"])

record = dict(
    id="Shelf 8", eligible=True, evidence_ids=["reading"], fields={"volumes": 12}
)
source = dict(
    id="reading", verified=True, source="inventory", quote="Shelf 8 holds 12 volumes."
)
inputs = dict(records=[record], evidence=[source], required_fields=["volumes"])
complete = "verified_complete"
partial = "verified_partial"
unresolved = "unresolved"
for case, change, expected in [
    ("only requested record", {}, complete),
    ("one of three", dict(required_count=3), partial),
    ("no evidence", dict(evidence=[]), missing),
    (
        "duplicate shortage",
        dict(records=[record, dict(record, id="shelf 8")], required_count=2),
        partial,
    ),
    (
        "conflicting observations",
        dict(records=[record, dict(record, fields={"volumes": 10})]),
        unresolved,
    ),
    (
        "unmet requirement",
        dict(constraints=["shelf count"], verified_constraints=[]),
        partial,
    ),
    ("artifact pending", dict(required_artifacts=["catalog.csv"]), partial),
    ("blocked", dict(external=dict(requested=True, authorized=False)), blocked),
    ("approved", dict(external=dict(requested=True, authorized=True)), partial),
    (
        "pending receipt",
        dict(external=dict(requested=True, authorized=True, status="in_flight")),
        unknown,
    ),
    (
        "verified receipt",
        dict(
            external=dict(
                requested=True,
                authorized=True,
                status="verified",
                receipt_id="confirmation",
            )
        ),
        complete,
    ),
    (
        "unrequested confirmation",
        dict(
            external=dict(
                requested=False,
                authorized=False,
                status="verified",
                receipt_id="confirmation",
            )
        ),
        unresolved,
    ),
    (
        "malformed requirement",
        dict(external=dict(requested="yes", authorized=False)),
        unresolved,
    ),
    ("invalid envelope", dict(external=[]), unresolved),
]:
    compare("assess", case, expected, assess({**inputs, **change})["outcome"])

print(
    json.dumps(
        dict(
            counts=dict(Counter(r["group"] for r in rows)),
            passed=sum(r["passed"] for r in rows),
            rows=rows,
        ),
        indent=2,
    )
)

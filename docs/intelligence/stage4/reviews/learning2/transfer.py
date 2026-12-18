"""Additional independently authored content. Task numbers count only targets.

This reuses the production team's fixture transports and strict exact-match
grading, then cross-checks durable contents against this independent input.
Each site is new. No cross-site promotion or browser writes are permitted.
"""
from sqlalchemy import select

from app.cognition.skills import field_lookup
from app.db import AgentStep, AgentTask, transaction
import field_transfer_probe as fields
import skill_transfer_probe as tables
from probe import activate, observed, query, record, task_id
from test_stage4_field_review import lab  # noqa: F401


FIELDS = (
    fields.Case("agriculture", "Crate capacity", "Sunrise Orchard", "140 kg",
                "Golden Peach Farm", "98 kg", "98.0 kg"),
    fields.Case("civic", "Inspection date", "Oriole Pier", "2024-11-03",
                "Autumn Viaduct", "2024-02-29", "29 February 2024"),
    fields.Case("navigation", "Signal reference", "Cloud Lantern", "EL.3Q",
                "Beacon Hill", "MW.1H", "MW03"),
    fields.Case("heritage", "Plaque count", "Stonehaven", "18", "Redcliff", "5", "5.0"),
    fields.Case("flood", "Embankment height", "Sea Guard", "18.2 m", "East Levee", "1.3 m", "130 cm"),
    fields.Case("event", "Entry charge", "Spring Fair", "4.40", "Longboat Race", "9.50", "9.5"),
)
TABLES = (
    ("observatory", "Field stations", "Telescope arrays", "Station", "Purpose",
     (("B6", "Samples atmospheric particle levels"), ("L7", "Logs daily rainfall rates")),
     (("X8", "Measures stellar radio emissions"), ("W3", "Locates distant transient signals"))),
    ("museum", "Exhibitions", "Historic monuments", "Label", "Location",
     (("AF", "Annex of the western gallery"), ("IN", "Ground floor near the foyer")),
     (("O7", "North end of Museum Square"), ("M2", "South bank beside ferry pier"))),
    ("tutoring", "Short courses", "Workshop sessions", "Code", "Admission",
     (("WG", "Open to secondary school students"), ("QF", "Applicants need basic math skills")),
     (("L2", "Requires two years of teaching"), ("N5", "Accepts apprentices from local colleges"))),
    ("machinery", "Printing presses", "Industrial ovens", "Model", "Function",
     (("AZ", "Prints signs on coated paper"), ("DB", "Transfers ink to cotton fabric")),
     (("G2", "Cures adhesive on metal sheets"), ("T9", "Dries fruit under gentle heat"))),
)


def proof(site, target, *, heading=None):
    """Read through the DB independently of the helper's pass flag."""
    identifier = task_id(site)
    with transaction() as session:
        task = session.get(AgentTask, identifier)
        result = task.result or {}
        facts = result.get("evidence", [])
        if not heading:
            step = session.scalar(select(AgentStep).filter_by(job_id=identifier, number=1))
            expected = target.label + ": " + target.answer
            exact = [f for f in facts if f.get("url") == site["base_url"] and f["quote"] == expected
                     and f.get("step_id") == step.id and f.get("heading") == target.target]
            eligible = field_lookup.read(task.objective, step.observation, task.memory["evidence"], step.id)
            return {
                "durable_exact": len(exact) == 1 and result.get("claims") == [
                    {"text": expected, "evidence_ids": [exact[0]["id"]]}],
                "untyped": eligible is not None and eligible.context is not None,
                "has_report": False,
            }
        rows = result.get("structured_records", [])
        authority = {item["step_id"]: item for item in facts if item.get("url") == site["base_url"]}
        return {
            "durable_exact": len(rows) == len(target) and all(
                row["fields"] == required and row["source_url"] == site["base_url"]
                and row["step_id"] in authority
                and " | ".join(required.values()) in authority[row["step_id"]]["quote"].splitlines()
                and heading in authority[row["step_id"]]["quote"].splitlines()
                for row, required in zip(rows, target)),
            "has_report": bool(result.get("skill_report")),
        }


async def test_fields(client, lab):  # noqa: F811
    create, browser = lab
    for data in FIELDS:
        site = create()
        teaching = await fields.attempt(client, browser, site, data, "training")
        candidates = query(client, site)
        record("field_source", data.task, {"verified": True, "candidates": 1},
               **teaching, candidates=len(candidates))
        for mode in ("candidate", "candidate_limited", "approved", "approved_limited", "format_change"):
            if mode == "approved" and candidates:
                activate(client, candidates[0])
            result = await fields.attempt(client, browser, site, data, mode)
            details = observed(site)
            wanted = {"verified": mode != "candidate_limited",
                      "proposed": mode in ("approved", "approved_limited")}
            if mode not in ("candidate_limited", "format_change"):
                wanted["durable_exact"] = True
            record("field_transfer", data.task + "_" + mode, wanted,
                   **result, **details, **proof(site, data))


async def test_tables(client, lab):  # noqa: F811
    create, browser = lab
    for name, source, target, key, value, starting, actual in TABLES:
        site = create()
        initial = await tables.attempt(client, browser, site, "training", source, (key, value), starting)
        candidates = query(client, site)
        record("table_source", name, {"verified": True, "mappings": 1},
               **initial, mappings=sum("mapping" in item for item in candidates))
        for mode in ("candidate", "limited_candidate", "approved", "limited_approved"):
            if mode == "approved" and candidates:
                activate(client, candidates[0])
            rows = tuple((b, a) for a, b in actual)
            result = await tables.attempt(client, browser, site, mode, target, (value, key), rows)
            wanted = {"verified": mode != "limited_candidate", "proposed": mode.endswith("approved")}
            if mode != "limited_candidate":
                wanted["durable_exact"] = True
            prepared = [{value: b, key: a} for a, b in actual]
            record("table_transfer", name + "_" + mode, wanted, **result, **observed(site),
                   **proof(site, prepared, heading=target))

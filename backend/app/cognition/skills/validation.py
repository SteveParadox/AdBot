"""Server-owned transfer checks after the candidate plan has been frozen.

Inputs to the scorer are the declarative schema, chosen identifier and an
opaque plan digest. Observations from the training task are unavailable here.
Each production function receives only a fresh task, never its answer key.
"""
from copy import deepcopy
from hashlib import sha256
import json
import re
from uuid import uuid4

from ...agent.discovery import automatic_capture
from ...agent.structure import map_group, summarize_structure
from . import identity, projection, table_mapping

SUITE = "verified-table-transfer-v2"
PUBLIC = ("suite", "challenges", "passed", "required", "baseline_passed", "panel_digest", "panel_id", "plan_digest")


def compatible(receipt, *, mapper):
    """Cheap type and shape checks before displaying any score to an operator."""
    if not isinstance(receipt, dict) or receipt.get("suite") != SUITE:
        return False
    for key, length in (("panel_id", 32), ("panel_digest", 64), ("plan_digest", 64)):
        value = receipt.get(key)
        if not isinstance(value, str) or len(value) != length or not re.fullmatch("[0-9a-f]+", value):
            return False
    size = receipt.get("challenges")
    return (all(type(receipt.get(k)) is int for k in ("passed", "challenges", "required", "baseline_passed"))
            and size == (23 if mapper else 6) and size == receipt["required"] == receipt["passed"]
            and 0 <= receipt["baseline_passed"] <= size - int(mapper))


def _hash(data):
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _projection(fields, seed):
    """Check the existing projector against an independent row and citation oracle."""
    first, second = [[f"{prefix}-{n}-{seed[:10]}" for n in range(len(fields))] for prefix in ("01", "10")]
    refs = ["capture-21", "capture-30"]
    url = "https://transfer.invalid/records"
    # A value repeated on another page contributes another reference, never
    # another distinct tuple. Build the answer key before running production.
    expected = {"columns": list(fields), "source_rows": 3, "distinct_rows": 2, "rows": [
        {"values": first, "record_indices": [0, 2], "evidence_ids": refs},
        {"values": second, "record_indices": [1], "evidence_ids": [refs[0]]}]}
    for case in ("two_pages", "cross_row", "stale_source", "uncited_page", "unverified", "duplicate_proof"):
        records = [{"fields": dict(zip(fields, cells)), "step_id": step, "source_url": url}
                   for step, cells in [(21, first), (21, second), (30, first)]]
        evidence = [{"id": f"capture-{step}", "step_id": step, "verification_status": "verified",
                     "quote": "\n".join(" | ".join(row) for row in rows), "url": url}
                    for step, rows in [(21, [first, second]), (30, [first])]]
        checks = [{"met": True, "evidence_ids": refs[:]}]
        if case == "cross_row":
            records[2]["fields"][fields[0]] = second[0]
        elif case == "stale_source":
            records[0]["source_url"] += "/removed"
        elif case == "uncited_page":
            checks[0]["evidence_ids"].pop()
        elif case == "unverified":
            evidence[0]["verification_status"] = "observed"
        elif case == "duplicate_proof":
            evidence.append(deepcopy(evidence[0]))
        result = {"structured_records": records, "evidence": evidence, "verification": {"complete": True, "checks": checks}}
        try:
            actual = projection.project(deepcopy(result), fields).model_dump()
        except ValueError:
            actual = None
        target = expected if case == "two_pages" else None
        # The projector is shared unchanged by both arms.
        yield case, _hash([result, target]), actual == target, actual == target


def _mapping(fields, key, seed):
    """Grade full columns as well as the identity selected by each method."""
    heading = "Series " + seed[:10]
    order = tuple(sorted(fields, key=lambda name: _hash([seed, name])))
    positives = ("plain", "permuted", "context", "precision")
    negatives = ("compatibility", "case", "subject", "extra_goal", "changed", "incomplete", "overlay", "unavailable")
    for case in positives + negatives:
        columns = order if case in {"permuted", "context"} else tuple(reversed(order))
        objective = f"Collect the {heading} including " + ", ".join(fields)
        if case == "extra_goal":
            objective += " except expired entries"
        elif case == "subject":
            objective = objective.replace(heading, "Part " + seed[:10])
        count = 4 + int(_hash([seed, case])[0], 16) % 3
        matrix = []
        for i in range(count):
            code = f"R{seed[:6]}{i:02d}" if case != "precision" else f"0{i}.500"
            if i == 1 and case in {"case", "compatibility"}:
                code = ("r" if case == "case" else "Ｒ") + seed[:6] + "00"
            matrix.append([code if label == key else f"Calibrated station reading {i:02d}-{col}"
                           for col, label in enumerate(columns)])
        expected = {row[columns.index(key)]: dict(zip(columns, row)) for row in matrix} if case in positives else None
        group = {"id": 2, "kind": "row", "static_table": True, "label": heading,
                 "context": ["New revision"] if case == "context" else [], "observed_count": len(matrix),
                 "truncated": case == "incomplete", "records": [
                     {"truncated": False, "segments": [{"label": label, "value": value, "truncated": False}
                                                       for label, value in zip(columns, row)]} for row in matrix]}
        observation = {"url": "https://transfer.invalid/register", "http_status": 410 if case == "unavailable" else 200,
                       "record_groups": summarize_structure([group]), "dialogs": [{"visible": case == "overlay"}]}
        if case == "changed":
            observation["record_groups"][0]["label"] = "Superseded"
        scenarios = {"group": group, "observation": observation, "objective": objective}
        # Generate the same JSON input for both methods without sharing a
        # mutable nested object. The expected labels never cross this boundary.
        fixture = json.dumps(scenarios, ensure_ascii=False)

        def correct(baseline):
            inputs = json.loads(fixture)
            groups = {2: inputs["group"]}
            if baseline:
                result = automatic_capture(inputs["observation"], groups, objective, max_rows=table_mapping.MAX_ROWS)
                capture = result.capture if result else None
            else:
                table = table_mapping.inspect_table(objective, inputs["observation"], groups, limit=table_mapping.MAX_ROWS)
                capture = table_mapping.checked_capture(table, groups, key)
            if inputs != scenarios:
                return False
            if capture is None:
                return expected is None
            if (expected is None or capture.group != 2 or capture.identity != columns.index(key) + 1
                    or not capture.restrict_to_objective or capture.exhaustive or capture.total_quote):
                return False
            try:
                return map_group(inputs["group"], capture) == expected and inputs == scenarios
            except ValueError:
                return False

        yield case, _hash([scenarios, expected]), correct(False), correct(True)


def _identities(fields, key, seed):
    """Compare the proposed warnings to grouping by an exact identifier."""
    stem = f"W-{seed[:8]}"
    profiles = (
        ("distinct", [stem, stem+"0", stem+"-0"], []),
        ("repeat", [stem, stem+"X", stem], [0, 2]),
        ("case", [stem, stem.lower(), stem+"01"], [0, 1]),
        ("unicode", ["Ｗ"+stem[1:], stem+"00", stem], [0, 2]),
        ("spacing", [stem+" X", stem+"  X", stem+"X"], [0, 1]),
    )
    for case, keys, cluster in profiles:
        rows = [{"values": [value if name == key else f"Value {i}-{k}" for k, name in enumerate(fields)],
                 "record_indices": [i], "evidence_ids": [f"capture-{i + 1}"]} for i, value in enumerate(keys)]
        artifact = {"columns": list(fields), "rows": rows, "source_rows": len(rows), "distinct_rows": len(rows)}
        expected = {"identity_field": key, "rows_checked": len(rows), "repeated_groups": int(bool(cluster)),
                    "alias_groups": int(bool(cluster) and case != "repeat"), "conflicting_groups": int(bool(cluster)),
                    "findings": [{"record_indices": cluster, "evidence_ids": [f"capture-{i+1}" for i in cluster],
                                  "identity_forms": 1 if case == "repeat" else 2,
                                  "conflicting_fields": [name for name in fields if name != key]}] if cluster else []}
        report = identity.attach(projection.Report.model_validate(deepcopy(artifact)), key)
        score = report.pop("identity_review", None) == expected and report == artifact
        exact = [i for i, value in enumerate(keys) if value == keys[0]]
        yield case, _hash([artifact, expected]), score, (exact if len(exact) > 1 else []) == cluster


def evaluate(plan_digest, fields, key=None, *, audit=False, panel_id=None):
    """Generate a new panel once, then reproduce it for review, rollback and reuse."""
    if panel_id is None:
        panel_id = uuid4().hex
    if not isinstance(panel_id, str) or not re.fullmatch("[0-9a-f]{32}", panel_id):
        raise ValueError("Invalid validation panel")
    seed = _hash([SUITE, panel_id, plan_digest])
    suites = {"projection": _projection(fields, seed)}
    if key:
        suites["mapping"] = _mapping(fields, key, seed)
        if audit:
            suites["identity"] = _identities(fields, key, seed)
    cases, counts = [], {}
    for name, iterator in suites.items():
        results = list(iterator)
        correct = sum(row[2] for row in results)
        baseline = sum(row[3] for row in results)
        if not results or correct != len(results) or (name != "projection" and correct <= baseline):
            raise ValueError("Independent validation failed or found no transfer benefit")
        cases.extend((name, case, digest) for case, digest, _, _ in results)
        counts[name] = {"passed": correct, "baseline_passed": baseline}
    return {"suite": SUITE, "panel_id": panel_id, "panel_digest": _hash(cases), "plan_digest": plan_digest,
            "required": len(cases), "challenges": len(cases), "passed": len(cases),
            "baseline_passed": sum(item["baseline_passed"] for item in counts.values()), "components": counts}

#!/usr/bin/env python3
"""Frozen SQLite probes for reviewed skill routing, eligibility and identity review.

Run as a script in a clean process. Historical captures are scripted, never
ingested from an external site. Evaluation answers stay in this process.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import resource
import secrets
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchmark_stage4_memory import configure  # noqa: E402

OPTIONS = {"memory_enabled": True, "allow_form_input": False}
URL = "https://inventory.invalid/items"
CASES = (
    ("clean", ("A-1", "A-2", "A-3"), (), ()),
    ("leading_zero", ("17", "017", "0017"), (), ()),
    ("punctuation", ("A-1", "A1", "A.1"), (), ()),
    ("same_label", ("Gate B", "Gate A", "Gate B"), ((0, 2),), (1,)),
    ("case_variant", ("Unit S", "unit s", "Unit T"), ((0, 1),), (2,)),
    ("compatibility", ("Ｍ１０", "M10", "M 10"), ((0, 1),), (2,)),
    ("combining", ("Cafe\u0301", "Café", "Cafe"), ((0, 1),), (2,)),
    ("spaces", ("M  10", "N 10", "M 10"), ((0, 2),), (2,)),
    ("mixed_forms", ("Box", "BOX", "BOX"), ((0, 1, 2),), (2,)),
    ("two_clusters", ("RA", "Ra", "RB", "Rb"), ((0, 1), (2, 3)), (2, 2)),
)
DETAILS = ("Installed on copper fitting", "Used with blue housing", "Placed behind copper fitting",
           "Located in the service area")
TARGET = "List stations with Detail and Code"


def schema(heading, keys):
    from app.agent.structure import summarize_structure

    rows = [{"segments": [{"label": k, "value": v, "truncated": False}
                           for k, v in zip(("Code", "Detail"), row)], "truncated": False}
            for row in zip(keys, DETAILS)]
    group = {"id": 1, "label": heading, "records": rows, "kind": "row", "context": [],
             "truncated": False, "observed_count": len(rows), "static_table": True}
    observation = {"url": URL, "http_status": 200, "record_groups": summarize_structure([group])}
    return observation, group


def job(owner, site, objective, *, completed):
    from app.db import AgentTask, Job, transaction

    with transaction() as db:
        row = Job(job_type="agent", owner=owner, website_id=site, status="completed" if completed else "running",
                  lease_token=secrets.token_hex(16), lease_until=time.time()+300, snapshot={})
        db.add(row)
        db.flush()
        db.add(AgentTask(job_id=row.id, mode="autonomous", objective=objective, options=OPTIONS))
        return row.id, row.lease_token


def capture(owner, site, keys, *, training=False):
    """Use the application mapper and ingestion hook with simulated observations and verdicts."""
    from app.agent.claim_review import completion_digest
    from app.agent.structure import RecordCapture, add_capture
    from app.cognition.memory.integration import task_outcome
    from app.db import AgentStep, AgentTask, Job, transaction

    objective = "List connectors with Code and Detail" if training else TARGET
    identifier, _ = job(owner, site, objective, completed=True)
    observation, group = schema("Connectors" if training else "Stations", keys)
    spec = RecordCapture(group=1, identity=1 if training else 2, fields=[
        {"name": "Code", "position": 1}, {"name": "Detail", "position": 2}])
    with transaction() as db:
        step = AgentStep(job_id=identifier, number=1, observation=observation,
                         decision={"decision": "CAPTURE_RECORDS", "capture": spec.model_dump()},
                         status="succeeded", outcome={"decision_origin": "model"})
        db.add(step)
        db.flush()
        task = db.get(AgentTask, identifier)
        state = add_capture({}, group, spec, observation, step.id, max_rows=100, max_bytes=50000,
                            exhaustive=False, enumeration=True)
        records = list(state["records"].values())
        for row in records:
            row.update(classification="match", classification_evidence=row["fields"]["Detail"])
        reference = f"capture-{step.id}"
        evidence = [{"id": reference, "step_id": step.id, "url": URL, "verification_status": "verified",
                     "quote": "\n".join([group["label"], *(" | ".join(r) for r in zip(keys, DETAILS))])}]
        task.result = {"structured_records": records, "claims": [], "evidence": evidence,
                       "verification": {"complete": True, "checks": [
                           {"criterion": objective, "met": True, "evidence_ids": [reference]}]}}
        task.memory = {"planning": {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}},
                       "evidence": deepcopy(evidence), "structured_capture": state,
                       "completion_digest": completion_digest(task.result)}
        original = deepcopy(task.result)
        db.flush()
        task_outcome(db, db.get(Job, identifier), objective, task.result)
        report = task.result.get("skill_report") or {}
        unchanged = {k: v for k, v in task.result.items() if k != "skill_report"} == original
        return report, reference, unchanged


def transfer(owner, site, variant):
    from app.cognition.skills import runtime
    from app.db import AgentTask, Job, transaction

    identifier, token = job(owner, site, TARGET, completed=False)
    keys = {"compat": ["Z-51", "Ｚ-51"], "accent": ["A\u0308", "Ä"]}.get(variant, ["Z-51", "Z-52"])
    observation, group = schema("Stations", keys)
    start = time.perf_counter_ns()
    proposal = runtime.propose(identifier, token, TARGET, {}, observation, {1: group})
    if proposal:
        if variant == "different":
            identifier, _ = job(owner, site, TARGET, completed=False)
        with transaction() as db:
            row = db.get(Job, identifier)
            if variant == "resumed":
                row.lease_token = secrets.token_hex(16)
            if variant == "uncertain":
                row.execution_state = {**row.execution_state, "uncertain_effect": True}
            if variant == "intervened":
                db.get(AgentTask, identifier).memory = {"answers": ["Use revised instructions"]}
            db.flush()
            try:
                proposal.recheck(db, row, TARGET, {}, observation, {1: group}, proposal.decision)
                accepted = True
            except ValueError:
                accepted = False
    else:
        accepted = False
    elapsed = round((time.perf_counter_ns()-start)/1e6, 3)
    return {"case": variant, "proposal": bool(proposal), "accepted": accepted,
            "passed": accepted == (variant == "current"), "elapsed_ms": elapsed}


def run(trial):
    from app.cognition.skills import registry
    from app.cognition.skills.api import Decision
    from app.db import Website, transaction

    owner = sha256(f"local benchmark {trial}".encode()).hexdigest()
    with transaction() as db:
        site = Website(owner=owner, name="Probe", base_url=URL, allowed_domains=["inventory.invalid"], configuration={})
        db.add(site)
        db.flush()
        identifier = site.id
    capture(owner, identifier, ["F8", "F9", "F10"], training=True)
    with transaction() as db:
        candidate, = registry.discover(db, owner, 0, 10)["items"]
    if candidate["state"] != "candidate" or "mapping" not in candidate:
        raise RuntimeError("Missing reviewed mapper")
    trials = []
    for arm in ("inactive", "approved"):
        if arm == "approved":
            start = time.perf_counter_ns()
            with transaction() as db:
                active = registry.review(db, owner, candidate["id"], Decision(
                    action="approve", revision=candidate["revision"], digest=candidate["digest"], acknowledge_mapping=True))
                assert active.state == "active"
            approval_ms = round((time.perf_counter_ns()-start)/1e6, 3)
        for name, keys, expected, forms in CASES:
            start = time.perf_counter_ns()
            report, reference, unchanged = capture(owner, identifier, keys)
            elapsed = round((time.perf_counter_ns()-start)/1e6, 3)
            review = report.get("identity_review", {})
            found = review.get("findings", [])
            flags = tuple(tuple(f["record_indices"]) for f in found)
            labels = tuple(f["identity_forms"] for f in found)
            exact = flags == expected and forms == labels
            grounded = all(f["evidence_ids"] == [reference] and f["conflicting_fields"] == ["Detail"] for f in found)
            trials.append({"arm": arm, "case": name, "expected": len(expected), "flags": len(flags),
                           "complete_audit": review.get("rows_checked") == len(keys),
                           "unchanged": unchanged, "passed": unchanged and exact and grounded, "elapsed_ms": elapsed})
    boundary = [transfer(owner, identifier, v)
                for v in ("current", "compat", "accent", "different", "resumed", "uncertain", "intervened")]
    return {"trial": trial, "approval_ms": approval_ms, "report": trials, "boundary": boundary,
            "validation": candidate.get("validation")}


def summary(data):
    def quantiles(values):
        return {"median_ms": round(statistics.median(values), 3),
                "p95_ms": sorted(values)[ceil(len(values)*.95)-1]}

    values = {"approval": quantiles([d["approval_ms"] for d in data])}
    for name in ("inactive", "approved", "boundary"):
        rows = [row for d in data for row in (d["boundary"] if name == "boundary" else d["report"])
                if row.get("arm", name) == name]
        values[name] = {"attempts": len(rows), "passed": sum(r["passed"] for r in rows),
                        "unique": len({r["case"] for r in rows}), **quantiles([r["elapsed_ms"] for r in rows])}
        if name != "boundary":
            values[name].update(audited=sum(r["complete_audit"] for r in rows),
                                changed=sum(not r["unchanged"] for r in rows),
                                incorrect_flags=sum(r["flags"] and not r["passed"] for r in rows))
    return values


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tree", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3, choices=range(1, 21))
    args = parser.parse_args()
    tree = args.tree.resolve()
    script = sha256(Path(__file__).read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory() as scratch:
        metadata = configure(tree, Path(scratch))
        started = time.process_time()
        trials = [run(i) for i in range(args.repeats)]
        metadata.update(cpu_s=round(time.process_time()-started, 3), rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        from app.db import engine
        engine.dispose()
        print(json.dumps({"environment": metadata, "script_sha256": script, "trials": trials, "summary": summary(trials)},
                         ensure_ascii=False, indent=2))
        os.chdir(tree)

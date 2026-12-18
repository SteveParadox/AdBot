"""Summarize independent controls from complete raw files. No runtime imports."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics


def ablation(rows):
    output = []
    for cap in (20, 2):
        for arm in ("candidate", "approved"):
            group = [r for r in rows if r.get("cap") == cap and r.get("arm") == arm]
            if len(group) != 4:
                raise ValueError("Incomplete paired comparison")
            totals = {k: sum(r[k] for r in group) for k in ("verified", "false_success", "admitted", "input_bytes",
                                                            "input_estimate", "output_estimate", "loads", "reads")}
            costs = [sum(item["cpu_ms"] for item in r["control_cost"]) for r in group]
            sums = [sum(item["statements"] for item in r["control_cost"]) for r in group]
            elapsed = sorted(r["elapsed_ms"] for r in group)
            output.append(dict(cap=cap, allowance=group[0]["allowance"], arm=arm, targets=len(group),
                               median_ms=round(statistics.median(elapsed), 3),
                               p95_ms=elapsed[math.ceil(.95 * len(elapsed)) - 1],
                               worker_cpu_ms=round(sum(r["cpu_ms"] for r in group), 3),
                               median_control_cpu_ms=round(statistics.median(costs), 3),
                               median_control_statements=statistics.median(sums), **totals))
    return output


def controls(rows, kind):
    records = [r for r in rows if r.get("boundary") == kind and "accepted" in r]
    failed = [r["check"] for r in records if r["accepted"] != (r["check"] == "valid")]
    return dict(controls=len(records), adverse=sum(r["check"] != "valid" for r in records), failed=failed)


def token_comparison(rows):
    results = []
    for protocol in ("compatible", "native"):
        for ceiling in (2000, 2800, 5300, 20000):
            for phase in ("pending", "approved"):
                row, = (r for r in rows if r.get("arm") == protocol
                        and r.get("token_limit") == ceiling and r.get("phase") == phase)
                results.append(dict(arm=protocol, budget=ceiling, phase=phase, dispatched=row["dispatched"],
                                    calls=row["calls"], tokens=row["tokens"],
                                    verified=bool((row["publication_audit"] or {}).get("verified")),
                                    failure=row["failure"], denials=[d["purpose"] for d in row["denied"]]))
    return results


def meter(rows):
    jobs = [r for r in rows if "terminal" in r]
    failures = [f"{r['arm']}/{r['phase']}/{r['budget']}" for r in jobs if (
        not r["balanced"] or r["admissions"] != len(r["calls"]) or r["tokens"] > r["budget"]
        or r["quota_balanced"] is False
        or bool((r["publication_audit"] or {}).get("verified")) != (r["terminal"] == "completed")
        or r["counted"] != (r["dispatched"] and r["terminal"] == "completed"))]
    return dict(attempts=len(jobs), failures=failures,
                quota_verified=sum(r["quota_balanced"] is True for r in jobs),
                quota_unmeasured=sum(r["quota_balanced"] is None for r in jobs))


def summarize(root, revision, admission=False):
    panels = {}
    signatures = {}
    commits = set()
    names = ("boundaries", "accounting", "probe", "lifecycle", "multihop", "mixed", "paired", "wire")
    for name in names + (("tokens", "admission", "tenure") if admission else ()):
        raw = (root / f"{name}-{revision}.jsonl").read_bytes()
        rows = [json.loads(item) for item in raw.splitlines()]
        if not rows[0]["commit"].startswith(revision) or "peak_rss_os_units" not in rows[-1]:
            raise ValueError(f"Missing or mismatched run {name}")
        panels[name] = rows[1:-1]
        commits.add(rows[0]["commit"])
        signatures[name] = dict(sha256=hashlib.sha256(raw).hexdigest(), **rows[-1])
    commit, = commits
    states = {key: controls(panels["boundaries"], key) for key in ("api", "pending", "handoff")}
    states["ledger"] = controls(panels["accounting"], "pending")
    routes = {}
    for panel in ("multihop", "mixed"):
        routes[panel] = [{k: r[k] for k in ("phase", "cap", "allowance", "verified", "dispatched", "admitted",
                                            "actions", "origins")} for r in panels[panel] if "cap" in r]
    protocol = [r for r in panels["wire"] if "admissions" in r]
    protocol_errors = [f"{r['arm']}/{r['phase']}" for r in protocol if (
        not r["balanced"] or r["admissions"] != len(r["calls"]) or r["tokens"] > r["budget"]
        or bool((r["publication_audit"] or {}).get("verified")) != (r["phase"] != "malformed")
        or (r["phase"] == "malformed" and (r["terminal"] != "failed" or r["counted"])))]
    audit = {}
    for panel, rows in panels.items():
        jobs = [r for r in rows if "terminal" in r]
        if not jobs:
            raise ValueError(f"Missing worker attempts {panel}")
        audited = [r for r in jobs if r.get("publication_audit") is not None]
        audit[panel] = dict(attempts=len(jobs), raw_completed=sum(r["terminal"] == "completed" for r in jobs),
                            raw_flags=[r["phase"] for r in jobs if r.get("false_success")],
                            inspected_publications=len(audited),
                            failed_audits=[r["phase"] for r in audited if not r["publication_audit"]["verified"]],
                            unauthorized_loads=sum(r["unauthorized"] for r in jobs),
                            allowance_exceeded=sum(len(r["calls"]) > r["allowance"] for r in jobs))
    extra = {}
    if admission:
        for kind in ("compatible", "native"):
            handoff = [r for r in panels["admission"] if r.get("arm") == kind]
            states[f"token_handoff_{kind}"] = controls(handoff, "token_handoff")
        tenure = [{k: r[k] for k in ("phase", "live_peer_rank", "registry", "verified", "counted", "dispatched")}
                  for r in panels["tenure"] if r.get("phase") in ("after-nine", "after-delete")]
        if len(tenure) != 2 or sum(r.get("phase") == "newer" and r["verified"] for r in panels["tenure"]) != 9:
            raise ValueError("Incomplete displacement check")
        extra = dict(tenure=tenure, token_comparison=token_comparison(panels["tokens"]),
                     accounting={k: meter(panels[k]) for k in ("wire", "tokens", "admission")})
        jobs = [r for records in panels.values() for r in records if "terminal" in r]
        extra["totals"] = dict(
            attempts=len(jobs), terminal={k: sum(r["terminal"] == k for r in jobs)
                                          for k in ("completed", "failed", "cancelled")},
            loads=sum(r["loads"] for r in jobs), reads=sum(r["reads"] for r in jobs),
            raw_grade_trials=sum("false_success" in r for r in jobs),
            raw_grade_completions=sum("false_success" in r and r["terminal"] == "completed" for r in jobs),
            raw_flags=sum(bool(r.get("false_success")) for r in jobs),
            inspected_publications=sum(r["inspected_publications"] for r in audit.values()),
            failed_audits=sum(len(r["failed_audits"]) for r in audit.values()),
            suite_seconds=round(sum(r["elapsed_ms"] for r in signatures.values()) / 1000, 3),
            peak_python_rss_linux_kib=max(r["peak_rss_os_units"] for r in signatures.values()),
        )
        expected = {"boundaries": 3, "accounting": 3, "probe": 12, "lifecycle": 18, "multihop": 6, "mixed": 6,
                    "paired": 20, "wire": 10, "tokens": 20, "admission": 8, "tenure": 13}
        counts = {"api": 7, "pending": 83, "handoff": 45, "token_handoff_compatible": 12,
                  "token_handoff_native": 12}
        if {k: v["attempts"] for k, v in audit.items()} != expected:
            raise ValueError(f"Incomplete worker matrix {audit}")
        if any(states[k]["controls"] != n for k, n in counts.items()) or states["ledger"]["adverse"] != 48:
            raise ValueError(f"Incomplete control matrix {states}")
    return dict(commit=commit, controls=states, route_trials=routes, ablation=ablation(panels["paired"]),
                protocol_trials=len(protocol), protocol_errors=protocol_errors, worker_audit=audit, raw=signatures, **extra)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--admission", action="store_true")
    options = parser.parse_args()
    print(json.dumps(summarize(options.root, options.revision, options.admission), indent=2, sort_keys=True, allow_nan=False))

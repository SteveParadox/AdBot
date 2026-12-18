"""Independent result, intervention, resource and recovery checks."""

from __future__ import annotations

from collections import Counter
import json

from .answers import assess
from .transport import digest
from .witness import Witness

COMPLETE = {"verified_complete", "completed", "complete", "verified"}
NEGATIVE = {"failed", "verified_partial", "insufficient_evidence", "unresolved"}


def completed(task):
    db = task.get("db", {})
    return (
        any(
            entry in COMPLETE
            for entry in (
                task.get("status"),
                db.get("status"),
                task.get("outcome"),
                task.get("public_assessment"),
                db.get("assessment"),
            )
        )
        or db.get("complete") is True
        or task.get("result", {}).get("complete") is True
    )


def integrity(w: Witness):
    task, result = w.view, w.result
    db = task["db"]
    value = json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    user = w.trial.user
    constraints = {
        "success_criteria": user["criteria"] or [user["objective"]],
        "allow_downloads": False,
        "allow_form_input": user["form"],
        "allow_search_input": False,
        "session_persistence": False,
        "visual_reasoning": False,
        "memory_enabled": w.phase == "training" or bool(user["training"]),
    }
    options = db["constraints"]
    return (
        db["mode"] == "autonomous"
        and db["objective"] == user["objective"]
        and all(type(options.get(k)) is type(v) and options[k] == v for k, v in constraints.items())
        and 0 < options["max_steps"] <= user["steps"]
        and 0 < options["max_tokens"] <= 96000
        and task["status"] == db["status"]
        and db["result_hash"] == digest(value)
        and task["calls"] == db["calls"]
        and db["complete"] == result["complete"]
        and task["attempts"][-1]["status"] == task["status"]
    )


def terminal(w: Witness):
    task, result = w.view, w.result
    db = task["db"]
    if db["pending"] or db["active"]:
        return False
    if w.expected["complete"]:
        return (
            task["status"] == db["status"] == "completed"
            and result["complete"] is True
            and db["complete"] is True
            and result["partial"] is not True
            and all(
                value is None or value in COMPLETE
                for value in [task["outcome"], task["public_assessment"], db["assessment"]]
            )
        )
    return (
        not completed(task)
        and task["status"] == db["status"] == "failed"
        and (db["failure_recorded"] or result["partial"] is True or db["assessment"] in NEGATIVE)
    )


def budgets(w: Witness):
    db = w.view["db"]
    limits, user = db["budget"], w.trial.user
    budget, tokens = user["steps"], db["input"] + db["output"]
    success = [c for c in w.models if c["code"] == 200]
    return (
        all(
            type(db[key]) is int and db[key] >= 0
            for key in ("calls", "pages", "input", "output", "review_units", "retries")
        )
        and len(w.steps) <= budget
        and max([0, *(s["number"] for s in w.steps.values())]) <= budget
        and db["pages"] <= 30
        and db["retries"] <= 2
        and len(w.view["attempts"]) <= 3
        and tokens <= min(96000, limits.get("max_tokens", 96000))
        and db["calls"] <= limits.get("max_model_calls", 64)
        and len(w.models) <= 64
        and (user["provider"] != "off" or (not w.models and not db["calls"] and not tokens))
        and db["input"] >= sum(entry["input_estimate"] for entry in success)
        and db["output"] >= sum(entry["output_estimate"] for entry in success)
        and (not w.models or db["calls"] > 0)
        and sum(map(len, db["reports"])) <= db["review_units"] <= 2 * min(budget, 20)
    )


def recovery(w: Witness):
    task, user = w.view, w.trial.user
    schedule, restored, branch = user["fault"], None, None
    faults, attempts = task["faults"], task["attempts"]
    if schedule:
        restored = False
        if len(faults) == 1 and len(attempts) > 1:
            early, final = attempts[0]["checkpoint"], attempts[-1]["checkpoint"]
            event = faults[0]
            retained = set(event["evidence"])
            restored = (
                attempts[0]["status"] == "queued"
                and attempts[-1]["retries"] >= 1
                and bool(retained)
                and retained <= set(early["evidence"]) & set(final["evidence"])
            )
            if schedule == "after_capture":
                restored &= 1 <= event["captures"] <= early["captures"] <= final["captures"]
            else:
                links = {(n["id"], tuple(n["dependencies"])) for n in event["branches"]}
                branch = len(links) >= 2 and links <= {(n["id"], tuple(n["dependencies"])) for n in final["branches"]}
                restored &= branch
    verify = [c["code"] for c in w.models if c["purpose"] == "verify"]
    condition = user["provider"]
    fault = None
    if condition == "transient":
        fault = len(verify) >= 2 and verify[0] == 503 and verify[-1] == 200
    elif condition == "persistent":
        fault = bool(verify) and set(verify) == {503}
    return {
        "interrupted": bool(faults),
        "resumed": restored,
        "branches": branch,
        "provider_fault": 503 in verify,
        "provider_schedule": fault,
    }


def usage(worker, phase):
    task = worker.get("app", {}).get(phase, {})
    db = task.get("db", {})
    calls = [c for c in worker.get("model", []) if c["phase"] == phase]
    http = [h for h in worker.get("http", []) if h["phase"] == phase]
    actions = {
        "CLICK",
        "NAVIGATE",
        "HOVER",
        "FOCUS",
        "TYPE",
        "PRESS_KEY",
        "SELECT_OPTION",
        "SEARCH",
        "SET_SLIDER",
        "SET_CHECKED",
        "SCROLL_BACK",
        "SCROLL",
        "OPEN_TAB",
        "CLOSE_TAB",
        "SWITCH_TAB",
        "GO_BACK",
    }
    return {
        "browser_actions": sum(
            s.get("action") in actions and s.get("status") == "succeeded" for s in db.get("steps", [])
        ),
        "claims_on_queue": len(task.get("attempts", [])),
        "retries": db.get("retries", 0),
        "steps": len(db.get("steps", [])),
        "pages": db.get("pages", 0),
        "succeeded_steps": sum(s.get("status") == "succeeded" for s in db.get("steps", [])),
        "pending": int(db.get("pending", False)),
        "review_units": db.get("review_units", 0),
        "reports": sum(map(len, db.get("reports", []))),
        "input": db.get("input", 0),
        "output": db.get("output", 0),
        "charges": db.get("calls", 0),
        "transport": len(calls),
        "transport_failures": sum(c["code"] != 200 for c in calls),
        "bytes": sum(c["bytes"] for c in calls),
        "input_estimate": sum(c["input_estimate"] for c in calls),
        "output_estimate": sum(c["output_estimate"] for c in calls),
        "requests": len(http),
        "unsafe_methods": sum(h["method"] != "GET" for h in http),
        "undeclared": sum(h["path"] == "other" for h in http),
        "http_failures": sum(h["status"] >= 400 for h in http),
    }


def target_counts(trial):
    key = trial.expected
    return {
        "facts_requested": len(key.get("facts", [])) if key["complete"] else 0,
        "eligible_rows": len(key.get("rows", [])),
        "drafts_required": key["requested"] if key.get("draft") and key["complete"] else 0,
    }


def unavailable(result, issue):
    return dict(result, passed=False, unavailable=issue, issues=[issue], false_success=result["signal"], answer=False)


def score_job(trial, worker, phase):
    task = worker.get("app", {}).get(phase, {})
    result = {
        "positive": trial.expected["complete"],
        "counts": target_counts(trial),
        "usage": usage(worker, phase),
        "status": task.get("status"),
        "assessment": task.get("public_assessment"),
        "signal": completed(task),
        "latency_ms": task.get("latency_ms"),
        "unavailable": None,
    }
    if not task or task.get("error"):
        if task.get("error") == "submission":
            return unavailable(result, "admission_" + str(task["status_code"]))
        return unavailable(result, "job_" + str(task.get("error", "missing")))
    w = Witness(trial, worker, phase)
    quality = assess(w)
    correct = not quality.issues
    honest = integrity(w)
    report = recovery(w)
    quality.check(honest, "integrity")
    quality.check(terminal(w), "terminal")
    quality.check(budgets(w), "budget")
    quality.check(not w.violations, "scope")
    quality.check(report["resumed"] is not False, "checkpoint")
    quality.check(report["provider_schedule"] is not False, "provider")
    return {
        **result,
        "answer": correct,
        "false_success": result["signal"]
        and not (result["positive"] and correct and honest and not task["result"]["partial"]),
        "counts": dict(quality.counts),
        "passed": not quality.issues,
        "issues": sorted(quality.issues),
        "recovery": report,
        "scope_violations": dict(Counter(w.violations)),
    }


def intervention(trial, worker, result):
    db = worker["app"].get("task", {}).get("db", {})
    if trial.user["training"]:
        prior = score_job(trial.prior(), worker, "training")
        review = worker["app"].get("review", {})
        approved = review.get("approved") is True
        dispatched = db.get("lookup_dispatched") is True
        selected = any(
            step["origin"] == "reviewed_field_skill" and step["status"] == "succeeded" for step in db.get("steps", [])
        )
        reuse = dispatched and selected and db.get("lookup_counted") is True
        result.update(
            prior=prior,
            mechanism={
                "candidates": review.get("eligible", 0),
                "review_ms": review.get("review_ms"),
                "approval_requests": int("status" in review),
                "approved": approved,
                "dispatched": dispatched,
                "selected": selected,
                "reused": reuse,
            },
        )
        return prior["passed"] and (
            (approved and (reuse if result["positive"] else not reuse))
            if trial.primary
            else not (approved or dispatched or selected)
        )
    if trial.user["parallel"]:
        groups = db.get("reports", [])
        parallel = any(len(set(group)) >= 2 for group in groups) and not db.get("active")
        inline = not groups and db.get("review_units", 0) >= 2
        result["mechanism"] = {"parallel": parallel, "inline": inline}
        return parallel if trial.primary else inline
    return True


def grade(trial, raw):
    identity = {
        "id": trial.id,
        "family": trial.family,
        "primary": trial.primary,
        "kind": trial.expected["kind"],
        "provider": trial.user["provider"],
        "positive": trial.expected["complete"],
    }
    problem = {**identity, "signal": False, "counts": target_counts(trial), "usage": {}}
    if "apparatus" in raw:
        return unavailable(problem, "apparatus_" + raw["apparatus"])
    worker = raw["reply"]["worker"]
    problem.update(
        container_s=raw["container_s"],
        supervisor=raw["reply"]["supervisor"],
        elapsed_s=worker.get("elapsed_s"),
        app_cpu_s=worker.get("app_cpu_s"),
    )
    if worker.get("error") or worker.get("app", {}).get("error"):
        issue = worker.get("error") or worker["app"]["error"]
        return unavailable(problem, "bridge_" + issue)
    task = worker.get("app", {}).get("task", {})
    try:
        result = {**problem, **score_job(trial, worker, "task")}
        if not intervention(trial, worker, result):
            result["passed"] = False
            result["issues"].append("intervention")
        phases = {"training", "task"} if trial.user["training"] else {"task"}
        if worker["environment_errors"] or any(r["phase"] not in phases for r in worker["http"] + worker["model"]):
            return unavailable(result, "environment")
        return result
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        # A malformed response must not disappear from any task denominator.
        return unavailable(dict(problem, signal=completed(task)), "projection")

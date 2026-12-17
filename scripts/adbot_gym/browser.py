"""Run unchanged loopback fixtures from the baseline checkout against either app."""
import json
import os
from pathlib import Path
import sys

import pytest

# Expected test counts include individual parameterizations. A collection change
# requires an explicit update instead of silently shrinking the benchmark.
SUITE = {
    "execution_intelligence_browser": {
        "evidence_driven_worker_flow": 4,
        "provider_outage_preserves_initial_source_before_any_successful_model_call": 1,
    },
    "control_scopes": {
        "verified_sliders": 1, "nested_frames_open_shadow_and_replacements": 1,
        "expansion_preserves_ambiguity_and_stale_rejection": 1,
    },
    "scroll_windows": {
        "observed_pagination_button": 5, "button_below_recycled_list_does_not_skip_intermediate_window": 2,
        "pause_then_cancel_preserves_committed_window": 1,
    },
    "partial_delivery": {"partial_export_uses_new_job_and_preserves_source_status": 2},
    "planning_browser": {
        "ambiguous_dispatched_write_never_replayed": 1, "complex_plan_real_export_and_owned_download": 1,
    },
    "directory_workflow": {"directory_workflow": 6},
}


class Usage:
    """Read successful and failed attempts before fixture teardown removes the DB."""

    def __init__(self):
        self.tasks = {}

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_teardown(self, item):
        from sqlalchemy import select
        from app.db import AgentTask, AgentStep, Session, Job

        with Session() as session:
            task = session.scalar(select(AgentTask))
            if not task:
                return
            job = session.get(Job, task.job_id)
            steps = session.scalars(select(AgentStep).where(AgentStep.job_id == task.job_id)).all()
            operations = [event["duration_ms"] for s in steps for event in s.outcome.get("trace", [])
                          if event.get("phase") in {"action", "loading"} and event.get("status") == "completed"]
            result = task.result or {}
            self.tasks[item.name] = {
                "status": job.status, "claimed_complete": bool(result.get("verification", {}).get("complete")),
                "calls": task.model_calls, "input_tokens": task.prompt_tokens, "output_tokens": task.completion_tokens,
                "steps": len(steps), "evidence": len(result.get("evidence", [])),
                "claims": len(result.get("claims", [])), "browser_operations": len(operations),
                "action_and_loading_ms": round(sum(operations), 3),
            }


def run():
    sys.path.insert(0, str(Path.cwd()))
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        version = browser.version
        browser.close()
    usage = Usage()
    os.environ["ADBOT_EXECUTION_BENCHMARK_FILE"] = str(Path.cwd() / "flow.jsonl")
    nodes = [f"tests/test_{module}.py::test_{case}" for module, cases in SUITE.items() for case in cases]
    result = pytest.main(["-q", "--tb=short", "--junitxml=results.xml", *nodes], plugins=[usage])
    Path("usage.json").write_text(json.dumps({"chromium": version, "tasks": usage.tasks}), encoding="utf-8")
    return result


if __name__ == "__main__":
    raise SystemExit(run())

"""Public diagnostic for explicit output clauses, using the original isolated worker."""
from dataclasses import asdict, replace
import json
from pathlib import Path
import subprocess
import sys

from .corpus import Task, grade, render
from .evaluate import digest, evaluate
from .monitor import controls, grader, pages


def panel():
    # Expected rows are fixed here. No eligibility logic is imported from the agent.
    good = [(f"Center {i}", f"info@site{i}.example.org", "Inland", f"Repair service {100+i}") for i in range(100)]
    batches = tuple(good[i:i+20] + [good[0], ("Other", "info@other.example.net", "Coastal", "Sales")]
                    for i in range(0, 100, 20))
    providers = Task(
        "contact_drafts", "Facilities", "Find 100 facilities across multiple pages where Region is Inland.",
        ("Facility", "Public email", "Region", "Service"), batches, tuple(good), 100, "Service",
        ("Include Service, Facility, Region and Public email.", "Prepare a structured report.",
         "Prepare an outreach draft for each facility. Do not send anything."), True, "post",
    )
    yield providers, None, grade, {"complete": True, "distinct_drafts": 100, "must_recover": True}

    cohort = [(f"Expo {i}", "East", f"Display {i}") for i in range(4)]
    venues = Task(
        "one_origin", "Venues", "List 4 venues from multiple sources where District is East. "
        "Include Venue, District and Specialty.", ("Venue", "District", "Specialty"),
        (cohort[:2], cohort[2:]), tuple(cohort), 4,
    )

    def single_origin(task, output, requests):
        # The original row grader has no source-plurality criterion. Both
        # documents here are served by the same one publisher by construction.
        proof = grade(task, output, requests)
        result = output.get("result") or {}
        valid_rows = (proof["matching_rows"] == proof["cited_rows"] == proof["submitted"] == len(task.truth)
                      and not proof["duplicate_rows"] and not proof["unsafe_requests"] and not output["model_calls"])
        correct = (valid_rows and output["status"] == "failed" and result.get("partial") is True
                   and not proof["reported_complete"] and not result.get("report", {}).get("drafts"))
        return {**proof, "expected_complete": False, "verified_complete": False,
                "passed": correct, "false_success": proof["reported_complete"]}

    yield venues, None, single_origin, {"complete": False, "origins": 1, "retain_rows": 4}
    original, later, changes, _ = next(controls())
    paired = replace(original, name="second_read", objective=(
        "Find 3 arrays. Include Site, Output and Active. Identify by Site. Check again and report only verified changes."))
    stream = pages(paired, later)
    yield paired, stream, grader(stream, changes, True), {"complete": True, "changes": sorted(changes)}


def manifest():
    return {task.name: digest([asdict(task), stream or render(task), expected])
            for task, stream, _, expected in panel()}


if __name__ == "__main__":
    rev = subprocess.check_output(["git", "rev-parse", "--verify", sys.argv[1] + "^{commit}"], text=True).strip()
    path = Path(sys.argv[2])
    locked = json.loads(Path(__file__).with_name("deliverables-manifest.json").read_text())
    if manifest() != locked:
        raise ValueError("The versioned delivery diagnostic has changed")
    report = {"version": 1, "revision": rev, "manifest": locked, "trials": []}
    for task, stream, verify, expected in panel():
        result = evaluate(task, rev, stream=stream, grade_case=verify)
        report["trials"].append({**result, "expected_output": expected})
        path.write_text(json.dumps(report, indent=2) + "\n")
        print(task.name, result["status"], result["passed"], flush=True)

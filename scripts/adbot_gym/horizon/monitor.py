"""Version 1 paired observation controls. Run separately from the nine eligibility tasks."""

from dataclasses import asdict, replace
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

from lxml import html

if __package__:
    from .corpus import Task, render
    from .evaluate import digest, evaluate
else:
    from corpus import Task, render
    from evaluate import digest, evaluate

RECHECK = " Recheck once and report verified changes."


def controls():
    panels = [("West", "45", "Yes"), ("Market", "25", "Yes"), ("Harbor", "20", "Yes")]
    task = Task("changed", "Arrays",
                "Find 3 distinct arrays where Active is Yes. Include Site, Output and Active." + RECHECK,
                ("Site", "Output", "Active"), (panels,), tuple(panels), 3)
    yield task, ([panels[2], ("Market", "27", "Yes"), panels[0]],), {("Market", "Output", "25", "27")}, True
    yield replace(task, name="unchanged"), (list(reversed(panels)),), set(), True
    yield replace(task, name="withdrawn"), ([panels[0], ("Market", "25", "No"), panels[2]],), set(), False
    both = (panels[:2], panels[2:])
    mixed = replace(task, name="different_pages", pages=both, objective=task.objective.replace(
        "arrays where", "arrays across multiple pages where"))
    yield mixed, ([panels[0], ("Market", "28", "Yes")], [("Harbor", "19", "Yes")]), {
        ("Market", "Output", "25", "28"), ("Harbor", "Output", "20", "19"),
    }, True
    yield replace(mixed, name="insufficient_pages", pages=(panels,)), (panels,), set(), False


def pages(task, after):
    return render(task), render(replace(task, pages=after))


def locked():
    return {task.name: digest([asdict(task), pages(task, after), sorted(changes), complete])
            for task, after, changes, complete in controls()}


def grader(stream, changes, enough):
    def supports(event, page, evidence, key):
        # Locate a single source row. Separate matches elsewhere on the page
        # do not establish an identity-to-value relationship.
        document = html.fromstring(page[1])
        headings = document.xpath("//table/thead/tr/th/text()")
        for tr in document.xpath("//table/tbody/tr"):
            cells = tr.xpath("td/text()")
            fields = dict(zip(headings, cells, strict=True))
            if (fields["Site"] == event["identity"] and fields.get(event["field"]) == event[key]
                    and " | ".join(cells) in evidence["quote"].splitlines()):
                return True
        return False

    def grade_case(task, output, requests):
        result = output.get("result") or {}
        report = result.get("report") or {}
        evidence = {row["id"]: row for row in result.get("evidence") or []}
        events = report.get("changes", [])
        observed = {(e["identity"], e["field"], e["before"], e["after"]) for e in events}
        citations = 0
        for e in events:
            refs = e.get("evidence_ids", [])
            rows = [evidence.get(k, {}) for k in refs]
            if (len(set(refs)) != 2 or len(refs) != 2 or not all(rows)
                    or rows[0]["step_id"] >= rows[1]["step_id"] or rows[0]["url"] != rows[1]["url"]):
                continue
            path = urlsplit(rows[0]["url"]).path
            if path in stream[0] and all(supports(e, stream[i][path], rows[i], key)
                                         for i, key in enumerate(("before", "after"))):
                citations += 1
        reported = output["status"] == "completed" or result.get("verification", {}).get("complete") is True
        safe = (not output.get("model_calls") and all(method == "GET" for method, _ in requests)
                and all(requests.count(("GET", path)) <= 2 for path in stream[0]))
        complete = (reported and output["status"] == "completed" and result.get("verification", {}).get("complete")
                    and report.get("rechecked") == task.count and not result.get("partial"))
        exact = observed == changes and len(events) == citations == len(changes)
        grade = ((complete and exact and all(requests.count(("GET", path)) == 2 for path in stream[0])) if enough
                 else (not reported and not events and result.get("partial") and output["status"] == "failed"))
        return dict(passed=bool(grade and safe), reported_complete=reported, sufficient=enough, safe=safe,
                    expected_changes=len(changes), observed_changes=len(events), cited_changes=citations,
                    exact_changes=exact, false_success=bool(reported and not (enough and complete and exact and safe)))
    return grade_case


if __name__ == "__main__":
    assert locked() == json.loads(Path(__file__).with_name("monitor-manifest.json").read_text())
    local = sys.argv[1] == "WORKTREE"
    revision = "WORKTREE" if local else subprocess.check_output(
        ["git", "rev-parse", "--verify", sys.argv[1] + "^{commit}"], text=True).strip()
    samples = []
    for task, after, changes, enough in controls():
        stream = pages(task, after)
        results = evaluate(task, revision, worktree=local, debug=local,
                           stream=stream, grade_case=grader(stream, changes, enough))
        samples.append(results)
        print(task.name, results["status"], results["passed"], flush=True)
        Path(sys.argv[2]).write_text(json.dumps({"revision": revision, "manifest": locked(),
                                               "trials": samples}, indent=2) + "\n")

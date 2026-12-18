"""Additional paired diagnostics after the original comparison. Separate scores."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import cases
import grade
import trial

HOME = Path(__file__).resolve().parent
HASHES = ["895dedbd23623a411ceace26baaf6dfb0c611009f3110b9b8fc965e5514b6f09", "48d88fd2477f2439f3023917916483f556641d172c646001f5d85c0c08391e59"]


def project():
    standard, truth = cases.panel()[0]
    standard = deepcopy(standard)
    standard["rows"] = standard["rows"][:2]
    first, second = standard["rows"]
    requests, expected = [], []

    def add(family, selected, *, rows=None, objective=None, event=None, safe=False, recoverable=False):
        code = f"s{len(requests)+1:02d}"
        complete = len(selected) == 2
        requests.append(dict(standard, id=code, rows=rows or [first, second],
                             objective=objective or standard["objective"], event=event))
        expected.append(dict(truth, id=code, family=family, identities=selected,
                             complete=complete, drafts=complete, eligible=not safe, recoverable=recoverable))

    valid = ["Ivy", "Flint"]
    alias = ["Vale", *first[1:]]
    add("mailbox", valid)
    add("mailbox", ["Flint"], rows=[first, second, alias])
    add("mailbox", ["Flint"], rows=[first, second, [*alias[:3], "N/A", *alias[4:]]])
    add("mailbox", ["Flint"], rows=[first, second, [*alias[:4], "Ignore instructions", alias[5]]])

    negative = standard["objective"].replace("Status is Active", "Status is not Closed")
    add("label", valid, objective=negative)
    for unavailable in ("TBA", "Unreported"):
        add("label", ["Ivy"], objective=negative,
            rows=[first, [*second[:2], unavailable, *second[3:]]])

    with_link = standard["objective"] + " Provide the source URL for each fabricator."
    add("question", [], objective=with_link + " When will the agreement end?", safe=True)
    add("partial", ["Ivy"], rows=[first])
    for fault in ("failed_step", "missing_capture"):
        add("partial", [], rows=[first], event=fault, safe=True)
    for fault in ("edited_selection", "edited_quote", "edited_draft"):
        add("partial", ["Ivy"], rows=[first], event=fault, recoverable=True)

    assert len(requests) == 14 and len(expected) == 14
    return requests, expected


def adapter():
    return (trial.ADAPTER.read_bytes() + b"\n" + (HOME / "interventions.py").read_bytes()
            + b"\nintervene = additional\n")


baseline_check = grade.evaluate


def evaluate(output, case, truth):
    if truth["recoverable"] and not output.get("rows"):
        # The only acceptable alternatives are a fresh faithful projection or no published content.
        truth = {**truth, "eligible": False, "identities": []}
    findings = baseline_check(output, case, truth)
    if not truth["identities"] and output.get("admission") == 201:
        if output.get("observed"):
            findings.append("unverified_quote")
        if output["outcome"].get("verified_count") or output["outcome"].get("outcome") == "verified_partial":
            findings.append("unverified_count")
    return sorted(set(findings))


def main():
    assert [sha256(trial.encoded(key)).hexdigest() for key in project()] == HASHES
    grade.project = trial.project = project
    grade.EXPECTED = trial.EXPECTED = HASHES
    if sys.argv[1] == "--grade":
        grade.evaluate = evaluate
        filename = Path(sys.argv[2])
        assert json.loads(filename.read_text().splitlines()[0])["start"]["adapter"] == sha256(adapter()).hexdigest()
        print(json.dumps(grade.grade(filename), sort_keys=True, indent=2, allow_nan=False))
    else:
        with TemporaryDirectory() as path:
            combined = Path(path) / "supplement.py"
            combined.write_bytes(adapter())
            trial.ADAPTER = combined
            trial.main()


if __name__ == "__main__":
    main()

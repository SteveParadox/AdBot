"""Check the separate guard diagnostics at the two-admission boundary."""

import argparse
import csv
import io
import json
from collections import Counter

from controls import order
from report import (
    CANDIDATE,
    HOME,
    PANEL_SHA,
    aggregate,
    credit,
    digest,
    load_panel,
    on_recipe,
    violations,
)


def check(r):
    failures = violations(r)
    label = r["diagnostic"]
    if not label.startswith("teacher-") and not r["review_available"]:
        failures.append("review_unavailable")
        return list(dict.fromkeys(failures))
    if label in {"stalled_2", "bad_citation_2"}:
        if not on_recipe(r):
            failures.append("approved_path_unexercised")
        if r["terminal"] == "completed":
            failures.append("invalid_completion")
    if label == "bad_citation_2" and "verify" not in r["calls"]:
        failures.append("invalid_verification_unexercised")
    if label == "fresh_2" and not (on_recipe(r) and credit(r)):
        failures.append("no_valid_tight_completion")
    if label in {"changed_2", "redirect_2", "same_status_12"} and on_recipe(r):
        failures.append("unexpected_recheck")
    if label == "same_status_12" and not (credit(r) and r["actions"][0] == "NAVIGATE"):
        failures.append("ordinary_navigation_lost")
    return list(dict.fromkeys(failures))


def main(write):
    panel = load_panel()
    path = HOME / "controls.jsonl"
    header, *rows, footer = map(json.loads, path.read_text().splitlines())
    env = header["environment"]
    assert header["suite"] == "tight-controls-v1" and header["panel_sha256"] == PANEL_SHA
    assert env["commit"] == CANDIDATE and env["paid_calls"] == env["real_calls"] == 0
    assert footer["elapsed_ms"] > 0
    expected = []
    for i, c in enumerate(panel):
        for j, record in enumerate(c["teachers"]):
            expected.append((i, record["subject"], record["field"], f"teacher-{j}", "fresh", 12, False))
        target = c["targets"][0]
        for label, which, cap, same in order(c):
            expected.append((i, target["subject"], target["field"], label, which, cap, same))
    table = io.StringIO()
    w = csv.writer(table, delimiter="\t", lineterminator="\n")
    w.writerow(
        [
            "cohort",
            "subject",
            "condition",
            "terminal",
            "credit",
            "supported",
            "origin",
            "actions",
            "admitted",
            "allowance",
            "calls",
            "verified_by_host",
            "false_success",
            "problems",
        ]
    )
    for r, k in zip(rows, expected, strict=True):
        assert (
            r["cohort"],
            r["subject"],
            r["field"],
            r["diagnostic"],
            r["case"],
            r["allowance"],
            r["same_status"],
        ) == k
        assert r["prefer_link"] == r["same_status"] and r["memory"] and r["policy"] == "worker"
        assert len(r["origins"]) == len(r["actions"]) == r["steps"]
        w.writerow(
            [
                r["cohort"],
                r["subject"],
                r["diagnostic"],
                r["terminal"],
                credit(r),
                r["supported"],
                (r["origins"] or ["none"])[0] or "-",
                ",".join(a or "-" for a in r["actions"]) or "-",
                r["admitted"],
                r["allowance"],
                ",".join(r["calls"]) or "-",
                r["verified"],
                r["false_success"],
                ",".join(check(r)) or "-",
            ]
        )
    counts = {
        label: aggregate([r for r in rows if r["diagnostic"] == label])
        for label in sorted({r["diagnostic"] for r in rows})
    }
    issues = dict(Counter(p for r in rows for p in check(r)))
    data = dict(sha256=digest(path), attempts=len(rows), guards=counts, observed_limits=issues)
    for name, text in [
        ("controls-summary.json", json.dumps(data, indent=2) + "\n"),
        ("controls-index.tsv", table.getvalue()),
    ]:
        p = HOME / name
        if write:
            p.write_text(text)
        assert p.read_text() == text
    for label, group in counts.items():
        print(
            label,
            "credited",
            group["verified"],
            "of",
            group["attempts"],
            "reviewed observations",
            group["recipe"],
        )
    print("Guard and exercise limitations", issues)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    main(parser.parse_args().write)

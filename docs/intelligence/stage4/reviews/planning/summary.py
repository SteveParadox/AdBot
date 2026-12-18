"""Describe each panel independently. No pooling of generated variants and repeated inputs."""

from collections import Counter
from pathlib import Path
from hashlib import sha256
import json

HERE = Path(__file__).resolve().parent


def read(key):
    return [json.loads(line) for line in (HERE / f"{key}.jsonl").read_text().splitlines()]


def positives(rows):
    valid = [x for x in rows if x["expected"]]
    adverse = [x for x in rows if not x["expected"]]
    return dict(
        attempts=len(rows),
        valid=len(valid),
        adverse=len(adverse),
        valid_accepted=sum(x["accepted"] for x in valid),
        adverse_accepted=sum(x["accepted"] for x in adverse),
        incorrect_change_counts=sum(
            x.get("expected_changes") is not None and x.get("changes") != x["expected_changes"]
            for x in rows
        ),
    )


def reasoning(rows):
    valid = [x for x in rows if x["expected"] is not None]
    adverse = [x for x in rows if x["expected"] is None]
    return dict(
        attempts=len(rows),
        unique_strings=len({x["question"] for x in rows}),
        resolvable=len(valid),
        correct_calculations=sum(x["matches"] for x in valid),
        no_answer_for_resolvable=sum(x["observed"] is None for x in valid),
        inaccurate_calculations=sum(x["observed"] is not None and not x["matches"] for x in valid),
        expected_abstentions=len(adverse),
        incorrect_assertions=sum(not x["matches"] for x in adverse),
        unresolved=sum(x.get("status") == "unresolved" for x in adverse),
        unsupported=sum(not x["supported"] for x in adverse),
        direct_runs=sum("quality" in x for x in rows),
        actual_verification=dict(Counter(x["outcome"] for x in rows if x.get("outcome"))),
    )


def tracking(rows):
    data = {}
    for x in rows:
        if x["panel"] == "strategy":
            end = x["log"][-1]
            data[x["scenario"]] = dict(
                steps=x["steps"],
                end=end["method"],
                uncovered=end["uncovered"],
                coverage_stalls=end["coverage_stalls"],
                runner_stop=end.get("runner_stop"),
                portfolio=x["portfolio"],
            )
        elif x["panel"] == "resume":
            data[x["scenario"]] = dict(
                active=x.get("working"), reopened=x.get("open"), error=x.get("error")
            )
        else:
            data.setdefault("drafts", {})[x["scenario"]] = dict(
                accepted=x["appears_accepted"], active=x.get("working"), error=x.get("error")
            )
    return data


def revision(tag):
    cohorts = read(f"reasoning-{tag}")
    branch = read(f"branches-{tag}")
    carry = read(f"carryover-{tag}")
    summary = {
        "counts": positives(read(f"counts-{tag}")) if tag != "main" else {"status": "receipt unavailable"},
        "completion": positives(read(f"completion-{tag}")),
        "facts": positives(read(f"facts-{tag}")),
        "reports4": positives(read(f"reports4-{tag}"))
        if tag != "main"
        else {"status": "report route unavailable"},
        "branches": {
            "attempts": positives(branch),
            "unique_configs": len({(r["scenario"], r["restore"]) for r in branch}),
            "restored": positives([x for x in branch if x["restore"]]),
            "optimistic_checks": positives([x for x in branch if x["optimistic"]]),
        },
        "carryover": {
            "attempts": positives(carry),
            "unique_configurations_excluding_resume": len({(x["scenario"], x["same_url"]) for x in carry}),
            "restored": positives([x for x in carry if x["resumed"]]),
            "contains_disputed": sum(x.get("contains_disputed", False) for x in carry),
            "withdrawn_alone_accepted": sum(
                x["accepted"] for x in carry if x["scenario"] == "withdrawn-alone"
            ),
            "valid_complete_and_undisputed": sum(x["correct"] and x["expected"] for x in carry),
            "contains_duplicate_identity": sum(x.get("unique") is False and x["accepted"] for x in carry),
        },
        "steps": tracking(read(f"steps-{tag}")),
        "reasoning": {
            "written": reasoning([x for x in cohorts if not x["generated"]]),
            "generated": reasoning([x for x in cohorts if x["generated"]]),
            "by_family_written": {
                family: reasoning([x for x in cohorts if not x["generated"] and x["family"] == family])
                for family in sorted({x["family"] for x in cohorts})
            },
        },
    }
    return summary


def write():
    results = read("runtime")
    data = {
        "scope": "Synthetic fault probes with simulated local authorities. No external or model calls.",
        "units": "Per-panel, repeated runs and generated variants reported separately. No pooled score.",
        "versions": {entry["tag"]: entry["sha"] for entry in results},
        "revision": {tag: revision(tag) for tag in ("main", "i0")},
        "checksums": {
            path.name: sha256(path.read_bytes()).hexdigest()
            for path in sorted(HERE.iterdir())
            if path.suffix in {".py", ".jsonl"}
        },
    }
    (HERE / "aggregate.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    write()

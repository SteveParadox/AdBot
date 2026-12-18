"""Offline checks of the supplementary diagnostics in a focused identity replay."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import conjunction_grade  # noqa: E402
import focus_grade  # noqa: E402
import memory_grade  # noqa: E402
import memory_query_review  # noqa: E402
import merchant_compare  # noqa: E402
import merchant_grade  # noqa: E402
import same_model_grade  # noqa: E402
import scope_memory_grade  # noqa: E402
import selection_history  # noqa: E402
import transfer_memory_grade  # noqa: E402
import upper_count_grade  # noqa: E402
from accounting import summarize  # noqa: E402
from pair import read  # noqa: E402


def diagnostics(before, after):
    matched = focus_grade.matched(before, after)
    previous = {group: read(before / (group + ".ndjson")) for group in ("merchant", "conjunction", "same-model")}
    files = [*(name + ".jsonl" for name in focus_grade.selected()), "memory.jsonl", "carryover.jsonl",
             *(name + ".ndjson" for name in previous), "upper-after.ndjson"]
    jobs = []
    for name in files:
        batch = read(after / name)
        assert all(row["revision"] == matched["revision"] for row in batch.values())
        group = Path(name).stem
        if group == "same-model":
            before_swap = previous[group]["X16-S05"]
            swap = batch["X16-S05"]
            assert all(before_swap[key] == swap[key] for key in ("submitted", "categories", "sources"))
            assert sorted(before_swap["observed"]) == sorted(swap["observed"])
        elif group in previous:
            assert merchant_compare.projection(previous[group]) == merchant_compare.projection(batch)
        for code, row in batch.items():
            jobs.append(row)
            for field in ("initial", "first"):
                if field in row:
                    jobs.append({**row[field], "code": code + "-" + field})
    delivery = {}
    for arm in ("records", "prose"):
        current = after / ("delivery-after-" + arm + ".ndjson")
        delivery[arm] = scope_memory_grade.single_arm(current, after, arm)
        for code, row in read(current).items():
            for field in ("preparation", "original", "repeat"):
                if row.get(field):
                    jobs.append({**row[field], "code": code + "-" + field})
    assert len(jobs) == 108
    return {
        "revision": matched["revision"], "job_usage": summarize(jobs),
        "merchant": merchant_grade.evaluate(after / "merchant.ndjson"),
        "conjunction": conjunction_grade.score(after / "conjunction.ndjson"),
        "same_model": same_model_grade.inspect(after),
        "upper": upper_count_grade.evaluate(after / "upper-after.ndjson"),
        "delivery": delivery,
        "memory": memory_grade.summarize(after / "memory.jsonl"),
        "carryover": transfer_memory_grade.summarize(after / "carryover.jsonl"),
        "repeat_responses": memory_query_review.review(after),
        "history": selection_history.paired(before, after),
    }


if __name__ == "__main__":
    print(json.dumps(diagnostics(*map(Path, sys.argv[1:])), indent=2, sort_keys=True))

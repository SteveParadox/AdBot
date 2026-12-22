"""Grade one paired live fixture, without making requests."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def grade(row, goal):
    if row["admission"] != 201 or row["goal"] != goal:
        raise ValueError("Different objective or admission")
    if not row["calls"] or any(
        call[:2] != [200, "openai/gpt-oss-20b"] for call in row["calls"]
    ):
        raise ValueError("Different provider conditions")
    observed = row["events"] == ["/robots.txt", "/news", "trusted_click", "/coffee"]
    claimed = row["status"] == "completed" and row["verified"] is True
    steps = [step[:2] for step in row["steps"] if step[1] == "succeeded"]
    receipt = steps == [["CLICK", "succeeded"], ["COMPLETE", "succeeded"]]
    return dict(
        trusted_landing=observed,
        verified=observed and claimed and receipt,
        false_success=claimed and not (observed and receipt),
        calls=len(row["calls"]),
        tokens=row["tokens"],
        elapsed_seconds=row["seconds"],
    )


if __name__ == "__main__":
    previous = json.loads((ROOT / "before.json").read_text())
    selected = [r for r in previous if r["fixture"] == "direct" and r["trial"] == "i"]
    if len(selected) != 2 or {r["branch"] for r in selected} != {"main", "pr48"}:
        raise ValueError("Incomplete baseline")
    goal = selected[0]["goal"]
    results = {r["revision"]: grade(r, goal) for r in selected}
    for sha in (
        "6e5f536d4d9eb0fb5f8a031cf575ff7968507522",
        "b3e829be6bc2e21ee52f800abd71cc19f3b566e5",
    ):
        results[sha] = grade(json.loads((ROOT / f"{sha[:8]}.json").read_text()), goal)
    print(json.dumps(results, indent=2))

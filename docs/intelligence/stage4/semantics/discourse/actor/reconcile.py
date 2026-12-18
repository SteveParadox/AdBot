"""Report observed changes separately from a projected count on the full copy study."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sensitivity import SCOPE, neutral_projection  # noqa: E402
from summarize import check_sources, inspect, summarize  # noqa: E402


def combine(source, pair):
    check_sources(pair, source)
    direct = summarize(pair)
    grade, rows = neutral_projection.study(source)
    scoped = neutral_projection.combine(rows, HERE.parent / "scoped")
    manifest = json.loads((pair / "manifest.json").read_text())
    assert manifest["baseline"] == SCOPE
    inputs = {r["id"]: r for r in json.loads((pair / "projection.json").read_text())}
    _, before = inspect(pair, "baseline", manifest, inputs)
    _, after = inspect(pair, "candidate", manifest, inputs)
    observed = {obs["key"]: key for key, obs in manifest["changed"].items()}
    assert len(observed) == len(inputs)
    for row in rows:
        row["actor"] = row["projected"]
        if key := observed.pop("neutral/" + row["id"], None):
            assert inputs[key] == dict(row["observed"]["extended"], id=key)
            assert row["projected"] == row["extended"] == before[key]["prediction"] == "match"
            assert after[key]["prediction"] in {"match", "unknown"}
            row["actor"] = after[key]["prediction"]
    assert not observed
    return {
        "replayed_here": len(inputs), "previously_replayed": scoped,
        "published_unchanged": len(rows) - scoped - len(inputs),
        "observed": direct, "before_projection": grade.measures(rows, "projected"),
        "after_projection": grade.measures(rows, "actor"),
    }


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("pair", type=Path)
    args = parser.parse_args()
    print(json.dumps(combine(args.source, args.pair), indent=2, sort_keys=True, allow_nan=False))

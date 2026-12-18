"""Check the recorded abstentions, cumulative calls, local charges and replay reuse."""
import json
from pathlib import Path
import sys


REVISIONS = {
    "before": "f76215d29559acf5f8e92d7a3aefb38159c43579",
    "first": "714838c27f1f5480f520817fc408b7d73c38dd67",
    "after": "a4e6779c2f63fc350be2a01ed38d922390fdc304",
    "assembled": "6f25f6454a3c4ed09bda88a0d3a26724f47f9a79",
}


def grade(source, phase):
    run = json.loads(source.read_text())
    assert run["revision"] == REVISIONS[source.stem]
    rows = run["arms"]
    assert [row["panel"] for row in rows] == ["insufficient"] * 3 + ["aligned"] * 2 + ["disagreement"]
    assert [row["generation"] for row in rows] == ["disabled"] * 3 + ["local"] * 3
    assert [row["offline"] for row in rows] == ["disabled", "installed", "disabled",
                                               "disabled", "installed", "installed"]
    assert [row["exhaustive"] for row in rows] == [True, True, False, True, True, True]
    calls = pairs = tokens = 0
    incomplete = "ValueError Some records could not be classified against the requested entity"
    for i, row in enumerate(rows):
        assert len(row["attempts"]) == 2 and not any(row["model_usage"].values())
        legacy = phase == 0 and i < 3
        for attempt, result in enumerate(row["attempts"], 1):
            delta = attempt if legacy else 0
            assert result["capture_calls"] == 1 + delta and result["job_calls"] == 3 + delta
            expected = "ModelError AI provider is disabled" if legacy else (
                "returned" if i == 2 or (i == 4 and phase) else incomplete)
            assert result["outcome"] == expected
            assert result["rows"] == {
                "Channel": "match" if phase and i >= 4 else "unknown",
                "Icepack": "excluded" if i < 3 else "match" if phase and i == 4 else "unknown",
            }
        calls += row["attempts"][-1]["job_calls"] - 3
        local = row["local_usage"] or {}
        assert bool(local) == bool(i == 1 or (i >= 4 and phase))
        if local:
            assert local["asset"] == "membership-v1-f7a8bc7dd0922b01"
            assert local["policy"] == ("membership-v6" if phase == 3 else "membership-v5")
            assert not (local["reserved_pairs"] or local["reserved_ms"] or local["unavailable"])
            assert local["assessed"] == (3 if i == 5 and phase == 1 else 2)
            assert local["abstained"] == (2 if i == 1 else 0)
            pairs += local["pairs"]
            tokens += local["tokens"]
    return {"extra_classification_calls": calls, "local_pairs": pairs, "local_tokens": tokens}


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent
    comparison = {name: grade(folder / (name + ".json"), n) for n, name in enumerate(REVISIONS)}
    assert 0 < comparison["after"]["local_pairs"] < comparison["first"]["local_pairs"]
    assert comparison["after"] == comparison["assembled"]
    print(json.dumps(comparison, indent=2))

"""Verify the diagnostic report or a public or synthetic-only replay. Standard library only."""

from collections import Counter
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def check(path):
    reference = json.loads((HERE / "report.json").read_text())
    report = json.loads((path / "report.json").read_text())
    cost = json.loads((path / "cost.json").read_text())
    with (HERE / "probes.tsv").open(encoding="utf-8") as stream:
        pairs = list(csv.DictReader(stream, delimiter="\t"))
    assert len(pairs) == 64
    assert set(Counter(r["family"] for r in pairs).values()) == {8}
    assert len({row[side] for row in pairs for side in ("target", "foil")}) == 128
    assert len({tuple(row[k] for k in ("actor", "verb", "patient", "recipient")) for row in pairs}) == 64
    assert report["selection"] == reference["selection"]
    assert report["weights_sha256"] == reference["weights_sha256"]
    assert report["pipeline"] == reference["pipeline"]
    if set(report["coverage"]) == set(reference["coverage"]):
        assert report == reference
    if not report["coverage"]:
        assert report["token_or_lemma_drift"] == 0
    if (path / "supplement.json").exists():
        supplement = json.loads((path / "supplement.json").read_text())
        original = json.loads((HERE / "supplement.json").read_text())
        assert all(value == original[key] for key, value in supplement.items())
        assert all(c["drift"].get("text", 0) == 0 for c in supplement.values())
        if set(supplement) == set(report["coverage"]) | {"probes"}:
            assert sum(c["drift"].get("lemma", 0) for c in supplement.values()) == report["token_or_lemma_drift"]
    selection = report["selection"]
    wins = {}
    for name, arm in selection["arms"].items():
        outcomes = arm["in_tsv_order"]
        assert len(outcomes) == len(pairs)
        assert Counter(outcomes) == arm["counts"]
        for family, count in arm["by_family"].items():
            assert Counter(o for o, r in zip(outcomes, pairs) if r["family"] == family) == count
        wins[name] = {i for i, result in enumerate(outcomes, 1) if result == "target_only"}
    for comparison, changes in selection["changes"].items():
        left, right = comparison.split("_to_")
        assert wins[right] - wins[left] == set(changes["gains"])
        assert wins[left] - wins[right] == set(changes["losses"])
    documents = 128
    for name, panel in report["coverage"].items():
        assert panel == reference["coverage"][name]
        documents += sum(panel["totals"].values())
        for unit in ("rows", "passages"):
            surface = Counter(panel["surface_" + unit])
            lexical = Counter(panel["lexical_" + unit])
            for field in ("same_subject", "mention", "reference", "third_party_mention"):
                assert surface[field] == lexical[field]
            assert surface["mention"] <= surface["reference"] <= panel["totals"][unit]
            for method in ("direct", "expanded"):
                flags = Counter(panel[method + "_" + unit])
                assert flags["entity_link"] <= surface["mention"]
                assert flags["entity_link_shared_verb"] <= surface["mention_shared_verb"]
        for method in ("direct", "expanded"):
            for unit in ("predicates", "objective_predicates"):
                flags = Counter(panel[method + "_" + unit])
                assert flags["actor"] == flags["actor_only"] + flags["both"]
                assert flags["patient"] == flags["patient_only"] + flags["both"]
                assert flags["actor"] + flags["patient_only"] <= flags["verb"]
    assert report["documents"] == documents
    for worker in cost.values():
        assert worker["documents"] == documents
        assert worker["p95_ms"] >= worker["p50_ms"] > 0
        assert worker["peak_kib"] >= worker["loaded_peak_kib"] > 0
    print(f"Verified 64 paired contrasts, {len(report['coverage'])} panel(s), {documents} documents per worker.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run checks without -O")
    check(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE)

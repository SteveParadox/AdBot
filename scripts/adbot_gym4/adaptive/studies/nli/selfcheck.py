"""Small no-model controls for the diagnostic instruments."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys


def load(name):
    spec = spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    pd, sc = load("predict"), load("score")
    for source, checksum in pd.COMPILER.items():
        pd.verify(args.root / "backend/app" / source, checksum)
    sys.path.insert(0, str(args.root / "backend"))
    from app.agent.adaptive.requirements import compile_request

    graph = compile_request("Find items with property A and property B.")
    assert len(graph.atoms) >= 2
    support = [
        {"atom": i, "refs": [f"p{i}"], "prob": [0.03, 0.93, 0.04]} for i in graph.atoms
    ]
    oppose = {"atom": graph.atoms[-1], "refs": ["pX"], "prob": [0.97, 0.01, 0.02]}
    clash = pd.decide(graph, "observations", [*support, oppose], 0.8)
    assert (
        clash["decision"] == "unknown" and "pX" in clash["refs"] and clash["conflicts"]
    )
    assert pd.decide(graph, "observations", support, 0.8)["decision"] == "match"
    assert pd.decide(graph, "observations", support[:-1], 0.8)["decision"] == "unknown"
    assert (
        pd.decide(graph, "observations", [*support[:-1], oppose], 0.8)["decision"]
        == "nonmatch"
    )
    assert (
        pd.decide(
            graph,
            "linked",
            [dict(atom=None, refs=["opaque"], prob=[0.3, 0.65, 0.05])],
            0.8,
        )["decision"]
        == "unknown"
    )
    assert (
        pd.attribution({"entity": "One"}, {"subject": "ONE", "text": "…"}) == "direct"
    )
    assert (
        pd.attribution({"entity": "One"}, {"subject": "Two", "text": "One."}) == "named"
    )
    assert (
        pd.attribution({"entity": "One"}, {"subject": "Two", "text": "None."})
        == "unlinked"
    )
    triad = [
        dict(
            gold=k,
            decision=k,
            proposal=k,
            right=True,
            strict=True,
            sufficient=True,
            refs={"p"},
            required={"p"},
            prob=[float(label == k) for label in sc.LABELS],
            group=k,
            id=str(i),
        )
        for i, k in enumerate(sc.LABELS)
    ]
    perfect = sc.quality(triad)
    assert perfect["macro_f1"] == 1.0 and perfect["wrong_abstention"]["n"] == 0
    assert sc.confidence(triad)["brier"] == 0.0 and sc.confidence(triad)["ece"] == 0.0
    null = [
        dict(
            item,
            decision="unknown",
            right=item["gold"] == "unknown",
            strict=item["gold"] == "unknown",
        )
        for item in triad
    ]
    abstain = sc.quality(null)
    assert (
        abstain["wrong_abstention"]["rate"] == 1
        and abstain["class"]["match"]["precision"]["rate"] is None
    )
    assert abstain["macro_f1"] == round(1 / 6, 6)
    draws = {a: sc.bootstrap(items) for a, items in {"A": triad, "B": null}.items()}
    pair = sc.compare({"A": triad, "B": null}, "A", "B", draws)
    assert len(pair["regressed"]) == 2 and not pair["corrected"]
    print("Instrument controls passed")


if __name__ == "__main__":
    check()

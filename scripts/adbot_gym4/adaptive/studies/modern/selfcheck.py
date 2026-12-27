"""Synthetic checks. This never runs an ONNX model and needs no answer files."""

from __future__ import annotations

from argparse import ArgumentParser
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from predict import Policy, LABELS, agreement, compiler, pin, setup  # noqa: E402
from assets import verified  # noqa: E402
from score import assess, summarize, paired  # noqa: E402
from seal import check  # noqa: E402


class Stub:
    def __init__(self, values):
        self.values = iter(values)
        self.reads = []

    def run(self, premise, hypotheses, available):
        assert available >= 10 * len(hypotheses)
        self.reads.append((premise, hypotheses))
        result = []
        for _ in hypotheses:
            value = next(self.values)
            result.append([float(label == value) for label in LABELS])
        return result, len(hypotheses) * 10, len(hypotheses) * 10


def verify(root):
    pin(root)
    parsing = compiler(root)
    item = {
        "id": "a",
        "entity": "Élan",
        "objective": "Find circles with a red border.",
        "passages": [
            {"id": "u", "subject": "Other", "text": "There is a circle."},
            {
                "id": "v",
                "subject": "E\u0301lan",
                "text": "Our circle has a red border.",
            },
            {"id": "w", "subject": "Élan", "text": "Our circle has no red border."},
        ],
    }

    def run(method, values, case=item):
        stub = Stub(values)
        decision = Policy(method, *parsing).judge(case, stub)
        assert len(stub.reads) == decision["calls"]
        for premise, hypotheses in stub.reads:
            assert all(h in case["objective"] for h in hypotheses)
            if method != "unfiltered":
                assert item["passages"][0]["text"] not in premise
        return decision

    yes, no, unsure = "match", "nonmatch", "unknown"
    assert run("unfiltered", [yes])["evidence"] == [0, 1, 2]
    assert run("first", [yes])["evidence"] == [1]
    assert run("full", [yes])["evidence"] == [1, 2]
    assert run("full", [], dict(item, entity="Elsewhere"))["label"] == unsure
    assert run("atoms", [yes, unsure])["label"] == unsure
    assert run("atoms", [unsure, no])["label"] == no
    assert run("sources", [yes, yes, yes, no])["label"] == unsure
    assert run("sources", [yes, yes, yes, no])["contradiction"]
    assert run("sources", [unsure, unsure, yes, yes])["evidence"] == [2]
    assert (
        run("sources", [yes] * 8, dict(item, passages=item["passages"] * 3))["reason"]
        == "budget"
    )
    scope = run("scope", [yes])
    combined = agreement(scope, run("atoms", [yes, no]))
    assert (
        combined["label"] == unsure
        and combined["calls"] == 2
        and combined["pairs"] == 3
    )
    key = dict(
        id="a", label=yes, evidence=["v"], domain="synthetic", contradiction=False
    )
    assert assess(item, key, scope)["ok"] and not assess(item, key, scope)["supported"]
    for refs in ([True], [9], [-1], [1, 1]):
        try:
            assess(item, key, dict(scope, evidence=refs))
        except ValueError:
            pass
        else:
            raise AssertionError("invalid citations accepted")
    records = [
        assess(item, dict(key, label=truth), run("first", [truth])) for truth in LABELS
    ]
    total = summarize(records)
    assert total["macro_f1"] == 1 and total["supported"]["n"] == 3
    assert total["cluster"]["macro_f1"]["defined"] == 2000
    assert total["reliability"]["multiclass_brier"] > 0
    modified = records[:-1] + [
        dict(records[-1], ok=False, supported=False, label="error")
    ]
    delta = paired(records, modified)
    assert delta["labels_lost"] == delta["supported_lost"] == 1
    assert summarize(modified)["classes"]["nonmatch"]["recall"]["rate"] == 0
    with TemporaryDirectory(dir=Path.cwd()) as tmp:
        path = Path(tmp) / "dummy"
        path.write_text("invalid")
        try:
            verified(path, ("dummy", path.stat().st_size, "0" * 64))
        except ValueError:
            pass
        else:
            raise AssertionError("invalid assets accepted")
        try:
            check(Path(tmp))
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("nonexistent seal accepted")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    setup()
    verify(parser.parse_args().root.resolve())
    print("Synthetic controls passed")

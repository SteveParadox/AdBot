"""Compact aggregate export. No copyrighted weights, prompts or private test rows."""

from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from predict import METHODS, SPLITS, digest  # noqa: E402
from seal import check  # noqa: E402


def short(data):
    def metric(key):
        value = data[key]
        return [value["n"], value["d"]]

    measures = data["resource"]
    return {
        "matrix": data["table"],
        "macro_f1": data["macro_f1"],
        "cluster": data["cluster"],
        "positive": data["classes"]["match"],
        "contradiction": data["contradiction"],
        "correct": metric("correct"),
        "supported": metric("supported"),
        "evidence_precision": metric("evidence_precision"),
        "issued": metric("issued"),
        "unsupported": metric("unsupported_acceptances"),
        "wrong_abstention": metric("wrong_abstention"),
        "appropriate_abstention": metric("appropriate_abstention"),
        "worst_supported": data["worst_supported"],
        "diagnosis": data["diagnosis"],
        "cpu_us": measures["cpu_us"],
        "wall_us": measures["wall_us"],
        "wall": measures["wall"],
        "calls": measures["calls"],
        "tokens": measures["tokens"],
        "ece": (data["reliability"] or {}).get("top_ece"),
        "brier": (data["reliability"] or {}).get("multiclass_brier"),
    }


def summarize(folder, source):
    commitment = check(folder)
    data = json.loads(source.read_bytes())
    if data["scorer"] != digest(HERE / "score.py") or data["seal"] != digest(
        folder / "sealed.json"
    ):
        raise ValueError("Unrecognized aggregate")
    report = {
        k: data[k] for k in ("scorer", "seal", "inputs", "gold_order", "forecast_order")
    }
    report.update(
        exporter=digest(HERE / "report.py"),
        complete_scores_sha256=digest(source),
        runs={},
        methods={},
    )
    for variant, sha in commitment["runs"].items():
        spec = json.loads((folder / variant / "freeze.json").read_bytes())
        metadata = {
            k: spec[k]
            for k in (
                "revision",
                "model",
                "assets",
                "runtime",
                "max_rss_kib",
                "model_load",
                "compile_load",
                "results",
                "scripts",
            )
        }
        metadata["variant_manifest_sha256"] = sha
        metadata["physical"] = Counter()
        # Agreement is a logical control. Its constituent work was already charged.
        for split in SPLITS:
            for name in METHODS[:-1]:
                values = data["methods"][split][variant]["summary"][name]["resource"]
                metadata["physical"].update(
                    {
                        k: values[k]
                        for k in (
                            "calls",
                            "pairs",
                            "tokens",
                            "padded",
                            "wall_us",
                            "cpu_us",
                        )
                    }
                )
        report["runs"][variant] = metadata
    report["unavailable"] = commitment["unavailable"]
    report["quantization"] = data["quantization"]
    for split, runs in data["methods"].items():
        report["methods"][split] = {}
        for variant, measures in runs.items():
            report["methods"][split][variant] = {
                "changes": measures["changes"],
                "summary": {
                    name: short(row) for name, row in measures["summary"].items()
                },
            }
    return report


def rate(x):
    a, b = x
    return f"{a}/{b}" if b else "—"


def show(result):
    print(
        "| Model | Method | Correct | Exact support | Macro F1 | Match precision | Match recall | Decisive | Unsupported accepts | Wrong abstentions | Contradiction F1 |"
    )
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for variant, experiment in sorted(result.items()):
        for method in METHODS:
            row = experiment["summary"][method]
            state = row["positive"]

            def positive(name):
                return rate([state[name]["n"], state[name]["d"]])

            adverse = (row["contradiction"] or {}).get("f1")
            parts = [
                variant,
                method,
                rate(row["correct"]),
                rate(row["supported"]),
                row["macro_f1"],
                positive("precision"),
                positive("recall"),
                rate(row["issued"]),
                rate(row["unsupported"]),
                rate(row["wrong_abstention"]),
                adverse,
            ]
            print(
                "| "
                + " | ".join(
                    "—" if v is None else f"{v:.3f}" if isinstance(v, float) else str(v)
                    for v in parts
                )
                + " |"
            )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    output = summarize(args.folder, args.source)
    with args.out.open("x") as stream:
        stream.write(
            json.dumps(output, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n"
        )
    for split in SPLITS:
        print("\n### " + split + "\n")
        show(output["methods"][split])

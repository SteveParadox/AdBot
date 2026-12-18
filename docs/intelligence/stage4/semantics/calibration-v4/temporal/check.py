"""Compare the complete temporal replay with v4 using the preregistered scorer."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
REVISION = "0c62150d5c6670c9fd919e4d2a59ce7dc5f21c98"
ORIGINAL = "c7c2d186632763d93571f9e8a131684a08b02331"
MAIN = ("candidate", "candidate_held_catalog", "candidate_held_panel")
RATES = ("precision", "utility", "coverage", "paraphrase_recall", "unknown_recall")
MEASURES = ("macro_f1", "lowest_f1", *RATES)


def decreases(old, new):
    out = []
    for strategy in MAIN:
        for panel, scores in old["scores"][strategy].items():
            candidate = new["scores"][strategy][panel]
            for key in MEASURES:
                if scores[key] is None:
                    continue
                previous, current = scores[key], candidate[key]
                if key in RATES:
                    previous, current = previous["rate"], current["rate"]
                if current < previous:
                    out.append({"strategy": strategy, "panel": panel, "metric": key,
                                "before": previous, "after": current})
    return out


def save(target, value):
    with target.open("x") as stream:
        stream.write(json.dumps(value, indent=2, allow_nan=False) + "\n")


def control_digest(votes):
    data = json.dumps(votes, sort_keys=True, separators=(",", ":"))
    return sha256(data.encode()).hexdigest()


def compare(backend, newdev, signals, out):
    sys.path[:0] = [str(backend.resolve()), str(BASE)]
    from app.agent import membership, membership_signals

    import audit
    import crosscheck
    import reliability
    from report import read_jsonl
    from transfer import ALL, cases

    original = BASE / "results"
    before = json.loads((original / "diagnostics.json").read_text())
    resources = json.loads((signals / "resources.json").read_text())
    if (before["revisions"]["candidate"] != ORIGINAL or resources["revision"] != REVISION
            or membership.POLICY_VERSION != "membership-v4.1"):
        raise ValueError("Wrong source version")
    for module, digest in resources["source_digests"].items():
        if sha256((backend / "app/agent" / f"{module}.py").read_bytes()).hexdigest() != digest:
            raise ValueError("Wrong module digest")
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as scratch:
        run = Path(scratch)
        # Retain the early stages and the original reference. Only the
        # candidate moves to a different frozen snapshot for this run.
        for version in audit.REVISIONS:
            source = signals if version == "candidate" else original / version
            shutil.copytree(source, run / version)
        audit.REVISIONS = {**audit.REVISIONS, "candidate": REVISION}
        audit.report(run, newdev, run)
        crosscheck.compare(run, newdev, run / "independent")
        shutil.copyfile(run / "independent/candidate-score.json", out / "newdev-score.json")
        after = json.loads((run / "diagnostics.json").read_text())
        previous = read_jsonl(original / "predictions.jsonl")
        current = read_jsonl(run / "predictions.jsonl")
        old_votes = read_jsonl(original / "candidate/signals.jsonl")
        new_votes = read_jsonl(run / "candidate/signals.jsonl")
    if previous.keys() != current.keys() or previous.keys() != old_votes.keys() or old_votes.keys() != new_votes.keys():
        raise ValueError("Unpaired decisions")
    if after["exact"] != before["exact"]:
        raise ValueError("Changed literal operation")
    changes = []
    semantic = []
    flagged = 0
    with (out / "predictions.jsonl").open("x") as dest:
        for panel in ALL:
            for item, annotation in cases(panel, newdev):
                key = item["id"]
                first, second = previous[key], current[key]
                if first["truth"] != second["truth"] or first["truth"] != annotation["truth"]:
                    raise ValueError("Changed label")
                vote = {k: second[k] for k in ("id", "panel", "truth", *MAIN) if k in second}
                vote["v4"] = first["candidate"]
                dest.write(json.dumps(vote, separators=(",", ":")) + "\n")
                if item["operation"] != "semantic":
                    continue
                text = " ".join(item["description"].casefold().split())
                temporal = bool(membership_signals._DATED.search(text) or membership_signals._PROPOSED.search(text))
                flagged += temporal
                if old_votes[key] != new_votes[key]:
                    if not temporal:
                        raise ValueError("Non-temporal signal changed")
                    changes.append({**vote, "before": old_votes[key]["method"], "after": new_votes[key]["method"]})
                semantic.append({**vote, **annotation, "reference": first["candidate"]})
    paired = audit.comparisons(semantic, {"reference": before["scores"]["candidate"],
                                         "candidate": after["scores"]["candidate"]})
    control = {
        k: [r["candidate_refit" + suffix] for suffix in ("", "_held_panel", "_held_catalog")]
        for k, r in current.items() if "candidate_refit" in r
    }
    result = {
        "baseline": ORIGINAL, "four_panel_control_digest": control_digest(control), "revision": REVISION,
        "assessments": len(current), "temporal_assessments": flagged, "signal_changes": changes,
        "decreases": decreases(before, after), "comparison_to_v4": paired,
        "comparison_to_v3": after["comparison"],
        "resources": after["resources"]["candidate"], "exact": after["exact"],
        "gates": {k: after["gates"][k] for k in MAIN}, "scores": {k: after["scores"][k] for k in MAIN},
    }
    save(out / "diagnostics.json", result)
    baseline = {**read_jsonl(original / "baseline/signals.jsonl"),
                **read_jsonl(original / "baseline-stress/signals.jsonl")}
    detail = reliability.evaluate(ALL, newdev, {"v3": baseline, "v4": old_votes, "v4.1": new_votes})
    save(out / "reliability.json", detail)
    print(json.dumps({"changed": len(changes), "pooled": paired["pooled"], "decreases": result["decreases"],
                      "gates": result["gates"]["candidate"]}, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--newdev", type=Path, default=BASE.parent / "released-newdev")
    cli.add_argument("--signals", type=Path, default=HERE / "results")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    compare(args.backend, args.newdev, args.signals, args.out)

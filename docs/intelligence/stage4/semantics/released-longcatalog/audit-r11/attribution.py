"""Post-trial accounting from retained evidence. No application code is imported."""
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
AUDIT = runpy.run_path(str(HERE / "audit.py"))
STAGES = {
    "Preparation": ("conflict", "related_only"),
    "Model decision": ("different_offering", "entailment", "reranked_entailment"),
    "Stage unresolved": ("insufficient", "scope"),
}


def describe():
    rows, raw, report = AUDIT["load"]()
    verified = AUDIT["arithmetic"](rows, report)
    semantic = [r for r in rows if r["operation"] == "semantic"]
    literal = [r for r in rows if r["operation"] != "semantic"]
    tasks = AUDIT["buckets"](semantic, "task")
    by_method = AUDIT["buckets"](semantic, "method")
    check = AUDIT["check"]
    check(set(by_method) == {m for members in STAGES.values() for m in members}, "unmapped decision method")
    loss = defaultdict(Fraction)
    for group in tasks.values():
        for label in ("match", "nonmatch"):
            denom = sum((r["prediction"] == label) + (r["truth"] == label) for r in group)
            check(denom > 0, "unsupported F1")
            for row in group:
                if (row["truth"] == label) != (row["prediction"] == label):
                    loss[row["method"]] += Fraction(1, denom * 2 * len(tasks))
    total = sum(loss.values())
    check(total + Fraction(verified["exact_macro_fraction"]) == 1, "loss identity")
    lines = [
        "# Where the semantic score was lost", "",
        "This post-trial analysis uses the recorded final method and original verdict for each judgment. "
        "It adds no candidate calls and changes no labels, thresholds or scores.", "",
        f"The gap from perfect objective-balanced macro F1 was **{float(total):.6f}**. "
        "An incorrect definite verdict on a determinate case contributes a false negative and a false positive. "
        "An abstention on a determinate case contributes a false negative. "
        "A definite verdict on a true unknown contributes a false positive.", "",
        "For each objective and each definite class, allocate every false positive and false negative "
        "a share of 1 / (2TP + FP + FN). Divide each share by the two classes and 26 objectives. "
        "Adding the shares by final method exactly accounts for 1 minus the observed primary score. "
        "The table shows the observed distribution of errors. It cannot predict the benefit of changing a particular rule.", "",
    ]

    def table(groups):
        lines.extend([
            "| Group | Rows | Errors | Determinate abstentions | Wrong definite claims | F1 lost | Share of loss |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        for label, methods in groups:
            selected = [r for m in methods for r in by_method[m]]
            errors = [r for r in selected if r["truth"] != r["prediction"]]
            abstained = sum(r["prediction"] == "unknown" for r in errors)
            contribution = sum(loss[m] for m in methods)
            lines.append(f"| {label} | {len(selected)} | {len(errors)} | {abstained} | {len(errors)-abstained} "
                         f"| {float(contribution):.6f} | {float(contribution/total):.1%} |")
        lines.append("")

    table(STAGES.items())
    lines.extend([
        "The frozen membership implementation emits `conflict` and `related_only` during preparation. "
        "The three model decision methods below follow model scoring. Both `insufficient` and `scope` can "
        "arise at more than one point in the control flow. The worker captured no per-row model-call trace, "
        "so these two methods remain unassigned to a particular stage.", "",
        "## Final decision methods", "",
    ])
    table((f"`{m}`", (m,)) for m in sorted(by_method, key=lambda m: -loss[m]))
    cm = report["summary"]["semantic"]["truth_by_prediction"]
    conflict = by_method["conflict"]
    conflict_abstained = sum(r["truth"] != "unknown" and r["prediction"] == "unknown" for r in conflict)
    lines.extend([
        f"Of {cm['match']['unknown']+cm['nonmatch']['unknown']} determinate abstentions, "
        f"{conflict_abstained} were recorded as conflicts. Of the 150 true matches, "
        f"{cm['match']['unknown']} were left unresolved and {cm['match']['nonmatch']} were rejected. "
        f"Of the 55 asserted semantic matches, {cm['nonmatch']['match']} were true nonmatches and "
        f"{cm['unknown']['match']} were unresolved in the reference.", "",
        "## Evidence accompanying the answers", "",
        "A local excerpt counts when the response contains a nonempty, exact contiguous string from that row’s "
        "name, description, label or a single tag. Each response is joined by its opaque observation ID. "
        "The worker supplied local excerpts without external URLs. This check measures traceability. "
        "It cannot establish whether the cited words support the conclusion.", "",
        "| Operation | Definite verdicts | With a local excerpt | Incorrect despite an excerpt | Abstentions |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for operation, group in [("Semantic",semantic), ("Exact label",[r for r in literal if r["operation"]=="exact_label"]),
                             ("Exact tag",[r for r in literal if r["operation"]=="exact_tag"])]:
        definite = [r for r in group if r["prediction"] != "unknown"]
        excerpt = [r for r in definite if r["evidence"] and any(
            r["evidence"] in piece for piece in [r["name"],r["description"],r.get("label",""),*r.get("tags",[])])]
        wrong = sum(r["truth"]!=r["prediction"] for r in excerpt)
        lines.append(f"| {operation} | {len(definite)} | {len(excerpt)} | {wrong} | {len(group)-len(definite)} |")
    lines.extend(["", f"The worker reported {sum(b['unavailable'] for b in raw['batches'])} unavailable assessments. "
                  "The [raw response](worker-r11/receipts/trial-001/stdout.json) preserves every method and excerpt. "
                  "The [original grade](worker-r11/receipts/trial-001/report.json) lists all missed judgments.", ""])
    return "\n".join(lines)


if __name__ == "__main__":
    print(describe(), end="")

"""Grade local JUnit results and independent provider receipts without dropping failed trials."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
import sys
from xml.etree import ElementTree

LABELS = ("before", "after")


def durations(values):
    ordered = sorted(values)
    return {"samples": len(values), "median_ms": round(median(values), 3),
            "p95_ms": ordered[math.ceil(.95 * len(values)) - 1]}


def matrix(path):
    rows = {}
    for case in ElementTree.parse(path).findall(".//testcase"):
        if case.get("name") in rows or case.find("error") is not None or case.find("skipped") is not None:
            raise ValueError("Unexpected duplicate, error or skipped control")
        rows[case.get("name")] = {"passed": case.find("failure") is None, "seconds": float(case.get("time"))}
    if len(rows) != 53:
        raise ValueError("Incomplete control set")
    return rows


def summarize(source, output):
    output.mkdir(parents=True, exist_ok=True)
    controls = [matrix(source / f"provider-split-{name}.xml") for name in ("final-before", "release53")]
    if list(controls[0]) != list(controls[1]):
        raise ValueError("Control identifiers changed")
    grouped = defaultdict(list)
    for key in controls[0]:
        grouped[key.split("[")[0]].append(key)
    paired = [{"control": key, **dict(zip(LABELS, [part[key] for part in controls], strict=True))}
              for key in controls[0]]
    (output / "matrix.json").write_text(json.dumps(paired, indent=2) + "\n")
    summary = {
        "controls": {name: {"cases": len(keys), **{
            label: sum(part[key]["passed"] for key in keys) for label, part in zip(LABELS, controls, strict=True)
        }} for name, keys in grouped.items()},
        "regressions": [row["control"] for row in paired if row["before"]["passed"] and not row["after"]["passed"]],
        "trials": [], "observed_latency": {},
    }

    # Store identical observations once with every occurrence and its actual
    # latency. No fields are omitted. Row position recovers the original order.
    data = defaultdict(list)
    criteria, first = None, {}
    for prefix in ("", "claims-"):
        for label in LABELS:
            key = prefix + label
            timings = []
            for trial in (1, 2, 3):
                path = source / f"provider-split-{key}-p{trial}.log"
                raw = [line for line in path.read_bytes().splitlines(keepends=True) if line.startswith(b"{")]
                rows = [json.loads(line) for line in raw]
                ids = [(r["case"], r["group"], r["criterion"], r["severity_if_failed"]) for r in rows]
                if criteria is None:
                    criteria = ids
                if criteria != ids or len(set(r["case"] for r in rows)) != 93 or len(rows) != 93:
                    raise ValueError("The independent case list or a criterion changed")
                elapsed = []
                for index, record in enumerate(rows):
                    if record.pop("snapshot") != label:
                        raise ValueError("Incorrect revision label")
                    latency = record.pop("elapsed_ms")
                    if not 0 <= latency < math.inf:
                        raise ValueError("Invalid receipt timing")
                    elapsed.append(latency)
                    data[json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)].append(
                        [key, trial, index, latency]
                    )
                ref = first.setdefault(key, rows)
                if any(r["grade"] != old["grade"] or r["wire"] != old["wire"]
                       for r, old in zip(rows, ref, strict=True)):
                    raise ValueError("Unstable grade or ordered mock request trace")
                timings.extend(elapsed)
                wire = [request for row in rows for request in row["wire"]]
                summary["trials"].append({
                    "version": key, "repeat": trial, "sha256_json_lines": sha256(b"".join(raw)).hexdigest(),
                    "grades": dict(Counter(row["grade"] for row in rows)), "requests": len(wire),
                    "body_bytes": sum(r["size"] for r in wire), **durations(elapsed),
                })
            summary["observed_latency"][key] = durations(timings)
    summary["changed_fields_claimed"] = {
        a["case"]: sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
        for a, b in zip(first["claims-before"], first["claims-after"], strict=True) if a != b
    }
    with (output / "observations.jsonl").open("w") as handle:
        for row, occurrences in data.items():
            handle.write(json.dumps({"observation": json.loads(row), "occurrences": occurrences},
                                    separators=(",", ":"), allow_nan=False) + "\n")
    (output / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    if not all(row["after"]["passed"] for row in paired) or any(r["grade"] != "pass" for r in first["claims-after"]):
        raise SystemExit("The new response controls or claim-aware worker predicates failed")


if __name__ == "__main__":
    summarize(Path(sys.argv[1]), Path(sys.argv[2]))

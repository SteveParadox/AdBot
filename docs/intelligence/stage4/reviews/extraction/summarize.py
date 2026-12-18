"""Grade saved observer outputs and condense local JUnit and resource measurements."""

import argparse
import json
from itertools import permutations
from pathlib import Path
from statistics import median
from xml.etree import ElementTree


ARMS = ("before", "after")
CASES = {"clean", "signed_source", "fragment_source", "signed_field", "signed_pager"}
METRICS = (
    "normalization_seconds", "persistence_seconds", "records_per_second_persistence",
    "total_seconds", "process_cpu_seconds", "peak_python_bytes",
)
HERE = Path(__file__).resolve().parent


def controls(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if len(rows) != len(CASES) or {row["case"] for row in rows} != CASES:
        raise ValueError("Incorrect or duplicate observer cases")
    return {
        row["case"]: (row["error"] is None and row["markers"] == []
                      and (row["case"] != "clean" or row["observed"] == ["save_page", "Frontier"]))
        for row in rows
    }


def local_tests(path):
    """Keep status and elapsed time. Never copy captured logs or machine details."""
    cases = {}
    for test in ElementTree.parse(path).iter("testcase"):
        key = test.attrib["name"]
        if key in cases or not test.attrib["classname"].endswith("test_extraction_privacy"):
            raise ValueError("Unexpected test identity")
        status = next((tag for tag in ("error", "failure", "skipped") if test.find(tag) is not None), "passed")
        cases[key] = {"status": status, "seconds": float(test.attrib["time"])}
    return cases


def collect(directory):
    panel = {arm: local_tests(directory / f"{arm}.xml") for arm in ARMS}
    pairs = []
    for pair in range(1, 6):
        order = ARMS if pair % 2 else ARMS[::-1]
        trials = {arm: json.loads((directory / f"timing-{pair}-{arm}.json").read_text()) for arm in order}
        pairs.append({"order": list(order), **trials})
    (directory / "fixtures.json").write_text(json.dumps(panel, indent=2) + "\n")
    (directory / "costs.json").write_text(json.dumps(pairs, indent=2) + "\n")


def report(directory):
    panel = json.loads((directory / "fixtures.json").read_text())
    pairs = json.loads((directory / "costs.json").read_text())
    if len(panel["before"]) != 32 or set(panel["before"]) != set(panel["after"]) or len(pairs) != 5:
        raise ValueError("Incomplete comparison")
    for arm in ARMS:
        outcome = controls(directory / f"{arm}.jsonl")
        trials = [pair[arm] for pair in pairs]
        tests = list(panel[arm].values())
        print(arm, "observer", sum(outcome.values()), "/", len(outcome))
        print("tests", {status: sum(test["status"] == status for test in tests)
                        for status in ("passed", "failure", "error", "skipped")})
        for row in trials:
            if row["errors"] or row["records"] != 1000 or any(row["exports"][k]["rows"] != 1000 for k in ("csv", "json")):
                raise ValueError("Incorrect clean benchmark output")
        for metric in METRICS:
            values = [row[metric] for row in trials]
            # With five trials the nearest-rank 95th percentile is the maximum.
            print(f"{metric:35} median {median(values):.3f}   p95 {max(values):.3f}")
        profile = json.loads((directory / f"{arm}-cpu.json").read_text())
        cpu = sorted(ns / 1e6 for ns in profile["cpu_ns"])
        if (len(cpu), profile["unique_inputs"], profile["repetitions"], profile["batch"]) != (30, 1000, 3, 100):
            raise ValueError("Incomplete CPU diagnostic")
        print(f"CPU ms per 100 rows                  median {median(cpu):.3f}   p95 {cpu[28]:.3f}")


def paired_windows(path):
    record = json.loads(path.read_text())
    rows = record["cpu_ns"]
    arms = ("before", "after", "batch")
    if (record["unique_inputs"], record["batch"], record["repetitions"]) != (1000, 100, 6):
        raise ValueError("Unexpected capture workload")
    if [tuple(row["order"]) for row in rows] != list(permutations(arms)) * 10:
        raise ValueError("Incomplete or unbalanced capture comparison")
    for arm in arms:
        times = sorted(row[arm] / 1e6 for row in rows)
        print(f"{arm:10} paired CPU ms per 100 rows median {median(times):.3f}   p95 {times[56]:.3f}")
    savings = [100 * (1 - row["batch"] / row["after"]) for row in rows]
    print(f"Median CPU saving vs privacy pin {median(savings):.2f}%, faster in {sum(s > 0 for s in savings)}/60")


def independent_windows(path):
    rows = [json.loads(line) for line in path.read_text().splitlines() if line]
    runs = [row for row in rows if row["rotation"] > 0]
    arms = ("before", "after", "batch")
    orders = [tuple(row["arm"] for row in runs if row["rotation"] == i) for i in range(1, 7)]
    if set(orders) != set(permutations(arms)) or len(runs) != 18:
        raise ValueError("Incorrect independent process rotation")
    for arm in arms:
        times = sorted(ns / 1e6 for row in runs if row["arm"] == arm for ns in row["cpu_ns"])
        if len(times) != 180:
            raise ValueError("Missing independent process samples")
        print(f"{arm:10} independent CPU ms per 100 rows median {median(times):.3f}   p95 {times[170]:.3f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", type=Path, help="Directory with two JUnit XML files, probe outputs and ten timings")
    parser.add_argument("--paired", type=Path, help="Grade only the output of a three-tree windows.py run")
    args = parser.parse_args()
    if args.paired:
        paired_windows(args.paired)
    elif args.collect:
        collect(args.collect)
        report(args.collect)
    else:
        report(HERE)
        independent_windows(HERE / "windows.jsonl")
        paired_windows(HERE / "windows-paired.json")

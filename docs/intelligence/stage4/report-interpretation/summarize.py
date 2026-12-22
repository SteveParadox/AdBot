"""Release the synthetic panel's measurements without raw worker or test logs."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import re
from xml.etree import ElementTree


def group(name):
    if name.startswith("test_bound_request_"):
        return "accepted"
    if name.startswith("test_unverified_"):
        return "abstain"
    if name.startswith("test_one_total_"):
        return "distributed"
    if name.startswith("test_rate_output_"):
        return "rate_output_count"
    if name.startswith("test_inferred_geography_"):
        return "browser_ambiguous"
    if "shortfall" in name:
        return "browser_shortfall"
    if name.startswith(("test_company_report", "test_scholarship_catalog")):
        return "browser_complete"
    raise ValueError("Unexpected trial in the panel")


def trial(case):
    name = case.attrib["name"]
    failure = case.find("failure")
    outcome = "pass"
    if case.find("skipped") is not None:
        outcome = "skipped"
    elif case.find("error") is not None:
        outcome = "error"
    elif failure is not None:
        message = failure.attrib.get("message", "")
        outcome = "admission_503" if "503 == 201" in message and "configured AI provider" in message else "fail"
    result = {"probe": name, "group": group(name), "outcome": outcome, "pytest_s": float(case.attrib["time"])}
    for item in case.findall("properties/property"):
        key = item.attrib["name"]
        raw = item.attrib["value"]
        if key in {"status", "outcome"}:
            value = raw
        elif key in {"verified_rows", "required_count", "drafts", "source_pages", "duplicates", "model_calls",
                     "input_tokens", "output_tokens", "http_requests", "effectful_requests", "observed_steps",
                     "worker_seconds"}:
            value = None if raw == "None" else json.loads(raw)
        else:
            raise ValueError("Unexpected measurement")
        result.setdefault("worker", {})[key] = value
    return result


def profile(suite):
    cases = suite.findall("testcase")
    if len(cases) != 1 or any(cases[0].find(key) is not None for key in ("error", "failure", "skipped")):
        raise ValueError("The projection cost probe must complete successfully")
    values = json.loads(cases[0].find("properties/property[@name='job_page']").attrib["value"])
    if set(values) != {"queued", "completed", "failed", "all"}:
        raise ValueError("Expected the four summary cohorts")
    for item in values.values():
        if set(item) != {"jobs", "samples", "python_peak_bytes"} or type(item["jobs"]) is not int:
            raise ValueError("Unexpected projection metrics")
        for key in ("samples", "python_peak_bytes"):
            if set(item[key]) != {"original", "revised"}:
                raise ValueError("Unexpected projection comparison")
        if any(type(value) is not int for value in item["python_peak_bytes"].values()):
            raise ValueError("Expected numeric byte counts")
        for samples in item["samples"].values():
            if len(samples) != 20 or any(set(row) != {"wall_ms", "cpu_ms"} or not all(
                    isinstance(n, (int, float)) for n in row.values()) for row in samples):
                raise ValueError("Expected paired numeric times")
    return values


def matched_worker(suite, path):
    cases = [trial(case) for case in suite.findall("testcase")]
    if ([item["probe"] for item in cases] != ["test_company_report[control_complete]",
                                            "test_company_report[control_shortfall]"]
            or any(item["outcome"] != "pass" for item in cases)):
        raise ValueError("Expected the two matched controls")
    prefix = "worker_usage "
    with path.open() as stream:
        raw, = (line.removeprefix(prefix) for line in stream if line.startswith(prefix))
    values = json.loads(raw)
    if set(values) != {"pytest", "waited_children"} or not all(
            set(row) == {"user_s", "system_s", "peak_kib"} and all(isinstance(n, (int, float)) for n in row.values())
            for row in values.values()):
        raise ValueError("Expected per-process timer data")
    return {"trials": cases, "process_groups": values}


def regression(suite):
    """Summarize executed repository checks without copying parameters or logs."""
    counts = Counter()
    modules = {}
    for case in suite.findall("testcase"):
        match = re.fullmatch(r"tests\.(test_[a-z0-9_]+)(?:\.\w+)*", case.attrib["classname"])
        if not match:
            raise ValueError("Unexpected test module")
        outcome = next((tag for tag in ("error", "failure", "skipped") if case.find(tag) is not None), "pass")
        modules.setdefault(match[1], Counter())[outcome] += 1
        counts[outcome] += 1
    if not counts or counts.total() != int(suite.attrib["tests"]) or any(
            counts[tag] != int(suite.attrib[field])
            for tag, field in (("error", "errors"), ("failure", "failures"), ("skipped", "skipped"))):
        raise ValueError("Inconsistent suite totals")
    return {"selected": counts, "by_module": modules}


def main():
    parser = ArgumentParser()
    parser.add_argument("junit", type=Path)
    parser.add_argument("revision")
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument("--profile", action="store_true")
    comparison.add_argument("--regression", action="store_true", help="Aggregate selected repository tests by module")
    comparison.add_argument("--matched", type=Path, help="Captured output from the worker resource plugin")
    parser.add_argument("--resources", type=Path, help="Optional JSON object from the local process timer")
    args = parser.parse_args()
    suite = ElementTree.parse(args.junit).getroot().find("testsuite")
    result = {"revision": args.revision, "pytest_s": float(suite.attrib["time"])}
    if args.profile:
        result["cohorts"] = profile(suite)
    elif args.regression:
        result.update(regression(suite))
    elif args.matched:
        result.update(matched_worker(suite, args.matched))
    else:
        probes = [trial(case) for case in suite.findall("testcase")]
        if len(probes) != 50 or len({row["probe"] for row in probes}) != len(probes):
            raise ValueError("Expected the full registered diagnostic")
        counts = {}
        for row in probes:
            counts.setdefault(row["group"], Counter())[row["outcome"]] += 1
        result.update(counts=counts, trials=probes)
    if args.resources:
        data = json.loads(args.resources.read_text())
        if data["sha"] != args.revision:
            raise ValueError("Timer revision mismatch")
        result["process"] = {k: data[k] for k in ("at", "elapsed_s", "max_rss_kib", "user_s", "system_s", "rc")}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

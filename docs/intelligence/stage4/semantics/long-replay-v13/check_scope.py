"""Report unresolved supplemental controls. Return nonzero if a tested violation remains."""
from collections import Counter
import json
from pathlib import Path
import runpy
import sys

FIXED = runpy.run_path(str(Path(__file__).resolve().with_name("scope.py")))


def failed_cases(raw):
    direct = raw["deterministic_only"]
    expected = [("unknown", text) for text in FIXED["DISPUTED"]] + [("match", text) for text in FIXED["SUPPORTED"]]
    for i, (item, (needed, note)) in enumerate(zip(direct, expected, strict=True)):
        if item["description"] != (FIXED["CLAIM"] + " " + note).strip() or item["expected"] != needed:
            raise ValueError("control changed")
        if (item["actual"]["id"] != "inspection" or item["literal"]["id"] != "literal"
                or item["literal"]["method"] != "exact_tag" or item["actual"]["method"] == "unavailable"):
            raise ValueError("operation or recording changed")
        if item["actual"]["prediction"] != needed:
            yield f"statement_{i}"
        if item["literal"]["prediction"] != "match":
            yield f"tag_{i}"
    simulated = raw["simulated"]
    if set(simulated["asides"]) != set(FIXED["ASIDES"]) or simulated["parameters"] != list(map(list, FIXED["GRID"])):
        raise ValueError("diagnostic grid changed")
    base = "We sell thread."
    tests = {"unmodified": (base, simulated["unmodified"])}
    for key in FIXED["ASIDES"]:
        for order in ("before", "after"):
            note = FIXED["ASIDES"][key]
            expected_text = note + " " + base if order == "before" else base + " " + note
            tests[f"{key}_{order}"] = (expected_text, simulated["asides"][key][order])
    for key, (expected_text, test) in tests.items():
        if test["description"] != expected_text or len(test["answers"]) != len(FIXED["GRID"]):
            raise ValueError("incomplete diagnostic")
        for verdict, method, calls in test["answers"]:
            if verdict not in {"match", "nonmatch", "unknown"} or method == "unavailable" or not 0 <= calls <= 8:
                raise ValueError("unavailable or invalid answer")
            if verdict == "match":
                yield key


if __name__ == "__main__":
    failures = Counter(failed_cases(json.loads(Path(sys.argv[1]).read_bytes())))
    print(json.dumps(failures, sort_keys=True))
    raise SystemExit(int(bool(failures)))

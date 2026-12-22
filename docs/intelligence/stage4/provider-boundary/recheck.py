"""Replay the accounting fixes against their original failure commits and pinned tests."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from xml.etree import ElementTree

from replay import git, HERE
from summarize import durations

FINAL = "f42ad20714c35f251c633490d150c1940bd87d2f"
REJECT = "tests/test_model_rejection_usage.py"
LEDGER = "tests/test_provider_settlement.py"
REFUSAL = "tests/test_model_refusal_metadata.py"
PAIRS = (
    ("mixed18", "7d0f68c58aa187a52a05924693c88cd575385586", "943c5f46a7879905d585d11b2206429255b66b70", [REFUSAL]),
    ("charges", "7a43ad079429d2df92f8e55449846cf3676a301d", "e849b9ed1047d23ddf10fc0661dc2730e3c71108", [REJECT]),
    ("durable", "bbac5711d20b04eee393fb144aeb588c6f2c74a5", "ec76bdbcab013d6f0e72d3027ca4a8667584d562", [LEDGER, REJECT]),
    ("callbacks", "2cc654a7224ed25401c3e918a24d9bfe1251c64c", "2160bb6576a400b6dd7c3710c846c086149b6793", [LEDGER]),
    ("native-drain", "62ee48ea4b33e5da8a70cb895fece6e1bab087fd", "1408258a7c9a25f7dfd62cc3f12309404302e003", [LEDGER]),
    ("stopped-wire", "31ef3b528f2a97f5f2ad15703e7ad0d62db469ad", FINAL, [LEDGER, "-k", "inflight_stop"]),
)


def replay(location):
    location.mkdir(parents=True)
    env = {"PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    for name, before, after, selection in PAIRS:
        for label, revision in (("red", before), ("green", after)):
            with tempfile.TemporaryDirectory() as tmp:
                raw = git("archive", "--format=tar", revision, "backend")
                with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
                    archive.extractall(tmp, filter="data")
                prefix = f"provider-split-{name}-{label}"
                with (location / (prefix + ".log")).open("xb") as stream:
                    run = subprocess.run(
                        [sys.executable, "-B", "-m", "pytest", "--tb=short", "-q", "-m", "not browser",
                         *selection, "--junitxml=" + str(location / (prefix + ".xml"))],
                        cwd=Path(tmp) / "backend", env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=600,
                    )
                if run.returncode not in (0, 1):
                    raise ValueError(f"Test runner failed at {prefix}")
                if revision == FINAL:
                    for trial in (1, 2, 3):
                        path = location / f"provider-split-final-claims-p{trial}.log"
                        with path.open("xb") as stream:
                            subprocess.run(["taskset", "-c", str(min(os.sched_getaffinity(0))),
                                            sys.executable, "-IB", str(HERE / "with_claims.py"), "after"],
                                           cwd=Path(tmp) / "backend", env=env, stdout=stream,
                                           stderr=subprocess.STDOUT, check=True, timeout=600)


def outcomes(path):
    rows = {}
    for item in ElementTree.parse(path).findall(".//testcase"):
        key = item.get("classname") + "::" + item.get("name")
        if key in rows or item.find("skipped") is not None or item.find("error") is not None:
            raise ValueError(f"Duplicate, unavailable or invalid test at {path.name}")
        rows[key] = {"passed": item.find("failure") is None, "seconds": float(item.get("time"))}
    if not rows:
        raise ValueError("No controls")
    return rows


def record(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    matrix, periods = [], []
    for name, before, after, selection in PAIRS:
        files = ["backend/" + x for x in selection if x.endswith(".py")]
        if git("diff", "--name-only", before, after, "--", *files):
            raise ValueError("Test files changed within a comparison")
        cases = [outcomes(source / f"provider-split-{name}-{label}.xml") for label in ("red", "green")]
        if list(cases[0]) != list(cases[1]):
            raise ValueError("Controls differ")
        matrix.extend({"stage": name, "test": key, "before": cases[0][key], "after": cases[1][key]} for key in cases[0])
        periods.append({
            "stage": name, "before": before, "after": after, "selection": selection,
            "sha256": {p: sha256(git("show", f"{before}:{p}")).hexdigest() for p in files},
            "passed_before": sum(r["passed"] for r in cases[0].values()),
            "passed_after": sum(r["passed"] for r in cases[1].values()), "total": len(cases[0]),
        })
    write_lines(destination / "retests.jsonl", matrix)
    probes = []
    data, elapsed = defaultdict(list), []
    original = [json.loads(line)["observation"] for line in
                (HERE / "receipts/observations.jsonl").read_text().splitlines()]
    criteria = {r["case"]: (r["criterion"], r["group"], r["severity_if_failed"]) for r in original}
    for trial in (1, 2, 3):
        path = source / f"provider-split-final-claims-p{trial}.log"
        raw = [line for line in path.read_bytes().splitlines(keepends=True) if line.startswith(b"{")]
        rows = [json.loads(line) for line in raw]
        if len(rows) != 93 or {r["case"]: (r["criterion"], r["group"], r["severity_if_failed"])
                              for r in rows} != criteria:
            raise ValueError("Independent panel differs")
        usage, wire = Counter(), []
        for index, row in enumerate(rows):
            if row.pop("snapshot") != "after":
                raise ValueError("Incorrect snapshot")
            latency = row.pop("elapsed_ms")
            elapsed.append(latency)
            data[json.dumps(row, sort_keys=True)].append([trial, index, latency])
            wire.extend(row["wire"])
            for counters in row["usage"]:
                usage.update(counters)
        probes.append({"repeat": trial, "sha256_json_lines": sha256(b"".join(raw)).hexdigest(),
                       "grades": dict(Counter(r["grade"] for r in rows)), "requests": len(wire),
                       "body_bytes": sum(r["size"] for r in wire), "observed_usage": dict(usage),
                       **durations(elapsed[-93:])})
    observations = []
    for key, locations in data.items():
        row = json.loads(key)
        # Reuse exact existing records. Preserve any novel observation in full.
        ref = {"original_line": original.index(row) + 1} if row in original else {"observation": row}
        observations.append({**ref, "occurrences": locations})
    write_lines(destination / "recheck-observations.jsonl", observations)
    summary = {"revision": FINAL, "paired": periods, "claims": probes, "timing": durations(elapsed)}
    (destination / "followup.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    if (not all(x["after"]["passed"] for x in matrix)
            or not all(x["grades"] == {"pass": 93} for x in probes)):
        raise SystemExit("One or more rerun controls failed")


def write_lines(path, rows):
    path.write_text("".join(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n" for row in rows))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("location", type=Path)
    path = cli.parse_args().location.resolve()
    replay(path)
    record(path, path / "receipts")

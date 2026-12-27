"""Verify frozen public sample predictions, then open public keys and write aggregates."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import random
from pathlib import Path
from statistics import median

from scripts.adbot_gym4.adaptive import grade, trial
from run import SAMPLES, SEED, LIMITS, decision, digest, dump, save, sources


def read(p):
    return json.loads(p.read_bytes())


def verify(folder):
    frozen = read(folder / "freeze.json")
    expected = {name: digest(folder / name) for name in
                ["registration.json", "runtime.json", "predictions.jsonl"]}
    if expected != frozen["sha256"]:
        raise ValueError("changed freeze")
    registration = read(folder / "registration.json")
    if (registration["sources"] != sources() or registration["seed"] != SEED or
            registration["samples"] != SAMPLES):
        raise ValueError("changed registration")
    runtime = read(folder / "runtime.json")
    if "continuation_sha256" in runtime:
        script = Path(__file__).resolve().parent
        marker = folder / "continuation.json"
        if digest(marker) != runtime["continuation_sha256"]:
            raise ValueError("changed continuation marker")
        amendment = read(marker)
        lines = (folder / "predictions.jsonl").read_bytes().splitlines(keepends=True)
        prefix = b"".join(lines[:amendment["prefix_rows"]])
        if (sha256(prefix).hexdigest() != amendment["prefix_sha256"]
                or digest(script / "SCHEDULING.md") != amendment["scheduling"]
                or digest(script / "resume.py") != amendment["source"]
                or not 0 < amendment["extra_s"] <= 5400):
            raise ValueError("changed initial decisions, schedule or continuation code")
        if "checkpoint_sha256" in amendment:
            marker = folder / "checkpoint.json"
            before = read(marker)
            if (digest(marker) != amendment["checkpoint_sha256"]
                    or digest(script / "FOLLOWUP.md") != amendment["followup"]
                    or before["registration_sha256"] != expected["registration.json"]
                    or before["prefix_rows"] != amendment["prefix_rows"]
                    or before["prefix_sha256"] != amendment["prefix_sha256"]
                    or before["inputs"] != runtime["inputs"]):
                raise ValueError("changed OOM checkpoint")
            if any(before["observed_memory"][k] != amendment["fresh_memory"][k] or
                   before["observed_memory"][k] != runtime["memory"][k] for k in ("oom", "oom_kill")):
                raise ValueError("new OOM event")
    for split in SAMPLES:
        path = trial.HERE / "public" / split / "inputs.jsonl"
        if digest(path) != runtime["inputs"][split]:
            raise ValueError("changed public inputs")
    records = {k: {} for k in ("compact", "control")}
    spend = defaultdict(Counter)
    for line in (folder / "predictions.jsonl").read_bytes().splitlines():
        record = json.loads(line)
        arm, result = record["arm"], record["result"]
        key = (record["split"], record["i"])
        if key in records[arm] or ("error" in result) == ("actual" in result):
            raise ValueError("invalid decision count")
        records[arm][key] = result
        tokens = (sum(result["usage"].values()) if "usage" in result else 8192 * result["calls"])
        spend[key].update(seconds=result["elapsed_us"] / 1e6, max_calls=result["calls"],
                          max_tokens=tokens)
        if any(n > LIMITS[k] for k, n in spend[key].items()):
            raise ValueError("budget exceeded")
    indices = [(s, i) for s, n in SAMPLES.items() for i in range(n)]
    if list(records["compact"]) != indices:
        raise ValueError("compact arm incomplete or reordered")
    random.Random(SEED).shuffle(indices)
    if list(records["control"]) != indices[:len(records["control"])]:
        raise ValueError("control arm not a seeded prefix")
    return records, dict(max_seconds=round(max(v["seconds"] for v in spend.values()), 6),
                         max_calls=max(v["max_calls"] for v in spend.values()),
                         upper_bound_tokens=max(v["max_tokens"] for v in spend.values()))


def inputs_and_keys(split):
    folder = trial.HERE / "public" / split
    cases = list(map(trial.parse, (folder / "inputs.jsonl").read_bytes().splitlines()))
    keys = list(map(trial.parse, (folder / "keys.jsonl").read_bytes().splitlines()))
    by_id = {k["id"]:k for k in keys}
    if not (len(cases) == len(keys) == len(by_id) == len({x["id"] for x in cases}) == SAMPLES[split]):
        raise ValueError("nonunique or incomplete cases")
    return cases, [by_id[c["id"]] for c in cases], digest(folder / "keys.jsonl")


def validate(cases, predictions, compact):
    for case, prediction in zip(cases, predictions, strict=True):
        if "error" in prediction:
            continue
        actual = prediction["actual"]
        if compact:
            verdict = dict(match="MATCH", nonmatch="REFUTED",
                           unknown="CONFLICT" if actual["contradiction"] else "UNKNOWN")[actual["label"]]
            parts = [verdict] + [f"+{i}" for i in actual["support"]] + [f"-{i}" for i in actual["oppose"]]
            if decision(" ".join(parts), len(case["passages"])) != actual:
                raise ValueError("inconsistent citations")
        elif actual["contradiction"] != (actual["label"] == "nonmatch"):
            raise ValueError("inconsistent control flag")


def describe(cases, keys, predictions, complete=True):
    if complete:
        report, judged = grade.grade(cases, keys, predictions)
        report.pop("by_domain")
    else:
        judged = [grade.check(x, y, z) for x, y, z in zip(cases, keys, predictions, strict=True)]
        report = grade.summary(judged)
    report.pop("roles")
    timing = [p["elapsed_us"] for p in predictions]
    tokens = Counter()
    for p in predictions:
        tokens.update(p.get("usage", {}))
    counts = [sum(p["usage"].values()) for p in predictions if "usage" in p]
    report["resource"] = dict(total_us=sum(timing), max_us=max(timing), calls=sum(p["calls"] for p in predictions),
                              token_counts=tokens, usage_present=len(counts),
                              median_reported_tokens=median(counts) if counts else None,
                              max_reported_tokens=max(counts,default=None),
                              errors=Counter(p["error"] for p in predictions if "error" in p))
    report["unresolved_conflict"] = grade.ratio(
        sum(r["adverse"] and r["gold"] == r["label"] == "unknown" and r["contradiction"] and r["supported"]
            for r in judged),
        sum(r["adverse"] and r["gold"] == "unknown" for r in judged))
    report["supported_by_class"] = {
        label: grade.ratio(sum(r["gold"] == label and r["supported"] for r in judged),
                           sum(r["gold"] == label for r in judged))
        for label in grade.LABELS}
    return report, judged


def changes(left, right, field):
    names = {(True, True):"both_correct", (False, False):"both_wrong",
             (False, True):"gained", (True, False):"lost"}
    counts = Counter(names[a[field], b[field]] for a, b in zip(left, right, strict=True))
    return {v:counts[v] for v in names.values()} | dict(delta=round((counts["gained"]-counts["lost"])/len(left),6))


def macro_delta(left, right):
    scores = [grade.classes(matrix)[1] for matrix in (left, right)]
    return None if None in scores else round(scores[1]-scores[0], 6)


def compare(left, right):
    domains = defaultdict(list)
    for a, b in zip(left, right, strict=True):
        if a["id"] != b["id"] or a["domain"] != b["domain"] or a["gold"] != b["gold"]:
            raise ValueError("unpaired rows")
        domains[a["domain"]].append((a, b))
    result = dict(n=len(left), domains=len(domains), correct=changes(left, right, "exact"),
                  correct_with_evidence=changes(left, right, "supported"),
                  macro_f1_delta=macro_delta(grade.confusion(left), grade.confusion(right)))
    if len(domains) < 2:
        return result
    units = []
    for domain in sorted(domains):
        a, b = zip(*domains[domain])
        units.append((len(a), sum(r["supported"] for r in b)-sum(r["supported"] for r in a),
                      grade.confusion(a), grade.confusion(b)))
    rng = random.Random(SEED)
    support, macro = [], []
    for _ in range(trial.RULES["bootstrap"]):
        n = net = 0
        a, b = Counter(), Counter()
        for _ in units:
            count, change, x, y = rng.choice(units)
            n += count
            net += change
            a.update(x)
            b.update(y)
        support.append(round(net/n, 6))
        effect = macro_delta(a,b)
        if effect is not None:
            macro.append(effect)
    result["domain_bootstrap"] = {name:dict(used=len(values), interval95=grade.interval(values))
                                  for name, values in [("correct_with_evidence_delta",support),
                                                       ("macro_f1_delta",macro)]}
    return result


def score(folder):
    records, maxima = verify(folder)
    checkpoint = read(folder / "checkpoint.json") if (folder / "checkpoint.json").exists() else {}
    initial = set(list(records["compact"])[:checkpoint.get("prefix_rows", 0)])
    report = dict(freeze_sha256=digest(folder / "freeze.json"), grader_sha256=digest(Path(__file__)),
                  combined_maxima=maxima, samples={})
    for split, n in SAMPLES.items():
        cases, keys, key_sha = inputs_and_keys(split)
        main = [records["compact"][split, i] for i in range(n)]
        validate(cases, main, True)
        compact, judged = describe(cases, keys, main)
        result = dict(compact=compact, public_key_sha256=key_sha)
        if initial:
            result["compact_by_session"] = {}
            for session, original in (("initial",True),("followup",False)):
                members = [i for i in range(n) if ((split,i) in initial) == original]
                if members:
                    part = [judged[i] for i in members]
                    result["compact_by_session"][session] = dict(
                        n=len(part), correct=sum(r["exact"] for r in part),
                        correct_with_evidence=sum(r["supported"] for r in part),
                        macro_f1=grade.classes(grade.confusion(part))[1],
                        errors=sum("error" in main[i] for i in members),
                        elapsed_us=sum(main[i]["elapsed_us"] for i in members))
        paired = [i for i in range(n) if (split, i) in records["control"]]
        if paired:
            other = [records["control"][split, i] for i in paired]
            subset = [cases[i] for i in paired]
            validate(subset, other, False)
            paired_keys = [keys[i] for i in paired]
            result["control"], control = describe(subset, paired_keys, other,
                                                   complete=len(paired)==n)
            if len(paired) < n:
                result["paired_compact"], _ = describe(subset, paired_keys, [main[i] for i in paired],
                                                       complete=False)
            result["paired_compact_minus_control"] = compare(control, [judged[i] for i in paired])
        report["samples"][split] = result
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    report = score(args.folder)
    if args.verify_only:
        if dump(report) != (args.folder / "scores.json").read_text().strip():
            raise ValueError("score replay mismatch")
    else:
        save(args.folder, "scores.json", report)
    print(dump({s:r.get("paired_compact_minus_control") for s,r in report["samples"].items()}))

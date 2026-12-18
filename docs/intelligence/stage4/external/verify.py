"""Audit the redacted measurements offline. Does not import AdBot or contact a service."""

import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


def fraction(x, n):
    """Nominal Wilson 95% marginal interval. Repeated trials are correlated."""
    if n == 0:
        return None
    z = 1.959963984540054
    center = (x + z * z / 2) / (n + z * z)
    radius = z * math.sqrt(x * (n - x) / n + z * z / 4) / (n + z * z)
    return {
        "n": n,
        "positive": x,
        "rate": round(x / n, 5),
        "wilson": [
            round(max(0, center - radius), 5),
            round(min(1, center + radius), 5),
        ],
    }


def durations(samples):
    return {
        "p50_s": round(statistics.median(samples), 4),
        "p95_s": sorted(samples)[math.ceil(0.95 * len(samples)) - 1],
        "total_s": round(sum(samples), 3),
    }


def control_grade(data, reference):
    rows = data["extractions"]
    assert len(rows) == 9 and len(
        {(r["target"], r["repetition"]) for r in rows}
    ) == len(rows)
    assert set(data["inputs"]) == set(reference)
    for name, entry in data["inputs"].items():
        pages = entry.get("pages", [entry])
        assert entry["content_hash_unchanged"] and entry.get(
            "reference_rows_unchanged", True
        )
        assert entry.get("facts_unchanged", True) and entry.get(
            "record_hashes"
        ) == reference[name].get("record_hashes")
        for a, b, c in zip(
            pages,
            entry["recheck"],
            reference[name].get("pages", [reference[name]]),
            strict=True,
        ):
            for key in ("url", "status", "sha256"):
                assert a[key] == b[key] == c[key]
            assert a["status"] == 200
    for r in rows:
        spec = data["inputs"][r["target"]]
        assert r["status"] == "completed" and not r["error_message"]
        assert len(r["exports"]) == 2
        assert all(e["status"] == 200 for e in r["exports"].values())
        for stats in [r["api"], *(e["comparison"] for e in r["exports"].values())]:
            assert stats["exact_multiset"] and stats["row_set_digest"] == digest(
                spec["record_hashes"]
            )
            assert (
                stats["expected"]
                == stats["unique"]
                == stats["exact_rows"]
                == stats["rows"]
                == len(spec["record_hashes"])
            )
            assert stats["missing"] == stats["unexpected"] == stats["duplicates"] == 0
            assert (
                stats["exact_fields"]
                == stats["fields_checked"]
                == stats["rows"] * len(spec["field_names"])
            )
    return {
        "worker": durations([r["worker_s"] for r in rows]),
        "rows": sum(r["api"]["rows"] for r in rows),
        "fields": sum(r["api"]["exact_fields"] for r in rows),
        "pages": sum(len(r["pages"]) for r in rows),
        "exports": sum(len(r["exports"]) for r in rows),
        "duplicates": sum(r["api"]["duplicates"] for r in rows),
    }


def grade(path, reference):
    pre = load(path / "preflight.json")
    assert pre["http"] == 200 and pre["model"] == "openai/gpt-oss-20b"
    trace = load(path / "new-grades.json")
    controls = load(path / "extraction-grades.json")
    assert controls["revision"] == trace["revision"]
    runs = trace["agent_runs"]
    for spec, row in zip(load(HERE / "protocol.json"), runs, strict=True):
        assert all(row[k] == v for k, v in spec.items())
        assert (
            not row["stop"]
            and len(row["provider_calls"])
            == row["dispatches"]
            <= spec["dispatch_limit"]
        )
        assert row["passed"] == (
            row["status"] == "completed"
            and row["has_expected_answer"]
            and row["grounded"]
            and row["verified"]
        )
        if row["grounded"]:
            assert row["cited"] and all(
                c["matches_saved_step"] and c["matches_source"] for c in row["cited"]
            )
        compact = lambda text: "".join(text.lower().split())
        assert row["has_expected_answer"] == all(
            compact(v) in compact(row["claim_text"]) for v in spec["expected_terms"]
        )
    cites = [c for r in runs for c in r["cited"]]
    calls = [c for r in runs for c in r["provider_calls"]]
    actions = [a["action"] for r in runs for a in r["actions"]]
    usages = {k: sum(c.get(k, 0) for c in calls) for k in ("input", "output")}
    for k, v in usages.items():
        assert v == trace["groq_summary"][k + "_tokens"]
    n = len(runs)
    done = sum(r["status"] == "completed" for r in runs)
    strict = sum(r["passed"] for r in runs)
    assert strict == trace["groq_summary"]["strict_passes"]
    tasks = {r["objective"] for r in runs}
    stable = sum(
        all(r["passed"] for r in runs if r["objective"] == name) for name in tasks
    )
    return {
        "commit": trace["revision"],
        "cases": n,
        "distinct": len(tasks),
        "all_attempts_pass_by_objective": fraction(stable, len(tasks)),
        "completion": fraction(strict, n),
        "completed_by_worker": done,
        "false_success_per_attempt": fraction(done - strict, n),
        "false_success_per_report": fraction(done - strict, done),
        "expected_terms": fraction(sum(r["has_expected_answer"] for r in runs), n),
        "citation_match": fraction(
            sum(c["matches_source"] and c["matches_saved_step"] for c in cites),
            len(cites),
        ),
        "model_dispatches": len(calls),
        "http": dict(Counter(str(c["http"]) for c in calls)),
        "worker": durations([r["worker_s"] for r in runs]),
        "successful_dispatch": durations(
            [c["seconds"] for c in calls if c["http"] == 200]
        ),
        "tokens_reported": usages,
        "tokens_per_strict_pass": round(sum(usages.values()) / strict, 3)
        if strict
        else None,
        "dispatches_per_strict_pass": len(calls) / strict if strict else None,
        "pacing_s": round(sum(c["wait_s"] for c in calls), 3),
        "decision_steps": dict(Counter(a or "no_action" for a in actions)),
        "controls": control_grade(controls, reference),
    }


def summary():
    reference = load(HERE / "runs" / "main" / "extraction-grades.json")["inputs"]
    check = load(HERE / "runs" / "reproduction" / "extraction-grades.json")
    assert check["revision"] == "17bd8a592738c151f313be9afbb8d346399a724e"
    assert control_grade(check, reference)["worker"]["total_s"] == 105.796
    return {
        k: grade(HERE / "runs" / k, reference) for k in ("main", "candidate", "repair")
    }


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use a normal Python interpreter with assertions enabled")
    result = summary()
    if (HERE / "summary.json").is_file():
        assert result == load(HERE / "summary.json")
    print(json.dumps(result, indent=2, sort_keys=True))

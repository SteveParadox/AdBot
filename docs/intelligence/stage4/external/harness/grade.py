import hashlib
import json
import math
import re
import statistics
from collections import Counter
from pathlib import Path

from PIL import Image


def read(f):
    return json.loads(Path(f + ".json").read_text())


def sha(x):
    return hashlib.sha256(x).hexdigest()


def digest(row):
    return sha(
        json.dumps(
            row, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    )


def normal(t):
    return re.sub(r"\s+", " ", t).strip().lower()


def compact(t):
    return "".join(normal(t).split())


sources = read("source1")
sources["docs"] = read("docs1")
inputs = {}
for k, src in sources.items():
    if "pages" in src:
        records = src["records"]
        inputs[k] = dict(
            pages=src["pages"],
            field_names=list(records[0]),
            record_hashes=sorted(digest(x) for x in records),
        )
    else:
        inputs[k] = {a: b for a, b in src.items() if a != "content"}
if Path("source2.json").exists():
    second = read("source2")
    second["docs"] = read("docs2")
    for key, src in second.items():
        pages = src["pages"] if "pages" in src else [src]
        original = sources[key].get("pages") or [sources[key]]
        inputs[key]["recheck"] = [
            dict(url=p["url"], sha256=p["sha256"], at=p["at"], status=p["status"])
            for p in pages
        ]
        inputs[key]["content_hash_unchanged"] = [p["sha256"] for p in pages] == [
            p["sha256"] for p in original
        ]
        if "records" in src:
            inputs[key]["reference_rows_unchanged"] = (
                src["records"] == sources[key]["records"]
            )
        if "facts" in src:
            inputs[key]["facts_unchanged"] = src["facts"] == sources[key]["facts"]


def grade(target, rows):
    spec = sources[target]["records"]
    key = {"docs": "identifier", "books": "product_url", "quotes": "quote"}[target]
    truth = {x[key]: x for x in spec}
    assert len(truth) == len(spec)
    fields = list(spec[0])
    got = {x[key]: x for x in rows}
    good = sum(got.get(k) == v for k, v in truth.items())
    matches = {
        f: sum(got.get(k, {}).get(f) == row[f] for k, row in truth.items())
        for f in fields
    }
    return dict(
        rows=len(rows),
        unique=len(got),
        duplicates=len(rows) - len(got),
        expected=len(spec),
        missing=len(truth.keys() - got.keys()),
        unexpected=len(got.keys() - truth.keys()),
        exact_rows=good,
        fields_checked=len(fields) * len(spec),
        exact_fields=sum(matches.values()),
        matches_by_field=matches,
        exact_multiset=sorted(digest(x) for x in rows)
        == inputs[target]["record_hashes"],
        row_set_digest=digest(sorted(digest(x) for x in rows)),
    )


extractions = []
for r in read("extract1") + read("extractdocs"):
    k = r["target"]
    a = {a: b for a, b in r.items() if a not in ("runs", "records", "exports")}
    a["validation"] = r["runs"][0]
    a["api"] = grade(k, r["records"])
    a["exports"] = {
        fmt: dict(
            **{a: b for a, b in e.items() if a != "records"},
            comparison=grade(k, e["records"]),
        )
        for fmt, e in r["exports"].items()
    }
    assert a["api"]["exact_multiset"] and all(
        v["comparison"]["exact_multiset"] for v in a["exports"].values()
    )
    assert sorted(p["url"] for p in sources[k]["pages"]) == sorted(
        p["final_url"] for p in a["pages"]
    )
    for p in a["pages"]:
        img = Path("backend/data/screenshots") / p["screenshot_path"]
        with Image.open(img) as im:
            p["screenshot_size_px"] = list(im.size)
            im.verify()
        p["screenshot_sha256"] = sha(img.read_bytes())
        assert p["http_status"] == 200 and p["error"] is None
    extractions.append(a)
probes = []


def summarize(target):
    rs = [r for r in extractions if r["target"] == target or target == "all"]
    ps = [p for r in rs for p in r["pages"]]
    seconds = sum(r["worker_s"] for r in rs)
    nav = [p["navigation_duration_ms"] for p in ps]
    rows = sum(r["api"]["exact_rows"] for r in rs)
    return dict(
        runs=len(rs),
        pages=len(ps),
        exact_rows=rows,
        exact_fields=sum(r["api"]["exact_fields"] for r in rs),
        median_worker_s=round(statistics.median(r["worker_s"] for r in rs), 3),
        worker_total_s=round(seconds, 3),
        median_navigation_ms=round(statistics.median(nav), 2),
        p95_navigation_ms=round(sorted(nav)[math.ceil(0.95 * len(nav)) - 1], 2),
        rows_per_worker_s=round(rows / seconds, 3),
        exports_matched=sum(
            e["comparison"]["exact_multiset"] for r in rs for e in r["exports"].values()
        ),
    )


summary = {k: summarize(k) for k in ("docs", "books", "quotes", "all")}
from importlib.metadata import version

from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b = pw.chromium.launch()
    chromium = b.version
    b.close()
data = dict(
    revision=Path("revision").read_text().strip(),
    python=__import__("platform").python_version(),
    playwright=version("playwright"),
    chromium=chromium,
    summary=summary,
    inputs=inputs,
    extractions=extractions,
)
Path("extraction-grades.json").write_text(
    json.dumps(data, indent=2, ensure_ascii=False) + "\n"
)
print(
    data["summary"]["all"],
    {k: v["content_hash_unchanged"] for k, v in data["inputs"].items()},
)
if not Path("agent1.json").exists():
    raise SystemExit(0)


def agent_case(batch, t):
    name = t["name"]
    src = {
        "bio": "einstein",
        "navigate": "einstein",
        "docs": "docs",
        "price": "book",
        "stock": "book",
    }[name]
    target = sources[src]
    url = target["url"] if src != "docs" else target["pages"][0]["url"]
    expected = {
        "price": ["£51.77"],
        "stock": ["a897fe39b1053632", "22"],
        "bio": ["march 14, 1879", "ulm", "germany"],
        "navigate": ["march 14, 1879", "ulm", "germany"],
        "docs": ["median_low"],
    }[name]
    assert all(k in normal(target["content"]) for k in expected)
    steps = sorted(t["steps"], key=lambda x: x["number"])
    result = t["result"] or {}
    claims = result.get("claims", [])
    citation_ids = {eid for claim in claims for eid in claim.get("evidence_ids", [])}
    evidence = result.get("evidence", [])
    answer = " ".join(q["text"] for q in claims)
    obs = []
    for step in steps:
        o = step["observation"]
        quote = step["outcome"].get("quote") or ""
        obs.append(
            dict(
                extracted_excerpt=quote[:150] or None,
                verified_intermediate_excerpt=bool(
                    quote
                    and o.get("url", "").rstrip("/") == url.rstrip("/")
                    and compact(quote) in compact(target["content"])
                    and all(compact(v) in compact(quote) for v in expected)
                ),
                id=step["id"],
                number=step["number"],
                url=o.get("url"),
                title=o.get("title"),
                http=o.get("http_status"),
                action=step["decision"].get("decision"),
                error=step["outcome"].get("error"),
                capture_contains_all_expected_values=all(
                    compact(v) in compact(o.get("text") or "") for v in expected
                ),
            )
        )
    cited = []
    for e in evidence:
        if e["id"] not in citation_ids:
            continue
        linked = any(
            o.get("url") == e["url"]
            and any(c["quote"] == e["quote"] for c in o.get("research_chunks", []))
            for x in steps
            if x["id"] == e["step_id"]
            for o in [
                x["observation"],
                x.get("outcome", {}).get("evidence_observation", {}),
            ]
        )
        external = e["url"].rstrip("/") == url.rstrip("/") and compact(
            e["quote"]
        ) in compact(target["content"])
        cited.append(
            dict(
                id=e["id"],
                step_id=e["step_id"],
                url=e["url"],
                excerpt=e["quote"][:300],
                matches_saved_step=linked,
                matches_source=external,
            )
        )
    cited_text = " ".join(e["quote"] for e in evidence if e["id"] in citation_ids)
    grounded = bool(
        cited
        and claims
        and all(claim.get("evidence_ids") for claim in claims)
        and citation_ids == {q["id"] for q in cited}
        and all(q["matches_saved_step"] and q["matches_source"] for q in cited)
        and all(compact(v) in compact(cited_text) for v in expected)
    )
    correct = all(compact(v) in compact(answer) for v in expected)
    verified = result.get("verification", {}).get("complete") is True
    passed = bool(t["status"] == "completed" and correct and grounded and verified)
    calls = t["calls"]
    return dict(
        batch=batch,
        case=name,
        dispatch_limit=3 if batch == 1 else 6,
        **{
            a: t[a]
            for a in (
                "at",
                "job_id",
                "objective",
                "urls",
                "worker_s",
                "status",
                "error_message",
                "stop",
            )
        },
        actions=obs,
        expected_terms=expected,
        expected_url=url,
        claim_text=answer[:500],
        cited=cited,
        retained_evidence_count=len(evidence),
        has_expected_answer=correct,
        grounded=grounded,
        verified=verified,
        passed=passed,
        model_calls_reported_by_app=t["model_calls"],
        dispatches=len(calls),
        http_counts=dict(Counter(c.get("http") for c in calls)),
        free_tier_pacing_s=round(sum(c.get("wait_s", 0) for c in calls), 3),
        provider_time_s=round(sum(c.get("seconds", 0) for c in calls), 3),
        input_tokens=sum(c.get("input", 0) for c in calls),
        output_tokens=sum(c.get("output", 0) for c in calls),
        provider_calls=calls,
    )


agents = []
for i in range(1, 5):
    if Path(f"agent{i}.json").exists():
        for t in read(f"agent{i}"):
            a = agent_case(i, t)
            agents.append(a)
            print(
                i,
                a["case"],
                a["status"],
                a["has_expected_answer"],
                a["grounded"],
                a["verified"],
                a["passed"],
                a["dispatches"],
                a["http_counts"],
                a["error_message"],
            )
calls = [c for a in agents for c in a["provider_calls"]]
good = [c["seconds"] for c in calls if c.get("http") == 200]
groq = dict(
    cases=len(agents),
    strict_passes=sum(t["passed"] for t in agents),
    dispatches=len(calls),
    http_counts=dict(Counter(c.get("http") for c in calls)),
    successful_median_s=round(statistics.median(good), 3),
    successful_p95_s=sorted(good)[math.ceil(0.95 * len(good)) - 1],
    **{
        k: round(sum(t[k] for t in agents), 3)
        for k in [
            "worker_s",
            "free_tier_pacing_s",
            "provider_time_s",
            "input_tokens",
            "output_tokens",
        ]
    },
)
print(groq)
for old, r in zip(read("protocol"), agents, strict=True):
    assert all(
        old[k] == r[k]
        for k in (
            "objective",
            "urls",
            "case",
            "batch",
            "dispatch_limit",
            "expected_url",
            "expected_terms",
        )
    )
    assert len(r["provider_calls"]) <= r["dispatch_limit"]
    print(r["case"], r["worker_s"], r["free_tier_pacing_s"], r["claim_text"][:110])
Path("new-grades.json").write_text(
    json.dumps(
        dict(
            revision=Path("revision").read_text().strip(),
            groq_summary=groq,
            agent_runs=agents,
        ),
        ensure_ascii=False,
        indent=2,
    )
)

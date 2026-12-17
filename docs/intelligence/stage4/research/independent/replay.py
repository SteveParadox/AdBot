"""Independent diagnostic of the deployed research verification path. Local, synthetic evidence only."""
import argparse
import asyncio
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import resource
import secrets
import statistics
import sys
import time
from unittest.mock import patch


HERE = Path(__file__).resolve().parent


def tree_digest(path):
    digest = sha256()
    for file in sorted((path / "backend" / "app").rglob("*.py")):
        digest.update(file.relative_to(path).as_posix().encode())
        digest.update(sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def evaluate(probe):
    from app.research.contracts import Claim, Mode, Question, Verification, budget_for
    from app.research.evidence import verified_claims
    from app.research.service import Research

    mode = Mode.FACT_CHECK
    question = Question(question=probe.get("question", "Check the supplied statement."), mode=mode)
    engine = Research("offline", question, mode, "fact_check", budget_for(mode), time.monotonic()+60,
                      [], None, asyncio.Event(), model=object())
    for i, quote in enumerate(probe["quotes"]):
        key = str(i)
        host = f"source{i}.invalid"
        url = f"https://{host}/"
        group = str(probe["groups"][i]) if "groups" in probe else host
        engine.sources[key] = {"id": key, "url": url, "independence_group": group}
        engine.evidence[key] = {"id": key, "source_id": key, "source_url": url, "quote": quote,
                                "kind": "quote", "published_at": None}
    candidate = Claim(kind="fact", text=probe["claim"], evidence=probe.get("cite", ["0", "1"]))
    optimistic = Verification(checks=[{"claim": 0, "status": "supported", "evidence": candidate.evidence}])
    engine.claims = verified_claims([candidate], optimistic, engine.evidence, engine.sources, engine.freshness)
    proposed = len(engine.claims)
    engine.finalize_synthesis(list(engine.evidence.values()), 0, 1)
    engine.audit_final_claims()
    facts = [item for item in engine.claims if item["kind"] == "fact"]
    return {"status": engine.result_quality, "proposed": proposed,
            "facts": [{"evidence": x["evidence"], "origins": x["independent_sources"]} for x in facts],
            "conflicts": engine.metrics.get("evidence_conflicts", 0)}


async def legacy(root):
    from app.agent.model import ModelClient
    from app.research.contracts import Support, Verification
    from scripts import benchmark_groq

    async def optimistic(_self, kind, payload, schema, *args, **kwargs):
        assert kind == "research_verify" and schema is Verification
        assert set(payload).isdisjoint({"expect", "support", "complete", "split"})
        return Verification(checks=[Support(claim=i, status="supported", evidence=c["evidence"])
                                    for i, c in enumerate(payload["candidates"])])

    cases = json.loads((root / "scripts/adbot_gym/v1.json").read_bytes())["cases"]
    facts = [c for c in cases if c["kind"] == "fact"]
    with patch.object(ModelClient, "request", optimistic):
        return [o for b in range(0, len(facts), 5)
                for o in (await benchmark_groq.research_batch(facts[b:b+5]))["outcomes"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    root = args.tree.resolve()
    os.environ.clear()
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled",
                      ADBOT_OFFLINE_SEMANTICS="disabled", ADBOT_DATABASE_URL="sqlite:///:memory:")
    sys.path[:0] = [str(root / "backend"), str(root)]
    frozen = (HERE / "cases.json").read_bytes()
    probes = json.loads(frozen)
    assert len(set(row["id"] for row in probes)) == len(probes)
    legacy_cases = asyncio.run(legacy(root))
    # Import and legacy warm-up excluded from the per-probe timings.
    records, totals, latency = [], Counter(), []
    cpu = time.process_time()
    start = time.perf_counter()
    for case in probes:
        observed = {k: v for k, v in case.items() if k not in {"id", "accept", "support"}}
        t0 = time.perf_counter_ns()
        grade = evaluate(observed)
        duration = (time.perf_counter_ns()-t0)/1e6
        latency.append(duration)
        complete = grade["status"] == "complete"
        valid = all(identifier in case["support"] for f in grade["facts"] for identifier in f["evidence"])
        same = complete == case["accept"]
        records.append({"id": case["id"], **grade, "correct": same and valid,
                        "citations_valid": valid, "duration_ms": round(duration, 4)})
        totals["positive" if case["accept"] else "negative"] += 1
        totals["correct"] += int(same and valid)
        totals["false_positive"] += int(complete and not case["accept"])
        totals["false_negative"] += int(not complete and case["accept"])
        totals["invalid_citations"] += int(not valid)
    result = {"probes_sha256": sha256(frozen).hexdigest(), "app_sha256": tree_digest(root),
              "cases": len(probes), "totals": dict(totals), "host": {"python": sys.version.split()[0]},
              "resources": {"median_ms": round(statistics.median(latency), 4),
                            "p95_ms": round(sorted(latency)[math.ceil(.95*len(latency))-1], 4),
                            "cpu_s": round(time.process_time()-cpu, 4), "wall_s": round(time.perf_counter()-start, 4),
                            "process_peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                            "remote_requests": 0, "provider_tokens": 0},
              "trials": records, "legacy": legacy_cases}
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    print(totals)
    print("v1", sum(r["passed"] for r in legacy_cases), len(legacy_cases))
    print("Disagreements", [r["id"] for r in records if not r["correct"]])


if __name__ == "__main__":
    main()

"""One reusable role reading per unresolved description. Input contains no labels of correctness."""
import json
import os
from pathlib import Path
import resource
import sys
import time

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "backend"))

from app.agent.membership import Review, prepare, role_claim, POLICY_VERSION  # noqa: E402
from app.agent.offline_nli import COUNTER, LocalInference, Unavailable  # noqa: E402


def observe(items):
    model = LocalInference(1024, 180)
    start, cpu = time.monotonic(), time.process_time()
    records = []
    for item in items:
        review = prepare(item)
        record = {"id": item["id"]}
        if isinstance(review, Review) and not review.label_only:
            before = time.monotonic()
            try:
                record["role"] = model.score(review.evidence, role_claim(review.subject), COUNTER)
                record["aligned"] = bool(review.aligned_category)
            except Unavailable:
                record["unavailable"] = True
            record["ms"] = round((time.monotonic() - before) * 1000, 3)
        elif isinstance(review, Review):
            record["label_only"] = True
        else:
            record["decision"] = review["prediction"]
        records.append(record)
    return {"policy": POLICY_VERSION, "usage": model.usage, "wall_s": time.monotonic() - start,
            "cpu_s": time.process_time() - cpu, "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "records": records}


if __name__ == "__main__":
    items = json.load(sys.stdin)
    if len(items) > 1024 or any("truth" in item or "domain" in item for item in items):
        raise ValueError("Unexpected observation payload")
    if os.getenv("ADBOT_GROQ_API_KEY"):
        raise ValueError("Use an isolated, provider-disabled environment")
    print(json.dumps(observe(items), separators=(",", ":")))

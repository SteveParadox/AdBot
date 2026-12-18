"""Create the answer-free development projection for offline semantic component comparisons."""
import hashlib
import json
from pathlib import Path
import sys


SOURCE_SHA256 = "eb926302846cc2696e501a4d106e58233654482b0e94afcaa8f16c6a2b0f3e0f"


def project(source):
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the independently prepared development split")
    rows = [
        {"id": r["id"], "subject": r["subject"], "description": r["description"]}
        for r in json.loads(raw)
        if r["operation"] == "semantic"
    ]
    if len(rows) != 96:
        raise ValueError("Unexpected development row count")
    # Additional category-only compatibility probes. These are separate from all calibration metrics.
    topics = [
        "conversational ai platforms", "predictive ai platforms",
        "non-conversational ai platforms", "ai recording systems",
    ]
    labels = [
        "AI chatbot", "Image generator", "SEO tool", "Audio editor", "Video editor", "AI",
        "AI chatbot builder", "AI chatbot integration", "Conversational AI recording system", "AI chatbot API",
    ]
    for i, topic in enumerate(topics):
        for j, label in enumerate(labels if not i else labels[:1]):
            rows.append({"id": f"{31+i}.compat{j}", "subject": topic, "category": label})
    return rows


if __name__ == "__main__":
    print(json.dumps(project(Path(sys.argv[1])), indent=2, ensure_ascii=False))

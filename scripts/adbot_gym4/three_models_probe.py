"""Unscored installation check, isolated from both reference keys and scored trials."""

import importlib.util
import json
import os
import sys


def check(item):
    from app.agent import membership, offline_nli as nli

    # Direct calls distinguish genuinely loadable graphs from a present installation marker.
    engine = nli.LocalInference(3, 180)
    statement = f"This is an example of {item['subject']}."
    description = item["description"]
    scores, refusals = [], 0
    for asset in nli.ASSETS:
        premise, hypothesis = (
            (f"Find {item['subject']}.", description) if asset == nli.RERANKER else (description, statement)
        )
        try:
            scores.append(engine.score(premise, hypothesis, asset))
        except nli.Unavailable:
            # A missing installation rejects the request before producing a token or scoring a pair.
            refusals += 1
            scores.append(None)
    access = {
        "directory": nli.ASSET_DIR.is_dir(),
        "marker": nli.installed(),
        "onnxruntime_visible": importlib.util.find_spec("onnxruntime") is not None,
        "tokenizers_visible": importlib.util.find_spec("tokenizers") is not None,
        "attempted": len(scores),
        "refused": refusals,
        "completed": sum(score is not None for score in scores),
    }
    # Check the ordinary application interface too, without injecting a replacement engine.
    (outcome,) = membership.evaluate([item])
    return {
        "bundle": nli.REVISION,
        "access": access,
        "models": [a.revision for a in nli.ASSETS],
        "scores": scores,
        "direct_usage": engine.usage,
        "decision": {k: outcome[k] for k in ("prediction", "evidence", "method")},
    }


def main():
    sink = os.dup(1)
    with open(os.devnull, "wb") as null:
        os.dup2(null.fileno(), 1)
        os.dup2(null.fileno(), 2)
    os.chdir("/tmp")
    sys.path[:0] = ["/submission", "/libs"]
    os.environ.update(
        ADBOT_AI_PROVIDER="disabled",
        ADBOT_AI_FALLBACK_PROVIDER="disabled",
        ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_REDIS_URL="",
        ADBOT_MEMORY_ENABLED="false",
        ADBOT_DATABASE_URL="sqlite:////tmp/probe.db",
    )
    try:
        response = check(json.load(sys.stdin))
    except Exception as exc:
        response = {"error": type(exc).__name__}
    with os.fdopen(sink, "wb") as output:
        output.write(json.dumps(response, allow_nan=False).encode())


if __name__ == "__main__":
    main()

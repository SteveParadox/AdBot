"""Unscored installation check, isolated from both reference keys and scored trials."""

import json
import os
import sys


def check(item):
    from app.agent import membership, offline_nli as nli

    # Direct calls distinguish genuinely loadable graphs from a present installation marker.
    engine = nli.LocalInference(3, 180)
    statement = f"This is an example of {item['subject']}."
    description = item["description"]
    scores = [
        engine.score(description, statement, nli.PRIMARY),
        engine.score(description, statement, nli.COUNTER),
        engine.score(f"Find {item['subject']}.", description, nli.RERANKER),
    ]
    # Check the ordinary application interface too, without injecting a replacement engine.
    (outcome,) = membership.evaluate([item])
    return {
        "bundle": nli.REVISION,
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

"""Read only projected records. No strings from labels or development IDs enter the model."""

# ruff: noqa: E402
import json
import sys
import time
import resource
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from app.agent import membership as m
from app.agent.offline_nli import LocalInference, Unavailable, COUNTER


def trial(row, np, engine, cache):
    claim = m._kind(row["subject"].casefold())
    core = np.get("np", "")
    assertion = np.get("assertion", "")
    if not core:
        return {}
    typed = f"This is {m._article(core)} {core}."
    result = {}
    for name, text in (("np", typed), ("sentence", assertion)):
        hypotheses = (
            ("example", f"This is an example of {row['subject']}."),
            ("identity", f"This offering is {claim}."),
            ("function", f"You can use this as {claim}."),
            ("role", m.role_claim(row["subject"]), COUNTER),
        )
        for key, hyp, *asset in hypotheses:
            inp = text, hyp, *asset
            try:
                if inp not in cache:
                    cache[inp] = engine.score(*inp)
                result[name + "_" + key] = cache[inp]
            except Unavailable:
                result[name + "_" + key] = None
    return result


if __name__ == "__main__":
    wall = time.monotonic()
    cpu = time.process_time()
    np = {x["id"]: x for x in map(json.loads, open(sys.argv[2]))}
    cache = {}
    counts = []
    for i, item in enumerate(map(json.loads, sys.stdin)):
        if i % (int(sys.argv[3]) if len(sys.argv) > 3 else 64) == 0:
            engine = LocalInference(512, 180)
            counts.append(engine.usage)
        probes = trial(item, np[item["id"]], engine, cache)
        print(
            json.dumps(dict(id=item["id"], **probes), separators=(",", ":")), flush=True
        )
    print(
        json.dumps(
            dict(
                usage=counts,
                wall=time.monotonic() - wall,
                cpu=time.process_time() - cpu,
                rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
        ),
        file=sys.stderr,
    )

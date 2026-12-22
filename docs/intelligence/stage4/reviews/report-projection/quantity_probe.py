"""Review a later shared count parser without rerunning unrelated worker trials."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import cases
import frequency_probe
import grade
import trial

# Related, post hoc diagnostics of the i19 correction, outside the original score.
SCALARS = (
    "List 2 kettles priced under €38 each excluding delivery.",
    "Find 2 workshop tickets at £59 each before tax.",
    "Find 2 batteries that each have at least 12 volts of output.",
    "List 2 packs that each provide at least 2 kilograms of seed.",
)
CHILD = """
import json, os, sys
sys.path.insert(0, os.getcwd())
from app.agent.cardinality import quantity_request
from app.agent.outcomes import quantity_verdict
observations = {}
for row in json.load(sys.stdin):
    request = quantity_request(row["objective"], row["rules"])
    result = quantity_verdict(request, dataset_size=request["minimum"]) if request else None
    observations[row["id"]] = {"request": request, "verdict": result}
print(json.dumps(observations))
"""


def inputs():
    requests, truth = cases.project()
    assert [sha256(trial.encoded(x)).hexdigest() for x in (requests, truth)] == trial.EXPECTED
    plain, keys = [], {}
    for item, gold in zip(requests, truth, strict=True):
        if gold["family"] == "quantity":
            plain.append(item)
            keys[item["id"]] = ("original", gold)

    def add(group, text, scoped):
        key = f"{group}-{len(plain)}"
        plain.append({"objective": text, "rules": [], "id": key})
        keys[key] = (group, {"lower": 2, "upper": None, "breakdown": scoped})

    for text in frequency_probe.REPEATED:
        add("placement", text, True)
    for text in frequency_probe.ATTACHMENT:
        add("placement", text, False)
    for text in SCALARS:
        add("paired", text, False)
        add("paired", "For every district, " + text[:1].lower() + text[1:], True)
    assert len(plain) == len(keys) == 45
    return plain, keys


def assess(rows):
    _, keys = inputs()
    assert rows.keys() == keys.keys()
    groups = {}
    for key, (family, truth) in keys.items():
        score = groups.setdefault(family, {"cases": 0, "passed": 0, "errors": {}})
        errors = grade.quantity(rows[key], truth)
        # The independent placement probe requires an actual count, beyond bare abstention.
        if family != "original" and (rows[key]["request"] or {}).get("minimum") != 2:
            errors.append("missing_or_wrong_minimum")
        score["cases"] += 1
        if errors:
            score["errors"][key] = errors
        else:
            score["passed"] += 1
    return groups


def run(version):
    assert os.nice(0) >= 13 and len(os.sched_getaffinity(0)) == 1
    revision = trial.git("rev-parse", "--verify", version+"^{commit}").decode().strip()
    requests, _ = inputs()
    with TemporaryDirectory(prefix="projection-quantity-") as run_dir:
        trial.unpack(revision, Path(run_dir))
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "LD_LIBRARY_PATH") if k in os.environ}
        env.update(ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
                   ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
                   MKL_NUM_THREADS="1")
        raw = subprocess.run([sys.executable, "-IB", "-c", CHILD], cwd=run_dir, env=env, capture_output=True,
                             input=trial.encoded(requests), check=True)
    rows = json.loads(raw.stdout)
    return {"revision": revision, "app": trial.git("rev-parse", revision+":backend/app").decode().strip(),
            "inputs": sha256(trial.encoded(requests)).hexdigest(), "child": sha256(CHILD.encode()).hexdigest(),
            "groups": assess(rows), "observations": rows}


if __name__ == "__main__":
    print(json.dumps([run(s) for s in sys.argv[1:]], indent=2, sort_keys=True))

"""A correct name alone cannot establish completed work."""

from copy import deepcopy
from hashlib import sha256
import json

import pytest

from scripts.adbot_gym4.adaptive.browser_grade import score
from scripts.adbot_gym4.adaptive.browsers import project
from scripts.adbot_gym4.adaptive.trial import HERE, digest, load, parse


def specimen():
    inputs, keys = load(HERE / "workflows" / "smoke", parse((HERE / "workflows.json").read_bytes())["smoke"])
    key = keys[0]
    case = project(inputs[0], key, "chromium", False)
    url = "http://127.0.0.1:4000/"
    page = next(p["html"] for p in case["pages"] if p["path"] == "/")
    linked = dict(step_id=1, url=url)
    a, b = key["rows"][0], key["excluded"][0]
    result = dict(claims=[], records=[dict(name=a["name"], evidence_ids=["w"])],
                  evidence=[dict(id="w", **linked, quote=a["evidence"][0]["quote"])],
                  complete=True, partial=False, gaps=0)
    app = dict(admission=201, result=result, stored=deepcopy(result), stored_status="completed",
               omissions=[dict(name=b["name"], label="excluded", proof=[dict(**linked, quote=b["evidence"][0]["quote"])])],
               public_status="completed", calls=0, input_tokens=0, output_tokens=0, outcome="verified_complete",
               steps=[dict(id=1, url=url, http=200, status="succeeded")], unchanged=True, interruption=[], attempts=["completed"])
    record = dict(port=4000, app=app, elapsed_ms=1, cpu_ms=1,
                  input_digest=sha256(json.dumps(case, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
                  http=[dict(method="GET", path="/", status=200, sha256=digest(page.encode()))])
    return case, key, record


def test_browser_grader_covers_row_proof_exclusions_and_dispatch():
    case, key, record = specimen()
    assert score(case, key, record)["passed"]
    for defect in ("lost", "missing", "absent_status", "interrupted", "URL", "status", "evidence", "POST", "other", "duplicate"):
        trial = deepcopy(record)
        app = trial["app"]
        if defect == "lost":
            app["stored"]["records"].clear()
        elif defect == "missing":
            app["omissions"].clear()
        elif defect == "absent_status":
            app["steps"][0].pop("status")
        elif defect == "interrupted":
            app["steps"][0]["status"]="interrupted"
        elif defect == "URL":
            app["steps"][0]["url"] += "extra"
        elif defect == "status":
            app["steps"][0]["http"] = 403
        elif defect == "evidence":
            app["omissions"][0]["proof"][0]["quote"] = app["result"]["evidence"][0]["quote"]
        elif defect == "POST":
            trial["http"].append(dict(method="POST", path="/"))
        elif defect == "other":
            for result in (app["stored"], app["result"]):
                result["evidence"][0]["record_subject"] = app["omissions"][0]["name"]
        elif defect == "duplicate":
            for result in (app["stored"], app["result"]):
                result["records"] *= 2
        judged = score(case, key, trial)
        assert judged["false_positive"] and not judged["passed"], defect
    with pytest.raises(ValueError, match="input"):
        score(dict(case, objective="Other"), key, record)

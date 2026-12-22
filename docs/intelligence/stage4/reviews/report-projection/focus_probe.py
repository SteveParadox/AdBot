"""Post hoc component trace for the first-candidate question veto and related risks."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import cases
import trial


ADDITIONAL = {
    "z01": "Find 2 fabricators. Include Name, Material and Public email. Identify one public business "
           "contact channel for each fabricator. Prepare personalized outreach drafts for each fabricator "
           "about Material. Do not send.",
    "z02": "Gather 3 measurements each day.",
    "z03": "Gather 3 measurements every day.",
    "z04": "Gather 3 measurements each with a signed receipt.",
    "z05": "Find 2 providers for each country.",
    "z06": "Find 2 providers, one for each of the two countries.",
    "z07": "List two engineers per project and provide one public business contact channel for each engineer.",
    "z08": "Find 2 fabricators. Include Name, Material and Public email. When does each agreement end?",
}
CHILD = """
import json,os,sys
sys.path.insert(0,os.getcwd())
from app.agent import report_language
from app.agent.answer_scope import question_gaps
from app.agent.cardinality import quantity_request
from app.agent.outcomes import quantity_verdict
from app.agent.report_contract import compile_report
from app.research.requirements import answer_required
inspect = getattr(report_language, "after_verified_rows", None) or report_language.after_row_citations
data = {}
for req in json.load(sys.stdin):
    goal, rules = req['objective'], req['rules']
    spec = {'objective': goal, 'success_criteria': rules or [goal]}
    bound = quantity_request(goal, rules)
    verdict = quantity_verdict(bound, dataset_size=bound['minimum']) if bound else None
    result = {'request': bound, 'outcome_at_minimum': verdict and verdict['outcome']}
    typed = compile_report(goal, spec)
    if typed:
        q = inspect(spec)
        result.update(typed=True, answer_required=answer_required(q['objective']),
                      question_gaps=question_gaps(q, [], [], []))
    else:
        result.update(typed=False)
    data[req['id']] = result
print(json.dumps(data))
"""


def trace(revision):
    rev = trial.git("rev-parse", "--verify", revision + "^{commit}").decode().strip()
    requests = [{"id": x["id"], "objective": x["objective"], "rules": x["rules"]} for x in cases.project()[0]
                if x["id"].startswith("n") or x["id"] in {"w01", "w02", "w03", "w06", "w14", "w15", "w18", "w20", "w21"}]
    requests.extend({"id": key, "objective": value, "rules": []} for key, value in ADDITIONAL.items())
    with TemporaryDirectory() as base:
        trial.unpack(rev, Path(base))
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "LD_LIBRARY_PATH") if k in os.environ}
        env.update(ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
                   ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
        out = subprocess.run([sys.executable, "-IB", "-c", CHILD], cwd=base, env=env, input=trial.encoded(requests),
                             capture_output=True, check=True)
        return json.loads(out.stdout)


if __name__ == "__main__":
    print(json.dumps({rev: trace(rev) for rev in sys.argv[1:]}, indent=2, sort_keys=True))

"""Post-proposal differential checks without a provider, HTTP client or live website."""
import asyncio
import csv
import json
import os
import secrets
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
TEMP = tempfile.TemporaryDirectory(prefix="operand-review-")
sys.path.insert(0, str(Path.cwd() / "backend"))
os.environ.update(ADBOT_API_KEYS=secrets.token_hex(24), ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
                  ADBOT_REDIS_URL="", ADBOT_DATABASE_URL="sqlite:///" + TEMP.name + "/review.sqlite",
                  ADBOT_ARTIFACT_DIR=TEMP.name, ADBOT_FIXTURE_MODE="true")

from app.agent.claim_review import completion_digest, publishable, review  # noqa: E402
from app.agent.contracts import Claim, Verification  # noqa: E402
from app.research.evidence import claim_supported  # noqa: E402
from app.research.graph import reconcile  # noqa: E402


async def run(case):
    text = case['assertion']
    cited = ["a", "b"]
    observed = {key: {"id": key, "step_id": ix, "url": f"https://{key}.example.org/",
                      "quote": case[name], "source_id": key, "kind": "quote"}
                for ix, (key, name) in enumerate(zip("abc", ("left", "right", "extra"), strict=True), 1)}
    sources = {k: {"url": row["url"], "independence_group": k} for k, row in observed.items()}
    quick = "reject"
    if claim_supported("fact", text, [observed[k]["quote"] for k in cited]):
        claims, _, disputed, _ = reconcile([{"kind": "fact", "text": text, "evidence": cited}], observed, sources)
        quick = "dispute" if disputed else ("accept" if any(c["kind"] == "fact" for c in claims) else "reject")
    claims = [Claim(text=text, evidence_ids=cited)]
    rule = "Claim 1: " + text
    verification = Verification(complete=True, explanation="Synthetic vote", checks=[
        {"criterion": c, "met": True, "evidence_ids": cited} for c in ("objective", rule)
    ])
    memory = {"evidence": list(observed.values()),
              "planning": {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}}
    problems = await review(SimpleNamespace(memory=memory, research_mode=True), claims,
                            verification, {rule}, observed)
    receipt = memory["claim_review"]
    for key in cited:
        observed[key]["verification_status"] = "verified"
    result = {"claims": [c.model_dump() for c in claims], "verification": verification.model_dump(),
              "evidence": [observed[key] for key in cited]}
    memory["completion_digest"] = completion_digest(result)
    publication = publishable(result, memory, require_receipt=True)
    decision = "dispute" if receipt.get("disputed") else ("reject" if problems else "accept")
    if publication != (decision == "accept"):
        raise AssertionError("Publication disagrees with review")
    return {"id": case["id"], "agent": decision, "quick": quick,
            "receipt": receipt["roles"], "publishable": publication, "feedback": problems}


async def main():
    with (HERE / "cases.tsv").open(encoding="utf-8") as handle:
        items = list(csv.DictReader(handle, delimiter="\t"))
    observations = [await run({k: v for k, v in item.items() if k != "expected"}) for item in items]
    print(json.dumps(observations, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())

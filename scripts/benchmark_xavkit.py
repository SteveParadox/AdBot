"""XavKit acceptance. Default preflight stops at target validation before any website request."""

import argparse
import asyncio
from datetime import datetime
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import tempfile
import time
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "docs/intelligence/xavkit-reference.json"
CONFIG = {
    "browser": "chromium", "max_pages": 20, "max_duration_seconds": 180,
    "delay_seconds": 2, "respect_robots": True, "retries": 0, "screenshots": False,
    "allowed_patterns": ["https://xavkit.com/", "https://xavkit.com/tools", "https://xavkit.com/tools/*"],
}
TASK = {
    "objective": "list all AI chatbots", "mode": "supervised", "max_steps": 20,
    "max_tokens": 2000, "memory_enabled": False, "visual_reasoning": False, "session_persistence": False,
    "allow_form_input": False, "allow_search_input": False, "allow_downloads": False,
}


def supported_excerpt(excerpt, match):
    words = excerpt.casefold().replace("’", "'").split()
    prefix = " ".join(words[:match["support_words"]])
    return hashlib.sha256(prefix.encode()).hexdigest() == match["support_sha256"]


def grade(task, reference):
    """Grade claims against separately reviewed identities and the retained catalog, never page counts alone."""
    inventory = task["memory"].get("directory", {}).get("records", {})
    result = task.get("result") or {}
    summary = result.get("directory", {})
    claims = result.get("claims", [])
    evidence = result.get("evidence", [])
    expected = {row["url"]: row for row in reference["expected"]}
    total = sum(reference["page_sizes"])
    digest = hashlib.sha256("\n".join(sorted(inventory)).encode()).hexdigest()
    advertised = summary.get("advertised_total")
    review = summary.get("collection_url") == reference["catalog"] and (
        (advertised is not None and advertised != total)
        or (len(inventory) == total and digest != reference["sorted_url_sha256"])
    )
    catalog_ok = (digest == reference["sorted_url_sha256"] and len(inventory) == total
                  and summary.get("advertised_total") == summary.get("unique_records") == total
                  and summary.get("collection_url") == reference["catalog"]
                  and all(row.get("source_url") == url for url, row in inventory.items()))
    sources = {entry["id"]: entry for entry in evidence}
    seen, supported = set(), set()
    exact = duplicate = correct_fields = 0
    for claim in claims:
        refs = claim.get("evidence_ids", [])
        entry = sources.get(refs[0], {}) if len(refs) == 1 else {}
        url = entry.get("source_url")
        match = expected.get(url)
        name = claim.get("text")
        if url in seen:
            duplicate += 1
            continue
        seen.add(url)
        if not match:
            continue
        correct_fields += 1 + int(name == match["title"])
        if name != match["title"]:
            continue
        exact += 1
        row = inventory.get(url, {})
        excerpt = entry.get("classification_quote", "")
        if (row.get("classification") == "match" and row.get("name") == name
                and row.get("id") == entry["id"] and row.get("step_id") and row["step_id"] == entry.get("step_id")
                and entry.get("url") == row.get("observed_url") == reference["catalog"]
                and entry.get("quote") == row.get("quote") and row.get("classification_quote") == excerpt
                and supported_excerpt(excerpt, match)
                and excerpt in row.get("quote", "")):
            supported.add(url)
    output = summary.get("records", [])
    output_ok = len(output) == len(expected) and {row["source_url"] for row in output} == supported and all(
        row == inventory.get(row["source_url"]) for row in output
    )
    reported = task["status"] == "completed" or result.get("verification", {}).get("complete") is True
    verified = (task["status"] == "completed" and result.get("verification", {}).get("complete") is True
                and result.get("partial") is False and output_ok and catalog_ok and summary.get("unknown") == 0
                and len(supported) == len(expected) == len(claims) == len(sources) == len(evidence)
                and all(row.get("classification") == ("match" if url in expected else "excluded")
                        for url, row in inventory.items()))
    return {
        "verified": verified, "reported_complete": reported, "catalog_matches": catalog_ok,
        "requires_reference_review": review, "advertised_total": advertised,
        "false_success": None if review else reported and not verified,
        "retained_rows": len(inventory), "inventory_sha256": digest, "claimed": len(claims),
        "unknown": summary.get("unknown"), "duplicate_urls": duplicate,
        "field_accuracy": correct_fields / (2 * len(claims)) if claims and not review else None,
        "match_coverage": None if review else exact / len(expected),
        "supported_coverage": None if review else len(supported) / len(expected),
        "citation_precision": len(supported) / len(evidence) if evidence and not review else None,
        "matched_reference_urls": sorted(supported),
    }


def run(receipt, reference, live):
    from fastapi.testclient import TestClient
    from app.db import Base, engine
    from app.jobs import claim
    from app.main import app
    from app.worker import execute

    Base.metadata.create_all(engine)
    try:
        with TestClient(app) as client:
            client.headers["Authorization"] = "Bearer " + os.environ["ADBOT_API_KEYS"]
            site = client.post("/api/websites", json={
                "name": "XavKit public homepage", "base_url": "https://xavkit.com/",
                "allowed_domains": ["xavkit.com"], "authorized": True, "configuration": CONFIG,
            })
            if site.status_code != 201:
                dns = site.status_code == 422 and site.json().get("detail") == "DNS resolution failed"
                return {"status": "blocked", "stage": "target_registration", "http_status": site.status_code,
                        "failure": "environment_dns" if dns else "target_registration"}
            task = client.post("/api/agent/tasks", json={"website_id": site.json()["id"], **TASK})
            if task.status_code != 201:
                return {"status": "blocked", "stage": "task_creation", "http_status": task.status_code}
            if not live:
                return {"status": "preflight_only", "stage": "task_created"}
            item = claim()
            if not item or item[0] != task.json()["id"]:
                return {"status": "blocked", "stage": "worker_claim"}
            start = time.monotonic()
            asyncio.run(execute(*item))
            receipt["worker_seconds"] = round(time.monotonic() - start, 3)
            response = client.get("/api/agent/tasks/" + item[0])
            response.raise_for_status()
            saved = response.json()
            metrics = grade(saved, reference)
            usage = {key: saved[key] for key in ("model_calls", "prompt_tokens", "completion_tokens")}
            if any(usage.values()):
                raise RuntimeError("A disabled provider recorded usage")
            return {"status": saved["status"], "stage": "graded", "metrics": metrics, **usage}
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", default=ROOT, type=Path, help="Local Git worktree to evaluate")
    parser.add_argument("--authorized-live", action="store_true",
                        help="Run only with explicit site permission and a same-day manual reference")
    args = parser.parse_args()
    tree = args.tree.resolve()
    current = datetime.now(ZoneInfo("Africa/Lagos"))
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    if reference["objective"] != TASK["objective"] or not reference["expected"]:
        parser.error("Reference does not cover this objective")
    if args.authorized_live and current.date().isoformat() != reference["review_date_lagos"]:
        parser.error("First independently review and refresh the catalog reference for today.")
    if any(k.startswith("ADBOT_") and k != "ADBOT_PUBLIC_RATE_PER_MINUTE" for k in os.environ):
        parser.error("Use an isolated shell without deployment settings or credentials.")

    def git(*cmd):
        return subprocess.check_output(["git", "-C", tree, *cmd], text=True).strip()

    if git("status", "--porcelain", "--", "backend/app", "backend/requirements.txt"):
        parser.error("Commit runtime changes before measuring a revision.")
    receipt = {
        "timestamp": current.isoformat(), "revision": git("rev-parse", "HEAD"),
        "reference": reference["version"], "reference_sha256": hashlib.sha256(REFERENCE.read_bytes()).hexdigest(),
        "requested": "live" if args.authorized_live else "preflight", "provider": "disabled", "model": None,
        "playwright": version("playwright"), "os": platform.platform(), "python": platform.python_version(),
        "task": TASK, "configuration": CONFIG, "worker_seconds": None, "metrics": None,
    }
    with tempfile.TemporaryDirectory(prefix="adbot-xavkit-") as folder:
        # Settings reads ../.env relative to cwd. Never load the operator's environment file.
        work = Path(folder) / "run"
        work.mkdir()
        sys.path.insert(0, str(tree / "backend"))
        os.chdir(work)
        os.environ.update(
            ADBOT_DATABASE_URL="sqlite:///test.db", ADBOT_API_KEYS=secrets.token_hex(32),
            ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
            ADBOT_AI_PROVIDER_ORDER="", ADBOT_AGENT_CLASSIFICATION_MAX_CALLS="0",
            ADBOT_AUTHORIZED_DOMAINS="xavkit.com", ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        )
        try:
            receipt.update(run(receipt, reference, args.authorized_live))
        finally:
            os.chdir(tree)
    print(json.dumps(receipt, indent=2))
    return 0 if (receipt["metrics"] or {}).get("verified") else 2


if __name__ == "__main__":
    sys.exit(main())

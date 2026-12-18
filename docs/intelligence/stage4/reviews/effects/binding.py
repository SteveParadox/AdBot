"""Mutate copied approval metadata between a successful step and worker final publication."""
from http.server import ThreadingHTTPServer
import asyncio
import os
from pathlib import Path
import secrets
import sys
import tempfile
from threading import Thread
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clicks
import complete


async def run(port):
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled", ADBOT_FIXTURE_MODE="true",
                      ADBOT_AUTHORIZED_DOMAINS="127.0.0.1", ADBOT_FIXTURE_PORT=str(port), ADBOT_DATABASE_URL="sqlite:///probe.db")
    from app.agent import effects
    from app.db import AgentStep

    original = effects.check_receipts
    verified = set()

    def compare(session, job, task):
        case = clicks.trial.name
        if case not in verified:
            verified.add(case)
            ledger = job.execution_state.get("effect_ledger", {})
            if not ledger:
                return False
            key, row = next(iter(ledger.items()))
            step = session.get(AgentStep, row["step_id"])
            if case == "approval":
                step.approved = False
            elif case == "target":
                step.decision = {**step.decision, "target": {"element_id": "not-current"}}
            elif case == "control_name":
                step.observation = {**step.observation,
                    "elements": [{**elm, "name": "Subscribe"} for elm in step.observation["elements"]]}
            elif case == "objective":
                task.objective = "Submit the requested registration for Ada only."
            elif case == "permission":
                task.options = {**task.options, "success_criteria": ["Do not submit anything."]}
            elif case == "missing_digest":
                job.execution_state = {**job.execution_state, "effect_ledger": {key: {
                    field: value for field, value in row.items() if field != "confirmation_digest"
                }}}
            elif case == "wrong_status":
                step.outcome = {**step.outcome, "interaction": {**step.outcome["interaction"], "write_response_status": 201}}
            session.flush()
        return original(session, job, task)

    names = ["control", "approval", "target", "control_name", "objective", "permission", "wrong_status", "missing_digest"]
    clicks.trials = [
        clicks.Trial(name, clicks.registration, expected_posts=1, expected_confirmation=name=="control")
        for name in names
    ]
    if len(sys.argv) == 2:
        sys.argv.extend(names)
    with patch.object(effects, "check_receipts", compare):
        await complete.run(port)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as wd, ThreadingHTTPServer(("127.0.0.1", 0), clicks.Handler) as srv:
        Thread(target=srv.serve_forever, daemon=True).start()
        os.chdir(wd)
        try:
            asyncio.run(run(srv.server_port))
        finally:
            srv.shutdown()
            os.chdir(Path(__file__).resolve().parent)


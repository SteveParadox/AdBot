"""Interrupt a worker after SQL admission, before Playwright gets permission to issue a request."""
import asyncio
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import secrets
import sys
import tempfile
from threading import Thread
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clicks


async def handoff(port):
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled", ADBOT_FIXTURE_MODE="true",
                      ADBOT_AUTHORIZED_DOMAINS="127.0.0.1", ADBOT_FIXTURE_PORT=str(port), ADBOT_DATABASE_URL="sqlite:///probe.db")
    from app.agent.runner import AgentRunner
    from app.db import AgentTask, Job, AutomationControl, transaction
    issue = AgentRunner.reserve_effect

    async def between(self, *args, **kwargs):
        key = await issue(self, *args, **kwargs)
        case = clicks.trial.name
        with transaction() as s:
            job = s.get(Job, self.id)
            if case == "lease":
                job.lease_until = time.time() - 1
            elif case == "replacement":
                job.lease_token = "other"
            elif case == "cancelled":
                job.cancel_requested = True
            elif case == "paused":
                job.pause_requested = True
            elif case == "deadline":
                task = s.get(AgentTask, self.id)
                task.memory = {**task.memory, "adaptive_budget": {**task.memory["adaptive_budget"], "deadline": time.time()-1}}
            elif case == "emergency":
                control = s.get(AutomationControl, 1)
                if not control:
                    control = AutomationControl(id=1, policy={})
                    s.add(control)
                control.policy = {**control.policy, "emergency_stop": True}
        return key

    clicks.trials = [
        clicks.Trial(name, clicks.registration, expected_posts=int(name == "control"), expected_confirmation=name == "control")
        for name in ("control", "lease", "replacement", "cancelled", "paused", "deadline", "emergency")
    ]
    with patch.object(AgentRunner, "reserve_effect", between):
        await clicks.run(port)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as wd, ThreadingHTTPServer(("127.0.0.1", 0), clicks.Handler) as srv:
        Thread(target=srv.serve_forever, daemon=True).start()
        os.chdir(wd)
        try:
            asyncio.run(handoff(srv.server_port))
        finally:
            srv.shutdown()
            os.chdir(Path(__file__).resolve().parent)


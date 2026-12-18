"""Replay alias cases through actual rendered headings with the same pessimistic grader."""
import asyncio
from html import escape
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
import tempfile
from threading import Thread
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aliases import EXAMPLES  # noqa: E402
from browser import LocalPage, exercise, start  # noqa: E402


class LabeledPage(LocalPage):
    def do_GET(self):
        if self.path == "/":
            original = self.server.html
            headings = iter(self.server.headings)
            text = re.sub("<p>", lambda _: f"<h2>{escape(next(headings))}</h2><p>", original.decode())
            self.server.html = text.encode()
            try:
                return super().do_GET()
            finally:
                self.server.html = original
        return super().do_GET()


def launch():
    from app.main import app
    from app.config import settings
    from fastapi.testclient import TestClient

    cfg = settings()
    cfg.fixture_mode = True
    cfg.ai_provider = "local"
    cfg.ai_model = "synthetic"
    cfg.ai_retries = 0
    rows = []
    with ThreadingHTTPServer(("127.0.0.1", 0), LabeledPage) as server:
        cfg.fixture_port = server.server_port
        cfg.ai_base_url = f"http://127.0.0.1:{server.server_port}/v1"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TestClient(app) as client:
                client.headers.update({"Authorization": "Bearer " + cfg.api_keys.split(",")[0]})
                interval = max(2.4, 300 / cfg.rate_per_minute)
                next_start = time.monotonic()
                for name, heading, first, other, third, _ in EXAMPLES:
                    server.headings = (heading, "Gannet", other)
                    goal = "Compare Norwich Plus and Gannet on price."
                    item = {"left": first, "right": "Gannet costs €80.", "extra": third,
                            "assertion": "Norwich Plus costs €10 more than Gannet."}
                    for paired in (False, True):
                        if (remaining := next_start - time.monotonic()) > 0:
                            time.sleep(remaining)
                        next_start = time.monotonic() + interval
                        row = asyncio.run(exercise(server, client, name, goal, item, paired))
                        rows.append(row)
                        print(name, paired, row["status"], row["all_observed"], row["published"],
                              row["publishable"], file=sys.stderr, flush=True)
        finally:
            server.shutdown()
            thread.join(5)
    print(json.dumps({"rows": rows}, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-crew-alias-") as root:
        engine = start(root)
        try:
            launch()
        finally:
            engine.dispose()

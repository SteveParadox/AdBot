"""Named-source follow-up on new titles. No application or policy overrides beyond collect.py."""

import argparse
import asyncio
from contextlib import chdir
import hashlib
from html import escape
from http.server import ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import threading
from unittest.mock import patch
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import collect  # noqa: E402


class TitledHandler(collect.Handler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path not in self.server.titles:
            return super().do_GET()
        self.server.hits.append([self.command, path])
        status, quote, links = self.server.pages[path]
        title = self.server.titles[path]
        body = f"<!doctype html><title>{escape(title)}</title><main><h1>{escape(title)}</h1>"
        if quote:
            body += "<p>" + escape(quote) + "</p>"
        for url, label in links:
            body += '<p><a href="' + escape(url) + '">' + escape(label) + "</a></p>"
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write((body + "</main>").encode())


def run():
    from fastapi.testclient import TestClient

    from app.agent.model import ModelClient
    from app.config import settings
    from app.db import Base, engine
    from app.main import app

    Base.metadata.create_all(engine)
    cfg = settings()
    results, calls = {}, []
    with ThreadingHTTPServer(("127.0.0.1", 0), TitledHandler) as server:
        server.hits, server.pages, server.named, server.titles = [], {}, False, {}
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with (
                patch.object(cfg, "fixture_mode", True),
                patch.object(cfg, "fixture_port", server.server_port),
                patch.object(cfg, "ai_provider", "local"),
                patch.object(ModelClient, "request", collect.simulated(calls)),
                TestClient(app) as client,
            ):
                client.headers["Authorization"] = "Bearer " + os.environ["ADBOT_API_KEYS"]
                site = (
                    client.post(
                        "/api/websites",
                        json={
                            "name": "Source identity transfer",
                            "base_url": f"http://127.0.0.1:{server.server_port}/",
                            "allowed_domains": ["127.0.0.1"],
                            "authorized": True,
                            "configuration": {
                                "max_pages": 8,
                                "max_depth": 3,
                                "delay_seconds": 0.1,
                                "screenshots": False,
                                "retries": 0,
                                "discover_links": False,
                                "max_duration_seconds": 90,
                                "excluded_patterns": ["*/forbidden"],
                            },
                        },
                    )
                    .raise_for_status()
                    .json()
                )
                for case in collect.read("transfer-inputs.json"):
                    server.titles = case["titles"]
                    value = asyncio.run(collect.web_job(client, site, server, case, calls))
                    results[case["id"]] = value
                    print(case["id"], value["outcome"], flush=True)
        finally:
            server.shutdown()
            thread.join()
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("revision")
    parser.add_argument("outfile", type=Path)
    args = parser.parse_args()
    target = args.outfile.resolve()
    if not re.fullmatch("[a-f0-9]{40}", args.revision):
        raise ValueError("Use an exact commit SHA")
    source = subprocess.check_output(["git", "archive", args.revision, "backend/app"])
    with tempfile.TemporaryDirectory() as directory, chdir(directory):
        with tarfile.open(fileobj=io.BytesIO(source)) as archive:
            archive.extractall(directory, filter="data")
        collect.exercise(args.revision, Path("metadata.json"), [])
        result = {
            "revision": args.revision,
            "inputs": {
                name: hashlib.sha256((HERE / name).read_bytes()).hexdigest()
                for name in ("transfer-inputs.json", "transfer.py", "collect.py")
            },
            "transfer": run(),
        }
        target.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
